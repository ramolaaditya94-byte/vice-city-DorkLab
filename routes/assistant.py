"""AI chat (Developer mode): talk normally; search requests come back as ready Google and YouTube suggestions."""
from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import login_required

from routes.common import developer_required, my_engagements
from utils import gate
from utils.assistant import STARTERS, chat

bp = Blueprint("assistant", __name__, url_prefix="/assistant")


@bp.route("/")
@login_required
@developer_required
def index():
    return render_template("assistant.html", starters=STARTERS)


@bp.route("/api/chat", methods=["POST"])
@login_required
@developer_required
def chat_api():
    data = request.get_json(silent=True) or {}
    history = data.get("history") if isinstance(data.get("history"), list) else []
    result = chat(str(data.get("message", "")), str(data.get("site", "") or "example.com"),
                  current_app.config.get("AI_API_KEY", ""), current_app.config.get("AI_MODEL", ""), history)
    if "error" in result:
        return jsonify(result), 400
    engagements = my_engagements()
    for s in result["suggestions"]:
        s["gate"] = gate.check(s["query"], engagements) if s["engine"] == "google" else \
            {"ok": True, "level": "research", "title": "YouTube search", "detail": "Searches videos only."}
    return jsonify(result)
