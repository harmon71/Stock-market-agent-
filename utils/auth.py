import hashlib
import secrets
from datetime import datetime
from utils.db import get_db

PLAN_LIMITS = {
    "free":   {"exports": 5,  "posts": 0},
    "pro":    {"exports": -1, "posts": -1},
    "agency": {"exports": -1, "posts": -1},
}

PLAN_LABELS = {
    "free": "Starter (Free)",
    "pro": "Pro",
    "agency": "Agency",
}


def hash_password(password):
    salt = secrets.token_hex(16)
    h = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}:{h}"


def verify_password(password, stored):
    parts = stored.split(":", 1)
    if len(parts) != 2:
        return False
    salt, h = parts
    return hashlib.sha256((salt + password).encode()).hexdigest() == h


def create_user(email, password, name=""):
    conn = get_db()
    ph = hash_password(password)
    try:
        conn.execute(
            "INSERT INTO users (email, password_hash, name) VALUES (?,?,?)",
            (email.lower().strip(), ph, name.strip()),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE email=?", (email.lower().strip(),)).fetchone()
        return dict(row) if row else None
    except Exception:
        return None
    finally:
        conn.close()


def get_user_by_email(email):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE email=?", (email.lower().strip(),)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_by_id(user_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_user_plan(user_id, plan, stripe_customer_id="", stripe_subscription_id=""):
    conn = get_db()
    conn.execute(
        "UPDATE users SET plan=?, stripe_customer_id=?, stripe_subscription_id=? WHERE id=?",
        (plan, stripe_customer_id, stripe_subscription_id, user_id),
    )
    conn.commit()
    conn.close()


def get_current_month():
    return datetime.utcnow().strftime("%Y-%m")


def get_usage(user_id):
    month = get_current_month()
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM usage_log WHERE user_id=? AND month=?", (user_id, month)
    ).fetchone()
    conn.close()
    return dict(row) if row else {"user_id": user_id, "month": month, "exports_count": 0, "posts_count": 0}


def increment_exports(user_id):
    month = get_current_month()
    conn = get_db()
    conn.execute(
        "INSERT INTO usage_log (user_id, month, exports_count, posts_count) VALUES (?,?,0,0) "
        "ON CONFLICT(user_id, month) DO NOTHING",
        (user_id, month),
    )
    conn.execute(
        "UPDATE usage_log SET exports_count = exports_count + 1 WHERE user_id=? AND month=?",
        (user_id, month),
    )
    conn.commit()
    conn.close()


def increment_posts(user_id):
    month = get_current_month()
    conn = get_db()
    conn.execute(
        "INSERT INTO usage_log (user_id, month, exports_count, posts_count) VALUES (?,?,0,0) "
        "ON CONFLICT(user_id, month) DO NOTHING",
        (user_id, month),
    )
    conn.execute(
        "UPDATE usage_log SET posts_count = posts_count + 1 WHERE user_id=? AND month=?",
        (user_id, month),
    )
    conn.commit()
    conn.close()


def can_export(user):
    plan = user.get("plan", "free")
    limit = PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])["exports"]
    if limit == -1:
        return True, -1
    usage = get_usage(user["id"])
    remaining = limit - usage["exports_count"]
    return remaining > 0, max(remaining, 0)


def can_post_to_tiktok(user):
    plan = user.get("plan", "free")
    return PLAN_LIMITS.get(plan, PLAN_LIMITS["free"])["posts"] == -1
