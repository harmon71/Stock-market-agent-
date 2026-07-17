import os
import uuid
import threading
from pathlib import Path
from datetime import datetime

from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

load_dotenv()

from utils.video_processor import (
    get_video_info, trim_video, apply_filter, add_text_overlay,
    add_background_music, resize_for_tiktok, add_captions_burn,
    add_intro_outro, speed_ramp, generate_thumbnail
)
from utils.viral_optimizer import (
    generate_hashtags, generate_caption, get_best_posting_schedule,
    analyze_viral_score, get_trending_sounds
)
from utils.tiktok_poster import TikTokPoster
from utils.scheduler import (
    load_schedule, add_scheduled_post, remove_scheduled_post,
    get_pending_posts, mark_post_done
)

app = Flask(__name__)
CORS(app)
app.secret_key = os.getenv("SECRET_KEY", "tiktok-viral-secret-2024")

UPLOAD_FOLDER = Path("static/uploads")
PROCESSED_FOLDER = Path("static/processed")
MUSIC_FOLDER = Path("static/music")
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
PROCESSED_FOLDER.mkdir(parents=True, exist_ok=True)
MUSIC_FOLDER.mkdir(parents=True, exist_ok=True)

ALLOWED_VIDEO = {"mp4", "mov", "avi", "mkv", "webm", "m4v"}
ALLOWED_AUDIO = {"mp3", "wav", "m4a", "aac"}


def allowed_file(filename, allowed):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in allowed


def unique_filename(ext):
    return f"{uuid.uuid4().hex}.{ext}"


# ── Background scheduler thread ──────────────────────────────────────────────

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


scheduler_thread = threading.Thread(target=scheduler_loop, daemon=True)
scheduler_thread.start()


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/barbershop")
def barbershop():
    return render_template("barbershop.html")


