from __future__ import annotations

import unittest
from typing import Any

from local_app.ucas_client import ApiError, UcasClient


class StubUcasClient(UcasClient):
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        super().__init__()
        self.responses = iter(responses)
        self.calls: list[dict[str, Any]] = []

    def _request_json(self, url: str, **kwargs: Any) -> dict[str, Any]:
        self.calls.append({"url": url, **kwargs})
        return next(self.responses)


class UcasClientTests(unittest.TestCase):
    def test_query_logs_in_and_sanitizes_courses(self) -> None:
        client = StubUcasClient(
            [
                {"STATUS": "0", "result": {"sessionId": "session", "id": 42}},
                {
                    "STATUS": "0",
                    "result": [
                        {
                            "id": 1234567,
                            "uuid": None,
                            "courseName": "测试课程",
                            "teacherName": "教师",
                        }
                    ],
                },
            ]
        )

        result = client.query_courses("student", "secret", "20260914")

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["courses"][0]["id"], "1234567")
        self.assertEqual(result["courses"][0]["uuid"], "")
        self.assertEqual(client.calls[1]["headers"]["sessionId"], "session")
        self.assertIn("dateStr=20260914", client.calls[1]["url"])

    def test_login_failure_does_not_call_follow_up_endpoint(self) -> None:
        client = StubUcasClient([{"STATUS": "1", "result": {}}])

        with self.assertRaises(ApiError) as raised:
            client.query_courses("student", "wrong", "20260914")

        self.assertEqual(raised.exception.status, 401)
        self.assertEqual(len(client.calls), 1)

    def test_sign_success_preserves_frontend_response_contract(self) -> None:
        client = StubUcasClient(
            [
                {"STATUS": "0", "result": {"sessionId": "session", "id": "user"}},
                {"STATUS": "0", "result": {"stuSignId": 9, "stuSignStatus": "1"}},
            ]
        )

        status, result = client.sign("student", "secret", "1234567", 1_700_000_000_000)

        self.assertEqual(status, 200)
        self.assertTrue(result["success"])
        self.assertEqual(result["result"], {"stuSignId": "9", "stuSignStatus": "1"})
        self.assertIn("courseSchedId=1234567", client.calls[1]["url"])

    def test_sign_uses_upstream_error_message(self) -> None:
        client = StubUcasClient(
            [
                {"STATUS": "0", "result": {"sessionId": "session", "id": "user"}},
                {"STATUS": "1", "ERRCODE": "101", "ERRMSG": "未在上课时间"},
            ]
        )

        status, result = client.sign("student", "secret", "1234567", 1_700_000_000_000)

        self.assertEqual(status, 400)
        self.assertEqual(result["message"], "未在上课时间")


if __name__ == "__main__":
    unittest.main()
