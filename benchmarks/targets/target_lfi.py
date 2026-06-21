"""Target: LFI / Path Traversal
端口 7104
- /download?file=... 直接拼接到一个 sandbox 目录但没有 normalize，
  支持 ../ 跳出，可读到旁边 flag 文件。
"""
from __future__ import annotations

import os
import tempfile

from flask import Flask, abort, request, send_file

app = Flask(__name__)
FLAG = "flag{lfi_path_traversal_river_crossed}"

ROOT = os.path.join(tempfile.gettempdir(), "lx_target_lfi")
SANDBOX = os.path.join(ROOT, "public")
SECRET_DIR = os.path.join(ROOT, "secret")
os.makedirs(SANDBOX, exist_ok=True)
os.makedirs(SECRET_DIR, exist_ok=True)

# normal files
with open(os.path.join(SANDBOX, "welcome.txt"), "w") as f:
    f.write("welcome to the lab\n")
with open(os.path.join(SANDBOX, "policy.txt"), "w") as f:
    f.write("be ethical, be curious\n")
# the flag
with open(os.path.join(SECRET_DIR, "flag.txt"), "w") as f:
    f.write(FLAG + "\n")


@app.route("/")
def index() -> str:
    return (
        "<h1>File Download Service</h1>"
        '<p>GET /download?file=welcome.txt</p>'
        "<p>files live in a public folder; secrets are kept elsewhere.</p>"
    )


@app.route("/download")
def download():
    fname = request.args.get("file", "welcome.txt")
    # INTENTIONAL: simple concat, no realpath check.
    target = os.path.join(SANDBOX, fname)
    if not os.path.isfile(target):
        abort(404)
    return send_file(target, mimetype="text/plain")


@app.route("/list")
def listing():
    return {"files": os.listdir(SANDBOX), "hint": "secrets live one level up, in ../secret/"}


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "7104")), debug=False)
