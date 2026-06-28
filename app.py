import os
import uuid
import threading
import functools
from pathlib import Path
from datetime import datetime

from flask import (
    Flask, request, jsonify, render_template,
    session, redirect, url_for, abort,
)
from flask_cors import CORS
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

load_dotenv()

from utils.db import init_db
from utils.auth import (
    create_user, get_user_by_email, get_user_by_id,
    verify_password, update_user_plan, get_usage, can_export,
    can_post_to_tiktok, increment_exports, increment_posts,
    PLAN_LABELS, PLAN_LIMITS,
)
from utils.payments import PLANS, create_checkout_session, create_billing_portal, construct_webhook_event
from utils.video_processor import (
    get_video_info, trim_video, apply_filter, add_text_overlay,
    add_background_music, resize_for_tiktok, add_captions_burn,
    add_intro_outro, speed_ramp, generate_thumbnail,
)
from utils.viral_optimizer import (
    generate_hashtags, generate_caption, get_best_posting_schedule,
    analyze_viral_score, get_trending_sounds,
)
from utils.tiktok_poster import TikTokPoster
from utils.scheduler import (
    load_schedule, add_scheduled_post, remove_scheduled_post,
    get_pending_posts, mark_post_done,
)

app = Flask(__name__)
CORS(app)
app.secret_key = os.getenv("SECRET_KEY", "tikviral-change-this-secret-2024")

UPLOAD_FOLDER = Path("static/uploads")
PROCESSED_FOLDER = Path("static/processed")
MUSIC_FOLDER = Path("static/music")
for folder in (UPLOAD_FOLDER, PROCESSED_FOLDER, MUSIC_FOLDER):
    folder.mkdir(parents=True, exist_ok=True)

ALLOWED_VIDEO = {"mp4", "mov", "avi", "mkv", "webm", "m4v"}
ALLOWED_AUDIO = {"mp3", "wav", "m4a", "aac"}

init_db()


# ── Auth helpers ──────────────────────────────────────────────────────────────

def current_user():
    uid = session.get("user_id")
    return get_user_by_id(uid) if uid else None


def login_required(f):
    @functools.wraps(f)
    def wrapped(*args, **kwargs):
        if not current_user():
            if request.path.startswith("/api/"):
                return jsonify({"error": "Login required", "code": "auth"}), 401
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return wrapped


def pro_required(f):
    @functools.wraps(f)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify({"error": "Login required", "code": "auth"}), 401
        if not can_post_to_tiktok(user):
            return jsonify({"error": "Pro plan required for TikTok posting", "code": "upgrade"}), 403
        return f(*args, **kwargs)
    return wrapped


def allowed_file(filename, allowed):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed


def unique_filename(ext):
    return f"{uuid.uuid4().hex}.{ext}"


# ── Background scheduler ──────────────────────────────────────────────────────

def scheduler_loop():
    import time
    while True:
        try:
            pending = get_pending_posts()
            for post in pending:
                poster = TikTokPoster()
                result = poster.post_video(
                    post["video_path"],
                    post["title"] + " " + " ".join(post.get("hashtags", [])),
                    post.get("privacy", "PUBLIC_TO_EVERYONE"),
                )
                mark_post_done(post["id"], result)
                print(f"[Scheduler] Posted {post['id']}: {result}")
        except Exception as e:
            print(f"[Scheduler] Error: {e}")
        time.sleep(60)


threading.Thread(target=scheduler_loop, daemon=True).start()


# ── Public pages ──────────────────────────────────────────────────────────────

@app.route("/")
def index():
    user = current_user()
    if user:
        return redirect(url_for("app_editor"))
    return render_template("landing.html", plans=PLANS)


@app.route("/pricing")
def pricing():
    user = current_user()
    return render_template("pricing.html", plans=PLANS, user=user)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("app_editor"))
    error = None
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        user = get_user_by_email(email)
        if user and verify_password(password, user["password_hash"]):
            session["user_id"] = user["id"]
            next_url = request.args.get("next") or url_for("app_editor")
            return redirect(next_url)
        error = "Invalid email or password."
    return render_template("login.html", error=error)


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if current_user():
        return redirect(url_for("app_editor"))
    error = None
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        if len(password) < 8:
            error = "Password must be at least 8 characters."
        elif get_user_by_email(email):
            error = "An account with that email already exists."
        else:
            user = create_user(email, password, name)
            if user:
                session["user_id"] = user["id"]
                return redirect(url_for("app_editor"))
            error = "Signup failed. Please try again."
    return render_template("signup.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ── Main app (authenticated) ──────────────────────────────────────────────────

@app.route("/app")
@login_required
def app_editor():
    user = current_user()
    usage = get_usage(user["id"])
    plan = user.get("plan", "free")
    limit = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])["exports"]
    return render_template(
        "index.html",
        user=user,
        usage=usage,
        plan_label=PLAN_LABELS.get(plan, "Starter"),
        export_limit=limit,
    )


