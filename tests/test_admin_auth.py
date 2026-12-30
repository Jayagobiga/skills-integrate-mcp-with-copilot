import asyncio
import json
import os
import stat
import tempfile
import unittest
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import unquote, urlsplit

from src import auth
from src.app import app


def send_request(
    method: str,
    url: str,
    *,
    body: bytes = b"",
    cookie: str | None = None,
) -> tuple[int, dict[str, str], bytes]:
    async def send_asgi_request() -> tuple[int, dict[str, str], bytes]:
        parsed_url = urlsplit(url)
        headers = []
        if body:
            headers.extend(
                [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ]
            )
        if cookie is not None:
            headers.append(
                (
                    b"cookie",
                    f"{auth.SESSION_COOKIE_NAME}={cookie}".encode("ascii"),
                )
            )

        request_sent = False
        response_messages = []

        async def receive() -> dict[str, object]:
            nonlocal request_sent
            if request_sent:
                return {"type": "http.disconnect"}
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def respond(message: dict[str, object]) -> None:
            response_messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": unquote(parsed_url.path),
            "raw_path": parsed_url.path.encode("ascii"),
            "query_string": parsed_url.query.encode("ascii"),
            "root_path": "",
            "headers": headers,
            "client": ("testclient", 123),
            "server": ("testserver", 80),
        }
        await app(scope, receive, respond)

        start = next(
            message
            for message in response_messages
            if message["type"] == "http.response.start"
        )
        response_headers = {
            name.decode("latin-1").lower(): value.decode("latin-1")
            for name, value in start["headers"]
        }
        response_body = b"".join(
            message.get("body", b"")
            for message in response_messages
            if message["type"] == "http.response.body"
        )
        return start["status"], response_headers, response_body

    return asyncio.run(send_asgi_request())


class TeacherAuthenticationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.original_teachers = auth.TEACHERS.copy()
        self.original_sessions = auth._active_sessions.copy()
        from src.app import activities

        self.activities = activities
        self.original_participants = {
            name: details["participants"].copy()
            for name, details in activities.items()
        }
        auth.TEACHERS.clear()
        auth.TEACHERS.update({"teacher": auth.hash_password("assigned-password")})
        auth._active_sessions.clear()
        self.addCleanup(self.restore_auth_state)

    def restore_auth_state(self) -> None:
        auth.TEACHERS.clear()
        auth.TEACHERS.update(self.original_teachers)
        auth._active_sessions.clear()
        auth._active_sessions.update(self.original_sessions)
        for name, participants in self.original_participants.items():
            self.activities[name]["participants"][:] = participants

    def login_as_teacher(self) -> tuple[str, bytes]:
        status, headers, body = send_request(
            "POST",
            "/auth/login",
            body=json.dumps(
                {"username": "teacher", "password": "assigned-password"}
            ).encode("utf-8"),
        )
        self.assertEqual(status, 200)
        cookie = SimpleCookie()
        cookie.load(headers["set-cookie"])
        return cookie[auth.SESSION_COOKIE_NAME].value, body

    def assert_no_auth_secrets(
        self,
        body: bytes,
        headers: dict[str, str] | None = None,
    ) -> None:
        response_content = body + " ".join((headers or {}).values()).encode("utf-8")
        self.assertNotIn(b"assigned-password", response_content)
        password_hash = auth.TEACHERS["teacher"]["password_hash"].encode("ascii")
        self.assertNotIn(password_hash, response_content)

    def test_activity_list_remains_public(self) -> None:
        status, _, body = send_request("GET", "/activities")

        self.assertEqual(status, 200)
        self.assertIn(b"Chess Club", body)

    def test_credentials_file_stores_private_salted_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "teacher_credentials.json"
            password_hash = auth.hash_password("assigned-password")
            auth.write_teacher_credentials({"teacher": password_hash}, path)

            stored_data = json.loads(path.read_text(encoding="utf-8"))
            self.assertNotIn("assigned-password", path.read_text(encoding="utf-8"))
            self.assertEqual(stored_data["teachers"]["teacher"], password_hash)
            self.assertEqual(auth.load_teacher_credentials(path), {"teacher": password_hash})
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_login_sets_secure_http_only_cookie_and_session(self) -> None:
        status, headers, body = send_request(
            "POST",
            "/auth/login",
            body=json.dumps(
                {"username": "teacher", "password": "assigned-password"}
            ).encode("utf-8"),
        )

        cookie = SimpleCookie()
        cookie.load(headers["set-cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["message"], "Logged in")
        self.assert_no_auth_secrets(body, headers)
        self.assertTrue(cookie[auth.SESSION_COOKIE_NAME]["httponly"])
        self.assertTrue(cookie[auth.SESSION_COOKIE_NAME]["secure"])
        self.assertEqual(cookie[auth.SESSION_COOKIE_NAME]["samesite"], "strict")
        session_status, _, session_body = send_request(
            "GET",
            "/auth/session",
            cookie=cookie[auth.SESSION_COOKIE_NAME].value,
        )
        self.assertEqual(session_status, 200)
        self.assertEqual(json.loads(session_body), {"authenticated": True, "configured": True})
        self.assert_no_auth_secrets(session_body)

    def test_invalid_credentials_and_anonymous_writes_are_rejected(self) -> None:
        status, headers, body = send_request(
            "POST",
            "/auth/login",
            body=json.dumps(
                {"username": "teacher", "password": "wrong-password"}
            ).encode("utf-8"),
        )
        self.assertEqual(status, 401)
        self.assertNotIn("set-cookie", headers)
        self.assertEqual(json.loads(body)["detail"], "Invalid username or password")
        self.assert_no_auth_secrets(body, headers)

        signup_status, _, _ = send_request(
            "POST",
            "/activities/Chess%20Club/signup?email=guest%40mergington.edu",
        )
        unregister_status, _, _ = send_request(
            "DELETE",
            "/activities/Chess%20Club/unregister?email=michael%40mergington.edu",
        )
        self.assertEqual(signup_status, 401)
        self.assertEqual(unregister_status, 401)

    def test_authenticated_teacher_can_signup_and_unregister(self) -> None:
        session_cookie, _ = self.login_as_teacher()
        signup_status, _, signup_body = send_request(
            "POST",
            "/activities/Chess%20Club/signup?email=teacher-test%40mergington.edu",
            cookie=session_cookie,
        )
        self.assertEqual(signup_status, 200)
        self.assertIn("teacher-test@mergington.edu", self.activities["Chess Club"]["participants"])
        self.assert_no_auth_secrets(signup_body)

        unregister_status, _, unregister_body = send_request(
            "DELETE",
            "/activities/Chess%20Club/unregister?email=teacher-test%40mergington.edu",
            cookie=session_cookie,
        )
        self.assertEqual(unregister_status, 200)
        self.assertNotIn("teacher-test@mergington.edu", self.activities["Chess Club"]["participants"])
        self.assertIn("Signed up", json.loads(signup_body)["message"])
        self.assertIn("Unregistered", json.loads(unregister_body)["message"])
        self.assert_no_auth_secrets(unregister_body)

    def test_logout_revokes_session(self) -> None:
        session_cookie, _ = self.login_as_teacher()
        status, headers, body = send_request(
            "POST",
            "/auth/logout",
            cookie=session_cookie,
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["message"], "Logged out")
        self.assertIn("max-age=0", headers["set-cookie"].lower())
        self.assert_no_auth_secrets(body, headers)

        session_status, _, session_body = send_request(
            "GET",
            "/auth/session",
            cookie=session_cookie,
        )
        signup_status, _, _ = send_request(
            "POST",
            "/activities/Chess%20Club/signup?email=after-logout%40mergington.edu",
            cookie=session_cookie,
        )
        self.assertEqual(json.loads(session_body)["authenticated"], False)
        self.assertEqual(session_status, 200)
        self.assertEqual(signup_status, 401)

    def test_api_responses_do_not_expose_password_or_hash(self) -> None:
        session_cookie, login_body = self.login_as_teacher()
        responses = [
            login_body,
            send_request("GET", "/activities")[2],
            send_request("GET", "/auth/session", cookie=session_cookie)[2],
            send_request(
                "POST",
                "/auth/login",
                body=json.dumps(
                    {"username": "teacher", "password": "wrong-password"}
                ).encode("utf-8"),
            )[2],
        ]
        for response_body in responses:
            self.assert_no_auth_secrets(response_body)


if __name__ == "__main__":
    unittest.main()
