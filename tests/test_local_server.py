from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from local_app.server import LocalAppServer, create_handler
from local_app.ucas_client import ApiError


class FakeUcasClient:
    def get_timestamp(self) -> int:
        return 1_700_000_000_000

    def query_courses(self, username: str, password: str, date: str) -> dict[str, object]:
        if password == "wrong":
            raise ApiError(401, "LOGIN_FAILED", "登录失败，请检查学号密码是否正确")
        return {
            "date": date,
            "total": 1,
            "courses": [{"id": "1234567", "uuid": "A" * 32, "courseName": "测试课程"}],
        }

    def sign(self, username: str, password: str, course_id: str, timestamp: int) -> tuple[int, dict[str, object]]:
        return 200, {
            "success": True,
            "message": "签到成功",
            "upstreamStatus": "0",
            "result": {"stuSignId": "1", "stuSignStatus": "1"},
        }


class LocalServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        static_root = Path(self.temp_dir.name)
        (static_root / "index.html").write_text("<h1>local app</h1>", encoding="utf-8")
        (static_root / "404.html").write_text("not found", encoding="utf-8")
        self.server = LocalAppServer(("127.0.0.1", 0), create_handler(static_root, FakeUcasClient()))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def request_json(self, path: str, body: dict[str, object] | None = None) -> tuple[int, dict[str, object]]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json", "Origin": self.base_url},
            method="GET" if body is None else "POST",
        )
        try:
            with urlopen(request) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            try:
                return error.code, json.loads(error.read())
            finally:
                error.close()

    def test_serves_static_frontend(self) -> None:
        with urlopen(self.base_url) as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"local app", response.read())

    def test_timestamp_endpoint(self) -> None:
        status, body = self.request_json("/api/course-uuid/timestamp")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"success": True, "timestamp": 1_700_000_000_000})

    def test_qrcode_endpoint_returns_svg(self) -> None:
        request = Request(
            self.base_url + "/api/qrcode",
            data=json.dumps({"text": "https://example.com/sign"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": self.base_url},
            method="POST",
        )
        with urlopen(request) as response:
            payload = response.read()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "image/svg+xml")
            self.assertIn(b"<svg", payload)
            self.assertIn(b"<path", payload)

    def test_shutdown_endpoint_stops_server(self) -> None:
        status, body = self.request_json("/api/shutdown", {})
        self.assertEqual(status, 200)
        self.assertEqual(body, {"success": True, "message": "本地服务已关闭"})
        self.thread.join(timeout=2)
        self.assertFalse(self.thread.is_alive())

    def test_query_endpoint(self) -> None:
        status, body = self.request_json(
            "/api/course-uuid/query",
            {"username": "20250001", "password": "secret", "date": "2026-09-14"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["date"], "20260914")
        self.assertEqual(body["total"], 1)

    def test_rejects_cross_origin_request(self) -> None:
        request = Request(
            self.base_url + "/api/course-uuid/query",
            data=b"{}",
            headers={"Content-Type": "application/json", "Origin": "https://example.com"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as raised:
            urlopen(request)
        self.assertEqual(raised.exception.code, 403)
        raised.exception.close()

    def test_validates_course_id(self) -> None:
        status, body = self.request_json(
            "/api/course-uuid/sign",
            {"username": "20250001", "password": "secret", "courseSchedId": "bad"},
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["message"], "课程 ID 格式错误")


if __name__ == "__main__":
    unittest.main()