@app.route("/api/tts", methods=["POST"])
def tts():
    """Generate TTS audio via gTTS and return a URL to the file."""
    import io
    data = request.get_json() or {}
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "No text provided"}), 400

    lang = data.get("lang", "en")
    tld = data.get("tld", "com")
    slow = bool(data.get("slow", False))

    try:
        from gtts import gTTS
        tts_obj = gTTS(text=text, lang=lang, tld=tld, slow=slow)
        buf = io.BytesIO()
        tts_obj.write_to_fp(buf)
        buf.seek(0)
        filename = unique_filename("mp3")
        path = PROCESSED_FOLDER / filename
        path.write_bytes(buf.read())
        return jsonify({"url": f"/static/processed/{filename}"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/ai/validate-filters", methods=["POST"])
def ai_validate_filters():
    """Proxy Anthropic API call server-side so the key never touches the browser."""
    import json as _json
    data = request.get_json() or {}
    prompt = data.get("prompt", "")
    context = data.get("context", "")

    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key:
        # No key configured — return a pass-through so the UI still works
        return jsonify({
            "filters": prompt.split("\n\n")[-1].strip() if "\n\n" in prompt else "",
            "issues_found": [],
            "fixes_applied": [],
            "confidence": 75,
        })

    system_prompt = (
        "You are an expert video processing engineer. "
        "Your job is to analyze ffmpeg filter chains and fix any issues. "
        "You respond ONLY with a valid JSON object, no markdown, no explanation. "
        'Return: { "filters": "ffmpeg_vf_filter_string", "issues_found": ["list"], '
        '"fixes_applied": ["list"], "confidence": 0-100 } '
        "The filter string is for the -vf argument. Keep it compatible with ffmpeg 4.x+. "
        "Never use colorlevels - use curves or eq instead. Use drawtext for text overlays. "
        "Safe zone: hook text y position should be between 300 and h-380 for 1080x1920."
    )

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1000,
            system=system_prompt,
            messages=[{"role": "user", "content": f"{context}\n\n{prompt}"}],
        )
        text = message.content[0].text.strip()
        # Strip markdown fences if the model wraps the JSON
        if text.startswith("```"):
            lines = text.splitlines()
            text = "\n".join(lines[1:-1] if lines[-1] == "```" else lines[1:])
        return jsonify(_json.loads(text))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/upload", methods=["POST"])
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


@app.route("/api/process", methods=["POST"])
def process_video():
    data = request.get_json()
    source = data.get("filename")
    if not source:
        return jsonify({"error": "No source filename"}), 400

    current = UPLOAD_FOLDER / source

    try:
        # 1. Trim
        trim = data.get("trim")
        if trim and (trim.get("start") is not None or trim.get("end") is not None):
            out = PROCESSED_FOLDER / unique_filename("mp4")
            info = get_video_info(current)
            start = float(trim.get("start", 0))
            end = float(trim.get("end", info.get("duration", 9999)))
            trim_video(current, out, start, end)
            current = out

        # 2. Speed
        speed = float(data.get("speed", 1.0))
        if speed != 1.0:
            out = PROCESSED_FOLDER / unique_filename("mp4")
            speed_ramp(current, out, speed)
            current = out

        # 3. Filter
        filter_name = data.get("filter", "none")
        if filter_name and filter_name != "none":
            out = PROCESSED_FOLDER / unique_filename("mp4")
            apply_filter(current, out, filter_name)
            current = out

        # 4. Text overlay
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

        # 5. Captions
        captions = data.get("captions", [])
        if captions:
            out = PROCESSED_FOLDER / unique_filename("mp4")
            add_captions_burn(current, out, captions)
            current = out

        # 6. Intro/Outro
        intro = data.get("introText", "")
        outro = data.get("outroText", "")
        if intro or outro:
            out = PROCESSED_FOLDER / unique_filename("mp4")
            add_intro_outro(current, out, intro, outro)
            current = out

        # 7. Background music
        music_file = data.get("musicFile")
        if music_file:
            music_path = MUSIC_FOLDER / music_file
            if music_path.exists():
                out = PROCESSED_FOLDER / unique_filename("mp4")
                add_background_music(current, out, music_path, float(data.get("musicVolume", 0.3)))
                current = out

        # 8. Resize for TikTok
        if data.get("resizeForTiktok", True):
            out = PROCESSED_FOLDER / unique_filename("mp4")
            resize_for_tiktok(current, out)
            current = out

        out_name = current.name
        thumb_name = unique_filename("jpg")
        try:
            generate_thumbnail(current, PROCESSED_FOLDER / thumb_name)
            thumb_url = f"/static/processed/{thumb_name}"
        except Exception:
            thumb_url = ""

        info = get_video_info(current)
        viral = analyze_viral_score(info)

        return jsonify({
            "success": True,
            "filename": out_name,
            "url": f"/static/processed/{out_name}",
            "thumbnail": thumb_url,
            "info": info,
            "viral_score": viral,
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/viral/hashtags", methods=["POST"])
def api_hashtags():
    data = request.get_json() or {}
    tags = generate_hashtags(
        category=data.get("category", "general"),
        niche_keywords=data.get("keywords", []),
        count=data.get("count", 25),
    )
    return jsonify({"hashtags": tags})


@app.route("/api/viral/caption", methods=["POST"])
def api_caption():
    data = request.get_json() or {}
    caption = generate_caption(
        topic=data.get("topic", ""),
        include_cta=data.get("include_cta", True),
    )
    return jsonify({"caption": caption})


@app.route("/api/viral/schedule", methods=["GET"])
def api_posting_schedule():
    tz = int(request.args.get("tz", 0))
    schedule = get_best_posting_schedule(timezone_offset=tz, num_slots=7)
    return jsonify({"schedule": schedule})


@app.route("/api/viral/sounds", methods=["GET"])
def api_sounds():
    return jsonify({"sounds": get_trending_sounds()})


@app.route("/api/viral/analyze", methods=["POST"])
def api_analyze():
    data = request.get_json() or {}
    filename = data.get("filename")
    if not filename:
        return jsonify({"error": "No filename"}), 400
    # Try processed first, then uploads
    path = PROCESSED_FOLDER / filename
    if not path.exists():
        path = UPLOAD_FOLDER / filename
    if not path.exists():
        return jsonify({"error": "File not found"}), 404
    info = get_video_info(path)
    viral = analyze_viral_score(info)
    return jsonify(viral)


# ── TikTok Auth ───────────────────────────────────────────────────────────────

@app.route("/api/tiktok/auth-url", methods=["GET"])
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


# ── Post / Schedule ───────────────────────────────────────────────────────────

@app.route("/api/post/now", methods=["POST"])
def post_now():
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
    return jsonify(result)


@app.route("/api/post/schedule", methods=["POST"])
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
def get_scheduled():
    return jsonify({"posts": load_schedule()})


@app.route("/api/post/scheduled/<post_id>", methods=["DELETE"])
def delete_scheduled(post_id):
    remove_scheduled_post(post_id)
    return jsonify({"success": True})


@app.route("/api/tiktok/status/<publish_id>", methods=["GET"])
def post_status(publish_id):
    access_token = request.args.get("access_token") or os.getenv("TIKTOK_ACCESS_TOKEN", "")
    poster = TikTokPoster(access_token=access_token)
    status = poster.check_post_status(publish_id)
    return jsonify(status)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
