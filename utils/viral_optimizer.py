import os
import json
import random
from datetime import datetime, timedelta


TRENDING_HASHTAGS = {
    "general": ["#fyp", "#foryou", "#foryoupage", "#viral", "#trending", "#tiktok"],
    "lifestyle": ["#lifestyle", "#vlog", "#dayinmylife", "#aesthetic", "#vibes"],
    "fitness": ["#fitness", "#gym", "#workout", "#fit", "#health", "#gains"],
    "food": ["#food", "#foodtok", "#cooking", "#recipe", "#foodie", "#yummy"],
    "comedy": ["#funny", "#comedy", "#humor", "#laugh", "#meme", "#lol"],
    "fashion": ["#fashion", "#ootd", "#style", "#outfit", "#clothes", "#drip"],
    "beauty": ["#beauty", "#makeup", "#skincare", "#glam", "#tutorial"],
    "dance": ["#dance", "#dancing", "#choreography", "#dancer"],
    "education": ["#learnontiktok", "#didyouknow", "#facts", "#educational"],
    "motivation": ["#motivation", "#inspiration", "#mindset", "#success", "#hustle"],
    "pets": ["#pets", "#dogs", "#cats", "#animals", "#dogsoftiktok"],
    "travel": ["#travel", "#adventure", "#wanderlust", "#explore"],
}

BEST_POSTING_TIMES = [
    {"day": "Monday", "times": ["6:00 AM", "10:00 AM", "10:00 PM"]},
    {"day": "Tuesday", "times": ["9:00 AM", "2:00 PM", "9:00 PM"]},
    {"day": "Wednesday", "times": ["7:00 AM", "8:00 AM", "11:00 PM"]},
    {"day": "Thursday", "times": ["9:00 AM", "12:00 PM", "7:00 PM"]},
    {"day": "Friday", "times": ["5:00 AM", "1:00 PM", "3:00 PM"]},
    {"day": "Saturday", "times": ["11:00 AM", "7:00 PM", "8:00 PM"]},
    {"day": "Sunday", "times": ["7:00 AM", "8:00 AM", "4:00 PM"]},
]

VIRAL_CAPTION_HOOKS = [
    "You won't believe what happened when...",
    "I tried this for 30 days and...",
    "Nobody talks about this but...",
    "Stop scrolling — you NEED to see this",
    "This changed my life forever...",
    "POV: You finally found the secret to...",
    "The hack everyone is hiding from you",
    "I tested this so you don't have to",
    "Wait for it... 🤯",
    "This is how I went from 0 to...",
    "Things that are RENT FREE in my head",
    "Tell me you're obsessed without telling me",
]

VIRAL_CTA = [
    "Follow for more! 🔔",
    "Save this for later! 💾",
    "Tag someone who needs to see this! 👇",
    "Drop a ❤️ if this helped!",
    "Comment your thoughts below! 💬",
    "Share this with your bestie! 🤝",
    "Duet this! 🎵",
]


def generate_hashtags(category="general", niche_keywords=None, count=25):
    tags = set(TRENDING_HASHTAGS["general"])
    tags.update(TRENDING_HASHTAGS.get(category, []))
    if niche_keywords:
        for kw in niche_keywords:
            tags.add(f"#{kw.lower().replace(' ', '')}")
    extra_pool = []
    for key, vals in TRENDING_HASHTAGS.items():
        extra_pool.extend(vals)
    while len(tags) < count:
        tags.add(random.choice(extra_pool))
    tag_list = list(tags)[:count]
    random.shuffle(tag_list)
    return tag_list


def generate_caption(topic="", hook_style="curiosity", include_cta=True):
    hook = random.choice(VIRAL_CAPTION_HOOKS)
    body = topic if topic else "this incredible moment"
    cta = random.choice(VIRAL_CTA) if include_cta else ""
    caption = f"{hook}\n\n{body}\n\n{cta}" if cta else f"{hook}\n\n{body}"
    return caption.strip()


def get_best_posting_schedule(timezone_offset=0, num_slots=5):
    now = datetime.utcnow() + timedelta(hours=timezone_offset)
    schedule = []
    day_idx = now.weekday()
    days_order = [(day_idx + i) % 7 for i in range(7)]
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    for d in days_order:
        day_name = day_names[d]
        day_data = next((x for x in BEST_POSTING_TIMES if x["day"] == day_name), None)
        if day_data:
            for t in day_data["times"]:
                if len(schedule) >= num_slots:
                    break
                schedule.append({"day": day_name, "time": t})
        if len(schedule) >= num_slots:
            break

    return schedule


def analyze_viral_score(video_info):
    score = 0
    tips = []

    duration = video_info.get("duration", 0)
    if 15 <= duration <= 60:
        score += 25
        tips.append({"type": "good", "msg": f"Duration {duration:.0f}s is ideal for TikTok (15–60s)"})
    elif duration < 15:
        score += 10
        tips.append({"type": "warn", "msg": "Video is very short. Consider extending to 15–30s for better reach."})
    elif duration <= 180:
        score += 15
        tips.append({"type": "warn", "msg": "Videos under 60s typically get more replays and higher completion rate."})
    else:
        score += 5
        tips.append({"type": "bad", "msg": "Video exceeds 3 minutes. TikTok limits reach on very long videos."})

    w = video_info.get("width", 0)
    h = video_info.get("height", 0)
    if h > w:
        score += 25
        tips.append({"type": "good", "msg": "Vertical format — perfect for TikTok full-screen experience!"})
    elif w == h:
        score += 10
        tips.append({"type": "warn", "msg": "Square format works but vertical (9:16) performs 30% better."})
    else:
        score += 5
        tips.append({"type": "bad", "msg": "Horizontal video detected! Rotate/crop to 9:16 for maximum views."})

    fps = video_info.get("fps", 0)
    if fps >= 30:
        score += 15
        tips.append({"type": "good", "msg": f"{fps:.0f}fps — smooth video performs better in TikTok's algorithm."})
    else:
        tips.append({"type": "warn", "msg": "Low FPS detected. 30fps+ recommended for crisp playback."})

    score += 10
    tips.append({"type": "info", "msg": "Add trending hashtags to boost discoverability by 3–5x."})
    tips.append({"type": "info", "msg": "Post between 7–9 PM local time for peak engagement."})
    tips.append({"type": "info", "msg": "Hook viewers in the first 2 seconds — use bold text or movement."})

    score = min(100, score)
    if score >= 80:
        verdict = "Excellent"
    elif score >= 60:
        verdict = "Good"
    elif score >= 40:
        verdict = "Needs Work"
    else:
        verdict = "Poor"

    return {"score": score, "verdict": verdict, "tips": tips}


def get_trending_sounds():
    return [
        {"name": "Monkeys Spinning Monkeys", "uses": "4.2M", "genre": "Meme"},
        {"name": "Aesthetic - Gaspar Hex", "uses": "3.8M", "genre": "Chill"},
        {"name": "Love You So - The King Khan", "uses": "5.1M", "genre": "Happy"},
        {"name": "STAY - Justin Bieber", "uses": "2.9M", "genre": "Pop"},
        {"name": "Astronomia - Tony Igy", "uses": "6.7M", "genre": "Meme"},
        {"name": "Original Sound - Trending", "uses": "1.2M", "genre": "Trending"},
    ]
