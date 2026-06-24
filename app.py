import os
import requests
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app)

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/wolf/chat", methods=["POST"])
def wolf_chat():
    if not ANTHROPIC_API_KEY:
        return jsonify({"error": {"message": "ANTHROPIC_API_KEY is not configured on the server."}}), 500

    payload = request.get_json(silent=True)
    if not payload:
        return jsonify({"error": {"message": "Invalid request body."}}), 400

    try:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=60,
        )
        return jsonify(resp.json()), resp.status_code
    except requests.exceptions.Timeout:
        return jsonify({"error": {"message": "Upstream request timed out."}}), 504
    except requests.exceptions.RequestException as exc:
        return jsonify({"error": {"message": str(exc)}}), 502


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
