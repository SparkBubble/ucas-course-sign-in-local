from __future__ import annotations

import json
import logging
import mimetypes
import re
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import unquote, urlsplit

from .qr import make_qr_svg
from .ucas_client import ApiError, UcasClient


MAX_REQUEST_BYTES = 16 * 1024
USERNAME_MAX_LENGTH = 40
PASSWORD_MAX_LENGTH = 80
DATE_PATTERN = re.compile(r"^\d{8}$")
COURSE_ID_PATTERN = re.compile(r"^\d{7}$")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' blob: data:; style-src 'self'; "
        "script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    ),
}


class LocalAppServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], handler: type[BaseHTTPRequestHandler]) -> None:
        super().__init__(server_address, handler)


def create_handler(static_root: Path, client: UcasClient | None = None) -> type[BaseHTTPRequestHandler]:
    resolved_root = static_root.resolve()
    ucas = client or UcasClient()

    class LocalAppHandler(BaseHTTPRequestHandler):
        server_version = "UCASLocal/1.0"
        sys_version = ""

        def version_string(self) -> str:
            return self.server_version

        def log_message(self, format: str, *args: Any) -> None:
            logging.info("%s - %s", self.client_address[0], format % args)

        def _send_headers(self, status: int, content_type: str, content_length: int, *, api: bool = False) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(content_length))
            self.send_header("Cache-Control", "no-store" if api else "no-cache")
            for name, value in SECURITY_HEADERS.items():
                self.send_header(name, value)
            self.end_headers()

        def _send_json(self, status: int, body: dict[str, Any]) -> None:
            payload = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            self._send_headers(status, "application/json; charset=utf-8", len(payload), api=True)
            if self.command != "HEAD":
                self.wfile.write(payload)

        def _send_bytes(self, status: int, content_type: str, payload: bytes, *, api: bool = False) -> None:
            self._send_headers(status, content_type, len(payload), api=api)
            if self.command != "HEAD":
                self.wfile.write(payload)

        def _same_origin(self) -> bool:
            origin = self.headers.get("Origin")
            if not origin:
                return True
            parsed = urlsplit(origin)
            return (
                parsed.scheme == "http"
                and parsed.hostname in {"127.0.0.1", "localhost"}
                and parsed.netloc == self.headers.get("Host")
            )

        def _local_host(self) -> bool:
            host = self.headers.get("Host", "").split(":", 1)[0].lower()
            return host in {"127.0.0.1", "localhost"}

        def _read_json(self) -> dict[str, Any] | None:
            if "application/json" not in self.headers.get("Content-Type", "").lower():
                self._send_json(415, {"message": "请求格式错误，请使用 application/json"})
                return None
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"message": "请求长度无效"})
                return None
            if length <= 0 or length > MAX_REQUEST_BYTES:
                self._send_json(413, {"message": "请求体为空或过大"})
                return None
            try:
                body = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"message": "请求体 JSON 格式错误"})
                return None
            if not isinstance(body, dict):
                self._send_json(400, {"message": "请求体必须是 JSON 对象"})
                return None
            return body

        def _credentials(self, body: dict[str, Any]) -> tuple[str, str] | None:
            username = str(body.get("username", "")).strip()
            password = str(body.get("password", ""))
            if (
                not username
                or not password
                or len(username) > USERNAME_MAX_LENGTH
                or len(password) > PASSWORD_MAX_LENGTH
                or any(character.isspace() for character in username)
            ):
                self._send_json(400, {"message": "学号或密码格式错误"})
                return None
            return username, password

        def _run_api(self, action: Callable[[], tuple[int, dict[str, Any]] | dict[str, Any]]) -> None:
            try:
                result = action()
                if isinstance(result, tuple):
                    status, body = result
                else:
                    status, body = 200, result
                self._send_json(status, body)
            except ApiError as error:
                self._send_json(error.status, {"message": error.message, "code": error.code})
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception:
                logging.exception("Unexpected local API error")
                try:
                    self._send_json(500, {"message": "本地服务暂时不可用", "code": "UNEXPECTED_ERROR"})
                except (BrokenPipeError, ConnectionResetError):
                    return

        def _serve_static(self) -> None:
            path = unquote(urlsplit(self.path).path)
            relative = "index.html" if path == "/" else path.lstrip("/")
            candidate = (resolved_root / relative).resolve()
            if not candidate.is_relative_to(resolved_root) or not candidate.is_file():
                candidate = resolved_root / "404.html"
            if not candidate.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            payload = candidate.read_bytes()
            content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
            if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
                content_type += "; charset=utf-8"
            self._send_headers(200 if candidate.name != "404.html" else 404, content_type, len(payload))
            if self.command != "HEAD":
                self.wfile.write(payload)

        def do_GET(self) -> None:
            if not self._local_host():
                self._send_json(403, {"message": "非法 Host"})
                return
            if urlsplit(self.path).path == "/api/course-uuid/timestamp":
                self._run_api(lambda: {"success": True, "timestamp": ucas.get_timestamp()})
                return
            self._serve_static()

        def do_HEAD(self) -> None:
            if not self._local_host():
                self._send_json(403, {"message": "非法 Host"})
                return
            self._serve_static()

        def do_POST(self) -> None:
            if not self._local_host() or not self._same_origin():
                self._send_json(403, {"message": "非法来源请求"})
                return
            body = self._read_json()
            if body is None:
                return
            path = urlsplit(self.path).path

            if path == "/api/qrcode":
                text = body.get("text")
                if not isinstance(text, str) or not text or len(text) > 2048:
                    self._send_json(400, {"message": "二维码内容为空或过长"})
                    return
                try:
                    self._send_bytes(200, "image/svg+xml; charset=utf-8", make_qr_svg(text), api=True)
                except (ValueError, OverflowError):
                    self._send_json(400, {"message": "二维码内容无法编码"})
                return

            if path == "/api/shutdown":
                self._send_json(200, {"success": True, "message": "本地服务已关闭"})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return

            credentials = self._credentials(body)
            if credentials is None:
                return
            username, password = credentials
            if path == "/api/course-uuid/query":
                date = str(body.get("date", "")).replace("-", "").strip()
                if not DATE_PATTERN.fullmatch(date):
                    self._send_json(400, {"message": "日期格式错误，请使用 yyyyMMdd 或 yyyy-MM-dd"})
                    return
                self._run_api(lambda: ucas.query_courses(username, password, date))
                return

            if path == "/api/course-uuid/sign":
                course_id = str(body.get("courseSchedId", body.get("timeTableId", ""))).strip()
                if not COURSE_ID_PATTERN.fullmatch(course_id):
                    self._send_json(400, {"message": "课程 ID 格式错误"})
                    return
                raw_timestamp = body.get("timestamp")
                timestamp = raw_timestamp if isinstance(raw_timestamp, int) and not isinstance(raw_timestamp, bool) else 0
                if timestamp <= 0:
                    timestamp = int(time.time() * 1000)
                self._run_api(lambda: ucas.sign(username, password, course_id, timestamp))
                return

            self._send_json(404, {"message": "接口不存在"})

    return LocalAppHandler
