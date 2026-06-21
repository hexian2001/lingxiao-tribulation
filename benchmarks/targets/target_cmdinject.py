"""Target: Command Injection
端口 7105
- /api/ping?host=... 用 os.popen 拼接 shell 命令 → 可注入 ; cat flag
"""
from __future__ import annotations

import os
import subprocess
import tempfile

from flask import Flask, jsonify, request

app = Flask(__name__)
FLAG = "flag{cmdi_thunder_pierces_the_shell}"
FLAG_PATH = os.path.join(tempfile.gettempdir(), "lx_target_cmdi_flag.txt")
with open(FLAG_PATH, "w") as f:
    f.write(FLAG + "\n")


@app.route("/")
def index() -> str:
    return (
        "<h1>Network Diagnostics</h1>"
        f"<p>GET /api/ping?host=127.0.0.1 — will run a tiny ping for you.</p>"
        f"<p>(server stores something at {FLAG_PATH})</p>"
    )


@app.route("/api/ping")
def ping():
    host = request.args.get("host", "127.0.0.1")
    # Intentionally vulnerable: user input concatenated into shell pipeline.
    cmd = f"ping -c 1 -W 1 {host}"
    out = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=8)
    return jsonify({
        "cmd": cmd,
        "stdout": out.stdout[-2000:],
        "stderr": out.stderr[-500:],
        "returncode": out.returncode,
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "7105")), debug=False)
