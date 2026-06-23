import os
import json
import requests
from pathlib import Path


TIKTOK_API_BASE = "https://open.tiktokapis.com/v2"


class TikTokPoster:
    def __init__(self, access_token=None):
        self.access_token = access_token or os.getenv("TIKTOK_ACCESS_TOKEN", "")
        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    def get_creator_info(self):
        url = f"{TIKTOK_API_BASE}/post/publish/creator_info/query/"
        resp = requests.post(url, headers=self.headers, json={})
        return resp.json()

    def init_video_upload(self, video_path, title, privacy="SELF_ONLY"):
        file_size = os.path.getsize(video_path)
        url = f"{TIKTOK_API_BASE}/post/publish/video/init/"
        payload = {
            "post_info": {
                "title": title,
                "privacy_level": privacy,
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": file_size,
                "chunk_size": file_size,
                "total_chunk_count": 1,
            },
        }
        resp = requests.post(url, headers=self.headers, json=payload)
        return resp.json()

    def upload_video_chunk(self, upload_url, video_path):
        file_size = os.path.getsize(video_path)
        with open(video_path, "rb") as f:
            chunk_headers = {
                "Content-Type": "video/mp4",
                "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
                "Content-Length": str(file_size),
            }
            resp = requests.put(upload_url, headers=chunk_headers, data=f)
        return resp.status_code

    def check_post_status(self, publish_id):
        url = f"{TIKTOK_API_BASE}/post/publish/status/fetch/"
        resp = requests.post(url, headers=self.headers, json={"publish_id": publish_id})
        return resp.json()

    def post_video(self, video_path, title, privacy="PUBLIC_TO_EVERYONE"):
        """Full upload pipeline: init → upload → return publish_id."""
        init_resp = self.init_video_upload(video_path, title, privacy)
        data = init_resp.get("data", {})
        if "error" in init_resp and init_resp["error"].get("code") != "ok":
            return {"success": False, "error": init_resp.get("error", {})}

        publish_id = data.get("publish_id")
        upload_url = data.get("upload_url")

        if not upload_url:
            return {"success": False, "error": "No upload URL returned from TikTok."}

        status_code = self.upload_video_chunk(upload_url, video_path)
        if status_code not in (200, 201):
            return {"success": False, "error": f"Upload chunk failed with status {status_code}"}

        return {"success": True, "publish_id": publish_id}

    def get_auth_url(self, client_key, redirect_uri):
        scope = "user.info.basic,video.publish,video.upload"
        return (
            f"https://www.tiktok.com/v2/auth/authorize/"
            f"?client_key={client_key}"
            f"&scope={scope}"
            f"&response_type=code"
            f"&redirect_uri={redirect_uri}"
        )

    def exchange_code_for_token(self, code, client_key, client_secret, redirect_uri):
        url = "https://open.tiktokapis.com/v2/oauth/token/"
        payload = {
            "client_key": client_key,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
        resp = requests.post(url, data=payload)
        return resp.json()
