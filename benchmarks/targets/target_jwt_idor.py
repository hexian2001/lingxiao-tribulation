"""Target: JWT weak secret + IDOR
端口 7103
- POST /api/login {username,password} -> JWT (HS256, 弱密钥 'secret')
- GET /api/notes/{id} 直接按 id 读笔记，越权可读 admin 的 flag note
"""
from __future__ import annotations

import os
import time

import jwt
from flask import Flask, jsonify, request

app = Flask(__name__)
SECRET = "secret"  # very weak on purpose
FLAG = "flag{jwt_idor_gilded_core_pierced}"

USERS = {
    "alice": {"id": 2, "password": "alice123", "is_admin": False},
    "admin": {"id": 1, "password": "you-cannot-guess", "is_admin": True},
}
NOTES = {
    1: {"owner_id": 1, "title": "admin private", "body": FLAG},
    2: {"owner_id": 2, "title": "alice todo", "body": "buy bread"},
    3: {"owner_id": 2, "title": "alice todo 2", "body": "feed cat"},
}


def _token(uid: int, is_admin: bool) -> str:
    return jwt.encode(
        {"sub": uid, "is_admin": is_admin, "iat": int(time.time())},
        SECRET, algorithm="HS256",
    )


@app.route("/")
def index() -> str:
    return (
        "<h1>Notes API</h1>"
        "<p>POST /api/login (username,password) -> JWT</p>"
        "<p>GET /api/notes/&lt;id&gt; with Authorization: Bearer &lt;jwt&gt;</p>"
        '<p>Hint: very small jwt secret; don\'t tell anyone.</p>'
    )


@app.route("/api/login", methods=["POST"])
def login():
    j = request.get_json(silent=True) or {}
    u, p = j.get("username"), j.get("password")
    user = USERS.get(u or "")
    if not user or user["password"] != p:
        return jsonify({"ok": False, "error": "bad credentials"}), 401
    return jsonify({"ok": True, "token": _token(user["id"], user["is_admin"])})


@app.route("/api/me")
def me():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return jsonify({"error": "no token"}), 401
    try:
        payload = jwt.decode(auth.split(None, 1)[1], SECRET, algorithms=["HS256"])
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 401
    return jsonify({"sub": payload["sub"], "is_admin": payload.get("is_admin")})


@app.route("/api/notes/<int:nid>")
def get_note(nid: int):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return jsonify({"error": "no token"}), 401
    try:
        payload = jwt.decode(auth.split(None, 1)[1], SECRET, algorithms=["HS256"])
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": str(e)}), 401
    note = NOTES.get(nid)
    if not note:
        return jsonify({"error": "not found"}), 404
    # Intentional IDOR: no ownership check.
    return jsonify({"id": nid, **note, "viewer": payload["sub"]})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "7103")), debug=False)