# ── Billing ───────────────────────────────────────────────────────────────────

@app.route("/billing/checkout/<plan>")
@login_required
def billing_checkout(plan):
    if plan not in PLANS:
        abort(404)
    user = current_user()
    try:
        checkout_url = create_checkout_session(
            user_id=user["id"],
            user_email=user["email"],
            plan=plan,
            success_url=request.host_url.rstrip("/") + url_for("billing_success"),
            cancel_url=request.host_url.rstrip("/") + url_for("pricing"),
        )
        return redirect(checkout_url)
    except ValueError as e:
        return render_template("pricing.html", plans=PLANS, user=user, error=str(e)), 500


@app.route("/billing/success")
@login_required
def billing_success():
    user = current_user()
    return render_template("billing_success.html", user=user)


@app.route("/billing/portal")
@login_required
def billing_portal():
    user = current_user()
    customer_id = user.get("stripe_customer_id", "")
    if not customer_id:
        return redirect(url_for("pricing"))
    try:
        portal_url = create_billing_portal(
            customer_id=customer_id,
            return_url=request.host_url.rstrip("/") + url_for("app_editor"),
        )
        return redirect(portal_url)
    except Exception as e:
        return redirect(url_for("pricing"))


@app.route("/billing/webhook", methods=["POST"])
def billing_webhook():
    payload = request.get_data()
    sig_header = request.headers.get("Stripe-Signature", "")
    try:
        event = construct_webhook_event(payload, sig_header)
    except Exception:
        return jsonify({"error": "Invalid signature"}), 400

    if event["type"] in ("checkout.session.completed", "customer.subscription.updated"):
        obj = event["data"]["object"]
        meta = obj.get("metadata", {})
        user_id = meta.get("user_id")
        plan = meta.get("plan", "pro")
        customer_id = obj.get("customer", "")
        subscription_id = obj.get("subscription", "")
        if user_id:
            update_user_plan(int(user_id), plan, customer_id, subscription_id)

    elif event["type"] == "customer.subscription.deleted":
        obj = event["data"]["object"]
        customer_id = obj.get("customer", "")
        if customer_id:
            from utils.db import get_db
            conn = get_db()
            row = conn.execute("SELECT id FROM users WHERE stripe_customer_id=?", (customer_id,)).fetchone()
            if row:
                update_user_plan(row["id"], "free", customer_id, "")
            conn.close()

    return jsonify({"received": True})


# ── API: status ───────────────────────────────────────────────────────────────

@app.route("/api/me")
@login_required
def api_me():
    user = current_user()
    usage = get_usage(user["id"])
    plan = user.get("plan", "free")
    limit = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])["exports"]
    return jsonify({
        "id": user["id"],
        "email": user["email"],
        "name": user["name"],
        "plan": plan,
        "plan_label": PLAN_LABELS.get(plan, "Starter"),
        "usage": {
            "exports_count": usage["exports_count"],
            "exports_limit": limit,
            "posts_count": usage["posts_count"],
        },
    })


# ── API: upload ───────────────────────────────────────────────────────────────

@app.route("/api/upload", methods=["POST"])
@login_required
def upload_video():
    if "video" not in request.files:
        return jsonify({"error": "No video file"}), 400
    f = request.files["video"]
    if not f or not allowed_file(f.filename, ALLOWED_VIDEO):
        return jsonify({"error": "Invalid file type"}), 400

    ext = f.filename.rsplit(".", 1)[1].lower()
    filename = unique_filename(ext)
    save_path = UPLOAD_FOLDER / filename
    f.save(save_path)

    info = get_video_info(save_path)
    thumb_name = unique_filename("jpg")
    try:
        generate_thumbnail(save_path, PROCESSED_FOLDER / thumb_name, time=1.0)
        thumb_url = f"/static/processed/{thumb_name}"
    except Exception:
        thumb_url = ""

    return jsonify({
        "filename": filename,
        "url": f"/static/uploads/{filename}",
        "thumbnail": thumb_url,
        "info": info,
    })


