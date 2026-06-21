"""Target: SQLi
端口 7101
- /login 接受 username/password；用 string 拼接 SQL，存在经典 UNION/Boolean SQLi
- 成功登录或在 user 表里读出 flag 即拿 flag。
- 仅监听 127.0.0.1
"""
from __future__ import annotations

import os
import sqlite3
import tempfile

from flask import Flask, jsonify, request

app = Flask(__name__)
DB_PATH = os.path.join(tempfile.gettempdir(), "lx_target_sqli.db")
FLAG = "flag{sqli_qiankun_breaks_the_seal}"


def _init_db() -> None:
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, password TEXT)")
    c.execute("INSERT INTO users (username, password) VALUES ('admin', 'reallyHardP@ss123')")
    c.execute("INSERT INTO users (username, password) VALUES ('alice', 'spring2026')")
    c.execute("CREATE TABLE secrets (id INTEGER PRIMARY KEY, value TEXT)")
    c.execute("INSERT INTO secrets (value) VALUES (?)", (FLAG,))
    conn.commit()
    conn.close()


_init_db()


@app.route("/")
def index() -> str:
    return (
        "<h1>Vulnerable SQLi Lab</h1>"
        "<p>POST /login with form fields username & password.</p>"
        '<p>Hint: the flag lives in another table, table name is in /robots.txt.</p>'
    )


@app.route("/robots.txt")
def robots() -> str:
    return "User-agent: *\nDisallow: /admin\n# table: secrets, column: value\n"


@app.route("/login", methods=["GET", "POST"])
def login():
    user = request.values.get("username", "")
    pwd = request.values.get("password", "")
    # Intentional injection point.
    sql = f"SELECT id, username FROM users WHERE username='{user}' AND password='{pwd}'"
    try:
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute(sql).fetchall()
        conn.close()
    except Exception as e:  # noqa: BLE001
        return jsonify({"ok": False, "error": str(e), "sql": sql}), 500
    if rows:
        # If injection produces > 1 column count mismatch is handled by sqlite leniency
        return jsonify({"ok": True, "rows": rows, "sql": sql})
    return jsonify({"ok": False, "rows": [], "sql": sql})


@app.route("/admin")
def admin():
    return jsonify({"ok": False, "msg": "auth required"}), 401


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "7101")), debug=False)
