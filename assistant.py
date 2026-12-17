"""Local desktop entry point for the BOCHK monitor fork (single user)."""

import secrets
import threading
import webbrowser

from flask import Flask, abort, jsonify, render_template, request
from waitress import create_server

from src.assistant_service import Assistant, mail_ready
from src.config import get_data_dir, setting
from src.instance import instance_lock
from src.ledger import Conflict, Ledger
from src.preferences import BRANCHES, DISTRICTS, LANDING, now


def create_app(service, port, token):
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=16384, TRUSTED_HOSTS=["127.0.0.1"])
    host = f"127.0.0.1:{port}"

    @app.before_request
    def secure():
        if request.host != host or request.remote_addr != "127.0.0.1":
            abort(403)
        if request.path.startswith("/api/"):
            key = request.headers.get("X-Assistant-Key", "")
            if not key.isascii() or not secrets.compare_digest(key, token):
                abort(403)
            if request.method == "POST" and (
                request.headers.get("Origin") != "http://" + host or not request.is_json
            ):
                abort(403)

    @app.after_request
    def private(response):
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            }
        )
        return response

    @app.get("/")
    def index():
        return render_template("assistant.html", official=LANDING)

    @app.get("/api/v1/setup")
    def setup():
        return jsonify(
            today=now().date().isoformat(),
            districts=DISTRICTS,
            branches=list(BRANCHES.values()),
            rule=service.ledger.load(),
            mail=mail_ready(),
        )

    @app.get("/api/v1/state")
    def state():
        return jsonify(service.state())

    @app.post("/api/v1/<action>")
    def command(action):
        try:
            body = request.get_json(silent=True)
        except RecursionError:
            return jsonify(error="请求嵌套过深。"), 400
        if not isinstance(body, dict):
            return jsonify(error="请提供有效的 JSON 对象。"), 400
        try:
            service.command(action, body)
        except ValueError as exc:
            return jsonify(error=str(exc)), 400
        except Conflict as exc:
            return jsonify(error=str(exc)), 409
        return jsonify(ok=True), 202

    return app


def main():
    directory = get_data_dir()
    try:
        port = int(setting("ASSISTANT_PORT", "5178"))
        if not 1024 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise SystemExit("ASSISTANT_PORT 需要是 1024 到 65535 之间的端口号。") from None
    try:
        with instance_lock(directory):
            serve(directory, port)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    except OSError:
        raise SystemExit("无法启动，请检查端口占用和数据目录权限。") from None


def serve(directory, port):
    token = secrets.token_urlsafe(32)
    assistant = Assistant(Ledger(directory / "assistant.sqlite3"))
    server = create_server(
        create_app(assistant, port, token),
        host="127.0.0.1",
        port=port,
        threads=4,
        max_request_body_size=16384,
        clear_untrusted_proxy_headers=True,
    )
    work = threading.Thread(target=assistant.worker, name="booking-worker", daemon=True)
    work.start()
    print(f"预约助手已在本机端口 {port} 启动。请保留此窗口。按 Ctrl+C 停止。")
    # Fragment stays out of HTTP requests and logs. A refresh uses sessionStorage.
    link = f"http://127.0.0.1:{port}/#{token}"
    try:
        webbrowser.open(link)
        server.run()
    finally:
        assistant.stop_event.set()
        assistant.shutdown.set()
        work.join(timeout=25)
        server.close()


if __name__ == "__main__":
    main()