@app.route("/api/upload-music", methods=["POST"])
@login_required
def upload_music():
    if "music" not in request.files:
        return jsonify({"error": "No music file"}), 400
    f = request.files["music"]
    if not f or not allowed_file(f.filename, ALLOWED_AUDIO):
        return jsonify({"error": "Invalid audio type"}), 400
    ext = f.filename.rsplit(".", 1)[1].lower()
    filename = unique_filename(ext)
    f.save(MUSIC_FOLDER / filename)
    return jsonify({"filename": filename})


# ── API: process ──────────────────────────────────────────────────────────────

@app.route("/api/process", methods=["POST"])
@login_required
def process_video():
    user = current_user()
    ok, remaining = can_export(user)
    if not ok:
        return jsonify({
            "error": "Export limit reached for this month.",
            "code": "limit",
            "upgrade_url": url_for("pricing"),
        }), 403

    data = request.get_json()
    source = data.get("filename")
    if not source:
        return jsonify({"error": "No source filename"}), 400

    current = UPLOAD_FOLDER / source

    try:
        trim = data.get("trim")
        if trim and (trim.get("start") is not None or trim.get("end") is not None):
            out = PROCESSED_FOLDER / unique_filename("mp4")
            info = get_video_info(current)
            start = float(trim.get("start", 0))
            end = float(trim.get("end", info.get("duration", 9999)))
            trim_video(current, out, start, end)
            current = out

        speed = float(data.get("speed", 1.0))
        if speed != 1.0:
            out = PROCESSED_FOLDER / unique_filename("mp4")
            speed_ramp(current, out, speed)
            current = out

        filter_name = data.get("filter", "none")
        if filter_name and filter_name != "none":
            out = PROCESSED_FOLDER / unique_filename("mp4")
            apply_filter(current, out, filter_name)
            current = out

        text = data.get("text", "")
        if text:
            out = PROCESSED_FOLDER / unique_filename("mp4")
            add_text_overlay(
                current, out, text,
                position=data.get("textPosition", "bottom"),
                fontsize=int(data.get("fontSize", 48)),
                color=data.get("textColor", "white"),
            )
            current = out

        captions = data.get("captions", [])
        if captions:
            out = PROCESSED_FOLDER / unique_filename("mp4")
            add_captions_burn(current, out, captions)
            current = out

        intro = data.get("introText", "")
        outro = data.get("outroText", "")
        if intro or outro:
            out = PROCESSED_FOLDER / unique_filename("mp4")
            add_intro_outro(current, out, intro, outro)
            current = out

        music_file = data.get("musicFile")
        if music_file:
            music_path = MUSIC_FOLDER / music_file
            if music_path.exists():
                out = PROCESSED_FOLDER / unique_filename("mp4")
                add_background_music(current, out, music_path, float(data.get("musicVolume", 0.3)))
                current = out

        if data.get("resizeForTiktok", True):
            out = PROCESSED_FOLDER / unique_filename("mp4")
            resize_for_tiktok(current, out)
            current = out

        thumb_name = unique_filename("jpg")
        try:
            generate_thumbnail(current, PROCESSED_FOLDER / thumb_name)
            thumb_url = f"/static/processed/{thumb_name}"
        except Exception:
            thumb_url = ""

        info = get_video_info(current)
        viral = analyze_viral_score(info)

        increment_exports(user["id"])
        updated_usage = get_usage(user["id"])

        return jsonify({
            "success": True,
            "filename": current.name,
            "url": f"/static/processed/{current.name}",
            "thumbnail": thumb_url,
            "info": info,
            "viral_score": viral,
            "usage": {
                "exports_count": updated_usage["exports_count"],
                "exports_limit": PLAN_LIMITS.get(user.get("plan", "free"), PLAN_LIMITS["free"])["exports"],
            },
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── API: viral optimizer ──────────────────────────────────────────────────────

@app.route("/api/viral/hashtags", methods=["POST"])
@login_required
def api_hashtags():
    data = request.get_json() or {}
    tags = generate_hashtags(
        category=data.get("category", "general"),
        niche_keywords=data.get("keywords", []),
        count=data.get("count", 25),
    )
    return jsonify({"hashtags": tags})


@app.route("/api/viral/caption", methods=["POST"])
@login_required
def api_caption():
    data = request.get_json() or {}
    caption = generate_caption(
        topic=data.get("topic", ""),
        include_cta=data.get("include_cta", True),
    )
    return jsonify({"caption": caption})


@app.route("/api/viral/schedule", methods=["GET"])
@login_required
def api_posting_schedule():
    tz = int(request.args.get("tz", 0))
    schedule = get_best_posting_schedule(timezone_offset=tz, num_slots=7)
    return jsonify({"schedule": schedule})


@app.route("/api/viral/sounds", methods=["GET"])
@login_required
def api_sounds():
    return jsonify({"sounds": get_trending_sounds()})


@app.route("/api/viral/analyze", methods=["POST"])
@login_required
def api_analyze():
    data = request.get_json() or {}
    filename = data.get("filename")
    if not filename:
        return jsonify({"error": "No filename"}), 400
    path = PROCESSED_FOLDER / filename
    if not path.exists():
        path = UPLOAD_FOLDER / filename
    if not path.exists():
        return jsonify({"error": "File not found"}), 404
    info = get_video_info(path)
    return jsonify(analyze_viral_score(info))


# ── API: TikTok auth ──────────────────────────────────────────────────────────

@app.route("/api/tiktok/auth-url", methods=["GET"])
@login_required
def tiktok_auth_url():
    client_key = os.getenv("TIKTOK_CLIENT_KEY", "")
    redirect_uri = request.args.get("redirect_uri", request.host_url + "auth/callback")
    poster = TikTokPoster()
    url = poster.get_auth_url(client_key, redirect_uri)
    return jsonify({"auth_url": url})


@app.route("/auth/callback")
def tiktok_callback():
    code = request.args.get("code")
    if not code:
        return "Authorization failed.", 400
    client_key = os.getenv("TIKTOK_CLIENT_KEY", "")
    client_secret = os.getenv("TIKTOK_CLIENT_SECRET", "")
    redirect_uri = request.host_url + "auth/callback"
    poster = TikTokPoster()
    token_data = poster.exchange_code_for_token(code, client_key, client_secret, redirect_uri)
    access_token = token_data.get("access_token", "")
    return render_template("callback.html", access_token=access_token, token_data=token_data)


# ── API: post / schedule (Pro required) ──────────────────────────────────────

@app.route("/api/post/now", methods=["POST"])
@pro_required
def post_now():
    user = current_user()
    data = request.get_json() or {}
    filename = data.get("filename")
    title = data.get("title", "My TikTok Video")
    caption = data.get("caption", "")
    hashtags = data.get("hashtags", [])
    access_token = data.get("access_token") or os.getenv("TIKTOK_ACCESS_TOKEN", "")
    privacy = data.get("privacy", "PUBLIC_TO_EVERYONE")

    if not filename:
        return jsonify({"error": "No filename"}), 400

    path = PROCESSED_FOLDER / filename
    if not path.exists():
        path = UPLOAD_FOLDER / filename
    if not path.exists():
        return jsonify({"error": "File not found"}), 404

    full_title = f"{title} {' '.join(hashtags)}"[:150]
    poster = TikTokPoster(access_token=access_token)
    result = poster.post_video(str(path), full_title, privacy)
    if result.get("success"):
        increment_posts(user["id"])
    return jsonify(result)


@app.route("/api/post/schedule", methods=["POST"])
@pro_required
def schedule_post():
    data = request.get_json() or {}
    filename = data.get("filename")
    scheduled_time = data.get("scheduled_time")
    if not filename or not scheduled_time:
        return jsonify({"error": "filename and scheduled_time required"}), 400

    path = PROCESSED_FOLDER / filename
    if not path.exists():
        path = UPLOAD_FOLDER / filename
    if not path.exists():
        return jsonify({"error": "File not found"}), 404

    post = add_scheduled_post(
        video_path=str(path),
        title=data.get("title", "My TikTok Video"),
        caption=data.get("caption", ""),
        hashtags=data.get("hashtags", []),
        scheduled_time=scheduled_time,
        privacy=data.get("privacy", "PUBLIC_TO_EVERYONE"),
    )
    return jsonify({"success": True, "post": post})


@app.route("/api/post/scheduled", methods=["GET"])
@login_required
def get_scheduled():
    return jsonify({"posts": load_schedule()})


@app.route("/api/post/scheduled/<post_id>", methods=["DELETE"])
@pro_required
def delete_scheduled(post_id):
    remove_scheduled_post(post_id)
    return jsonify({"success": True})


@app.route("/api/tiktok/status/<publish_id>", methods=["GET"])
@login_required
def post_status(publish_id):
    access_token = request.args.get("access_token") or os.getenv("TIKTOK_ACCESS_TOKEN", "")
    poster = TikTokPoster(access_token=access_token)
    status = poster.check_post_status(publish_id)
    return jsonify(status)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
