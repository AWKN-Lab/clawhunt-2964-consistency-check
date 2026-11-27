"""AC4：核对报告能推送到测试 webhook，地址从环境变量读取（附日志）。"""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from fixture_db import build_db  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "check_consistency.py"


class CaptureHandler(BaseHTTPRequestHandler):
    received: list[dict] = []

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        CaptureHandler.received.append({
            "path": self.path,
            "body": json.loads(body.decode("utf-8")),
        })
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *args):
        pass


def test_push_to_test_webhook(tmp_path):
    CaptureHandler.received.clear()
    server = HTTPServer(("127.0.0.1", 0), CaptureHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = "http://127.0.0.1:%d/hook/test" % server.server_address[1]
        db = build_db(tmp_path / "all.db", "all")
        report_dir = tmp_path / "reports"
        env = dict(os.environ, CHECK_WEBHOOK_URL=url)
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--db", str(db),
             "--rules", str(ROOT / "config" / "rules.yaml"),
             "--report-dir", str(report_dir), "--push"],
            capture_output=True, text=True, env=env, timeout=120)
        assert proc.returncode == 0, proc.stderr
        assert "PUSH OK" in proc.stdout
        assert len(CaptureHandler.received) == 1
        payload = CaptureHandler.received[0]["body"]
        assert payload["rule_count"] == 14
        assert payload["total_violations"] >= 14
        push_log = json.loads((report_dir / "push.log").read_text(encoding="utf-8"))
        assert push_log["attempted"] is True
        assert push_log["status"] == 200
    finally:
        server.shutdown()
        server.server_close()


def test_push_skipped_without_env_var(tmp_path):
    db = build_db(tmp_path / "clean.db", "clean")
    report_dir = tmp_path / "reports"
    env = dict(os.environ)
    env.pop("CHECK_WEBHOOK_URL", None)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--db", str(db),
         "--rules", str(ROOT / "config" / "rules.yaml"),
         "--report-dir", str(report_dir), "--push"],
        capture_output=True, text=True, env=env, timeout=120)
    assert proc.returncode == 0, proc.stderr
    assert "PUSH SKIPPED" in proc.stdout
    push_log = json.loads((report_dir / "push.log").read_text(encoding="utf-8"))
    assert push_log["attempted"] is False
