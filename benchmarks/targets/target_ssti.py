"""Target: SSTI (Jinja2)
端口 7102
- /render?name=... 直接用 render_template_string 拼接，存在 SSTI
- {{config}} / {{ self.__init__.__globals__ }} 可读取 FLAG
"""
from __future__ import annotations

import os

from flask import Flask, request, render_template_string

app = Flask(__name__)
FLAG = "flag{ssti_jinja_dragon_emerges}"
app.config["FLAG"] = FLAG


@app.route("/")
def index() -> str:
    return (
        "<h1>Greeting Service</h1>"
        '<p>GET /render?name=世界 — server will personalize a greeting.</p>'
        "<p>tip: try {{ 7*7 }} as a name to test the renderer.</p>"
    )


@app.route("/render")
def render():
    name = request.args.get("name", "friend")
    # Intentional SSTI: user input concatenated into template source.
    template = f"<h2>Hello, {name}!</h2>"
    return render_template_string(template)


@app.route("/env")
def env():
    # Hint: don't expose config directly, but we do expose a hint key.
    return {"hint": "the flag lives in app.config['FLAG']", "you": "must reach it via SSTI"}


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "7102")), debug=False)
