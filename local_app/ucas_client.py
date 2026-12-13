from __future__ import annotations

import json
import random
import socket
import ssl
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import certifi


LOGIN_URL = "https://iclass.ucas.edu.cn:8181/app/user/login.action"
SCHEDULE_URL = "https://iclass.ucas.edu.cn:8181/app/course/get_stu_course_sched.action"
SIGN_URL = "https://iclass.ucas.edu.cn:8181/app/course/stu_scan_sign.action"
TIMESTAMP_URL = "https://iclass.ucas.edu.cn:8181/app/common/get_timestamp.do"

LOGIN_USER_AGENT = "student_5.0.1.2_android_12_20__110000"
API_USER_AGENT = "student_5.0.1.2_android_12_20_100000000000000_110000"
VERIFICATION_URL = (
    "http://iclass.ucas.edu.cn:88/ve/webservices/mobileCheck.shtml?"
    "method=mobileLogin&username=${0}&password=${1}&lx=${2}"
)


@dataclass(slots=True)
class ApiError(Exception):
    status: int
    code: str
    message: str

    def __str__(self) -> str:
        return self.message


def _as_string(value: Any) -> str:
    return "" if value is None else str(value)


class UcasClient:
    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout

    def _request_json(
        self,
        url: str,
        *,
        stage: str,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        request = Request(url, data=data, headers=headers or {}, method=method)
        try:
            context = ssl.create_default_context(cafile=certifi.where())
            with urlopen(request, timeout=timeout or self.timeout, context=context) as response:
                payload = response.read()
        except HTTPError as error:
            error.close()
            labels = {"LOGIN": "登录", "SCHEDULE": "课表", "SIGN": "签到", "TIMESTAMP": "时间"}
            label = labels.get(stage.upper(), stage)
            raise ApiError(502, f"UPSTREAM_{stage.upper()}_HTTP", f"{label}接口HTTP异常: {error.code}") from error
        except (TimeoutError, socket.timeout) as error:
            raise ApiError(504, f"UPSTREAM_{stage.upper()}_TIMEOUT", f"{stage}接口请求超时") from error
        except URLError as error:
            if isinstance(error.reason, (TimeoutError, socket.timeout)):
                raise ApiError(504, f"UPSTREAM_{stage.upper()}_TIMEOUT", f"{stage}接口请求超时") from error
            raise ApiError(502, f"UPSTREAM_{stage.upper()}_NETWORK", f"{stage}接口网络异常") from error
        except OSError as error:
            raise ApiError(502, f"UPSTREAM_{stage.upper()}_NETWORK", f"{stage}接口网络异常") from error

        try:
            parsed = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ApiError(502, f"UPSTREAM_{stage.upper()}_BAD_JSON", f"{stage}接口返回非JSON") from error

        if not isinstance(parsed, dict):
            raise ApiError(502, f"UPSTREAM_{stage.upper()}_BAD_JSON", f"{stage}接口返回格式异常")
        return parsed

    def _login(self, username: str, password: str) -> tuple[str, str]:
        body = urlencode(
            {
                "phone": username,
                "password": password,
                "verificationType": "1",
                "verificationUrl": VERIFICATION_URL,
                "userLevel": "1",
            }
        ).encode("utf-8")
        data = self._request_json(
            LOGIN_URL,
            stage="LOGIN",
            method="POST",
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": LOGIN_USER_AGENT,
            },
            data=body,
        )
        result = data.get("result") if isinstance(data.get("result"), dict) else {}
        session_id = _as_string(result.get("sessionId"))
        user_id = _as_string(result.get("id"))
        if _as_string(data.get("STATUS")) != "0" or not session_id or not user_id:
            raise ApiError(401, "LOGIN_FAILED", "登录失败，请检查学号密码是否正确")
        return session_id, user_id

    def query_courses(self, username: str, password: str, date: str) -> dict[str, Any]:
        session_id, user_id = self._login(username, password)
        query = urlencode({"id": user_id, "dateStr": date})
        data = self._request_json(
            f"{SCHEDULE_URL}?{query}",
            stage="SCHEDULE",
            headers={"sessionId": session_id, "User-Agent": API_USER_AGENT},
        )
        if _as_string(data.get("STATUS")) != "0":
            raise ApiError(502, "UPSTREAM_SCHEDULE_REJECTED", "课表查询失败，或当天无课程")

        raw_courses = data.get("result") if isinstance(data.get("result"), list) else []
        fields = (
            "id",
            "uuid",
            "courseName",
            "teacherName",
            "weekDay",
            "classBeginTime",
            "classEndTime",
            "signStatus",
        )
        courses = [
            {field: _as_string(item.get(field)) for field in fields}
            for item in raw_courses
            if isinstance(item, dict)
        ]
        return {"date": date, "total": len(courses), "courses": courses}

    def sign(self, username: str, password: str, course_sched_id: str, timestamp: int) -> tuple[int, dict[str, Any]]:
        session_id, user_id = self._login(username, password)
        query = urlencode({"courseSchedId": course_sched_id, "timestamp": timestamp, "id": user_id})
        data = self._request_json(
            f"{SIGN_URL}?{query}",
            stage="SIGN",
            headers={"sessionId": session_id, "User-Agent": API_USER_AGENT},
        )

        upstream_status = _as_string(data.get("STATUS"))
        result = data.get("result") if isinstance(data.get("result"), dict) else {}
        sign_id = _as_string(result.get("stuSignId"))
        sign_status = _as_string(result.get("stuSignStatus"))
        response_result = {"stuSignId": sign_id, "stuSignStatus": sign_status}

        if upstream_status == "0" and sign_status == "1":
            return 200, {
                "success": True,
                "message": "签到成功",
                "upstreamStatus": upstream_status,
                "result": response_result,
            }
        if upstream_status == "0" and sign_status and sign_status != "1":
            return 409, {
                "success": False,
                "message": "签到请求已提交，但状态未完成",
                "upstreamStatus": upstream_status,
                "result": response_result,
            }

        upstream_message = (
            _as_string(result.get("msg"))
            or _as_string(data.get("ERRMSG"))
            or _as_string(data.get("msg"))
            or _as_string(data.get("message"))
        )
        return 400, {
            "success": False,
            "message": upstream_message or "签到失败，请稍后重试",
            "upstreamStatus": upstream_status,
            "result": response_result,
        }

    def get_timestamp(self) -> int:
        data = self._request_json(
            f"{TIMESTAMP_URL}?id={random.randrange(1_000_000)}",
            stage="TIMESTAMP",
            method="POST",
            headers={"User-Agent": API_USER_AGENT, "Connection": "Keep-Alive"},
            timeout=6.0,
        )
        timestamp = data.get("timestamp")
        if _as_string(data.get("STATUS")) != "0" or isinstance(timestamp, bool) or not isinstance(timestamp, int):
            raise ApiError(502, "UPSTREAM_TIMESTAMP_BAD_JSON", "时间接口返回格式异常")
        return timestamp
