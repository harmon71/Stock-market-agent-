import json
import os
from datetime import datetime
from pathlib import Path

SCHEDULE_FILE = Path("scheduled_posts.json")


def load_schedule():
    if SCHEDULE_FILE.exists():
        with open(SCHEDULE_FILE) as f:
            return json.load(f)
    return []


def save_schedule(posts):
    with open(SCHEDULE_FILE, "w") as f:
        json.dump(posts, f, indent=2)


def add_scheduled_post(video_path, title, caption, hashtags, scheduled_time, privacy="PUBLIC_TO_EVERYONE"):
    posts = load_schedule()
    post = {
        "id": str(int(datetime.utcnow().timestamp() * 1000)),
        "video_path": str(video_path),
        "title": title,
        "caption": caption,
        "hashtags": hashtags,
        "scheduled_time": scheduled_time,
        "privacy": privacy,
        "status": "pending",
        "created_at": datetime.utcnow().isoformat(),
    }
    posts.append(post)
    save_schedule(posts)
    return post


def remove_scheduled_post(post_id):
    posts = load_schedule()
    posts = [p for p in posts if p["id"] != post_id]
    save_schedule(posts)


def get_pending_posts():
    posts = load_schedule()
    now = datetime.utcnow().isoformat()
    return [p for p in posts if p["status"] == "pending" and p["scheduled_time"] <= now]


def mark_post_done(post_id, result):
    posts = load_schedule()
    for p in posts:
        if p["id"] == post_id:
            p["status"] = "posted"
            p["result"] = result
            p["posted_at"] = datetime.utcnow().isoformat()
    save_schedule(posts)
