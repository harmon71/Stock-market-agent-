import os
import subprocess
import json
import tempfile
from pathlib import Path


UPLOAD_FOLDER = Path("static/uploads")
PROCESSED_FOLDER = Path("static/processed")


def get_video_info(filepath):
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(filepath)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return {}
    data = json.loads(result.stdout)
    video_stream = next((s for s in data.get("streams", []) if s["codec_type"] == "video"), {})
    return {
        "duration": float(data.get("format", {}).get("duration", 0)),
        "width": video_stream.get("width", 0),
        "height": video_stream.get("height", 0),
        "fps": eval(video_stream.get("r_frame_rate", "30/1")),
    }


def trim_video(input_path, output_path, start, end):
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-ss", str(start), "-to", str(end),
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def apply_filter(input_path, output_path, filter_name):
    filters = {
        "viral": "eq=contrast=1.3:brightness=0.05:saturation=1.4,unsharp=5:5:0.8",
        "cinematic": "eq=contrast=1.2:brightness=-0.05:saturation=0.85,vignette=PI/5",
        "bright": "eq=brightness=0.15:saturation=1.3:contrast=1.1",
        "warm": "colorchannelmixer=rr=1.1:gg=0.95:bb=0.85",
        "cool": "colorchannelmixer=rr=0.9:gg=0.95:bb=1.15",
        "vintage": "curves=r='0/0 128/100 255/200':g='0/10 128/120 255/210':b='0/20 128/110 255/180'",
        "none": "null",
    }
    vf = filters.get(filter_name, "null")
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264", "-c:a", "copy",
        "-preset", "fast", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def add_text_overlay(input_path, output_path, text, position="bottom", fontsize=48, color="white"):
    pos_map = {
        "top": "x=(w-text_w)/2:y=80",
        "center": "x=(w-text_w)/2:y=(h-text_h)/2",
        "bottom": "x=(w-text_w)/2:y=h-text_h-80",
    }
    xy = pos_map.get(position, pos_map["bottom"])
    safe_text = text.replace("'", "\\'").replace(":", "\\:").replace("\\", "\\\\")
    vf = (
        f"drawtext=text='{safe_text}':fontsize={fontsize}:fontcolor={color}:"
        f"fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
        f"borderw=3:bordercolor=black:{xy}"
    )
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264", "-c:a", "copy",
        "-preset", "fast", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def add_background_music(input_path, output_path, music_path, volume=0.3):
    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-i", str(music_path),
        "-filter_complex",
        f"[0:a]volume=1.0[a1];[1:a]volume={volume}[a2];[a1][a2]amix=inputs=2:duration=first[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def resize_for_tiktok(input_path, output_path):
    """Resize to TikTok optimal 9:16 ratio (1080x1920)."""
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black",
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", "-crf", "23", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def add_captions_burn(input_path, output_path, captions):
    """Burn timed captions into video. captions = [{text, start, end}]"""
    if not captions:
        import shutil
        shutil.copy(str(input_path), str(output_path))
        return

    filter_parts = []
    for cap in captions:
        safe = cap["text"].replace("'", "\\'").replace(":", "\\:")
        start = cap["start"]
        end = cap["end"]
        filter_parts.append(
            f"drawtext=text='{safe}':fontsize=40:fontcolor=white:"
            f"fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
            f"borderw=3:bordercolor=black:"
            f"x=(w-text_w)/2:y=h-text_h-120:"
            f"enable='between(t,{start},{end})'"
        )

    vf = ",".join(filter_parts)
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264", "-c:a", "copy",
        "-preset", "fast", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def add_intro_outro(input_path, output_path, intro_text="", outro_text=""):
    """Add animated intro/outro text cards."""
    info = get_video_info(input_path)
    duration = info.get("duration", 30)
    w = info.get("width", 1080)
    h = info.get("height", 1920)

    filters = []
    if intro_text:
        safe = intro_text.replace("'", "\\'")
        filters.append(
            f"drawtext=text='{safe}':fontsize=56:fontcolor=white:"
            f"fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
            f"borderw=4:bordercolor=black:"
            f"x=(w-text_w)/2:y=(h-text_h)/2:"
            f"enable='between(t,0,2)':"
            f"alpha='if(lt(t,0.5),t/0.5,if(lt(t,1.5),1,2-t))'"
        )
    if outro_text:
        safe = outro_text.replace("'", "\\'")
        outro_start = max(0, duration - 2)
        filters.append(
            f"drawtext=text='{safe}':fontsize=56:fontcolor=white:"
            f"fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
            f"borderw=4:bordercolor=black:"
            f"x=(w-text_w)/2:y=(h-text_h)/2:"
            f"enable='between(t,{outro_start},{duration})'"
        )

    if not filters:
        import shutil
        shutil.copy(str(input_path), str(output_path))
        return

    vf = ",".join(filters)
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf,
        "-c:v", "libx264", "-c:a", "copy",
        "-preset", "fast", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def speed_ramp(input_path, output_path, speed=1.0):
    """Change playback speed. Speed 0.5 = slow, 2.0 = fast."""
    speed = max(0.25, min(4.0, speed))
    vf = f"setpts={1/speed}*PTS"
    af = f"atempo={min(2.0, max(0.5, speed))}"
    if speed > 2.0:
        af = f"atempo=2.0,atempo={speed/2.0}"
    elif speed < 0.5:
        af = f"atempo=0.5,atempo={speed*2}"
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-vf", vf, "-af", af,
        "-c:v", "libx264", "-c:a", "aac",
        "-preset", "fast", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def generate_thumbnail(input_path, output_path, time=1.0):
    cmd = [
        "ffmpeg", "-y", "-i", str(input_path),
        "-ss", str(time), "-vframes", "1",
        "-q:v", "2", str(output_path)
    ]
    subprocess.run(cmd, check=True, capture_output=True)
