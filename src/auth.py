import hashlib
import hmac
import json
import os
import secrets
import stat
import time
from pathlib import Path

from fastapi import Request

PASSWORD_HASH_ITERATIONS = 600_000
PASSWORD_SALT_BYTES = 16
SESSION_COOKIE_NAME = "teacher_session"
SESSION_DURATION_SECONDS = 8 * 60 * 60
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() not in {
    "0",
    "false",
    "no",
}

_DEFAULT_CREDENTIALS_PATH = Path(__file__).parent.parent / "teacher_credentials.json"
_active_sessions: dict[str, tuple[str, float]] = {}


def get_credentials_path() -> Path:
    configured_path = os.getenv("TEACHER_CREDENTIALS_FILE")
    if configured_path is None:
        return _DEFAULT_CREDENTIALS_PATH

    path = Path(configured_path)
    if path.is_absolute():
        return path
    return Path(__file__).parent.parent / path


def hash_password(password: str) -> dict[str, str]:
    salt = secrets.token_bytes(PASSWORD_SALT_BYTES)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_HASH_ITERATIONS,
    )
    return {"salt": salt.hex(), "password_hash": password_hash.hex()}


def load_teacher_credentials(path: Path | None = None) -> dict[str, dict[str, str]]:
    credentials_path = path or get_credentials_path()
    if credentials_path.is_symlink():
        raise RuntimeError("Teacher credentials file must not be a symbolic link")
    if not credentials_path.exists():
        return {}

    try:
        file_mode = stat.S_IMODE(credentials_path.stat().st_mode)
        if os.name == "posix" and file_mode & 0o077:
            raise RuntimeError(
                "Teacher credentials file permissions must be restricted to its owner"
            )
        data = json.loads(credentials_path.read_text(encoding="utf-8"))
    except OSError as error:
        raise RuntimeError("Unable to read teacher credentials file") from error
    except json.JSONDecodeError as error:
        raise RuntimeError("Teacher credentials file is not valid JSON") from error

    if not isinstance(data, dict) or data.get("version") != 1:
        raise RuntimeError("Teacher credentials file has an unsupported format")
    teachers = data.get("teachers")
    if not isinstance(teachers, dict):
        raise RuntimeError("Teacher credentials file must contain a teachers object")

    validated: dict[str, dict[str, str]] = {}
    for username, record in teachers.items():
        if not isinstance(username, str) or not username or not isinstance(record, dict):
            raise RuntimeError("Teacher credentials file contains an invalid entry")
        salt = record.get("salt")
        password_hash = record.get("password_hash")
        if not isinstance(salt, str) or not isinstance(password_hash, str):
            raise RuntimeError("Teacher credentials file contains an invalid entry")
        try:
            salt_bytes = bytes.fromhex(salt)
            hash_bytes = bytes.fromhex(password_hash)
        except ValueError as error:
            raise RuntimeError("Teacher credentials file contains an invalid hash") from error
        if len(salt_bytes) != PASSWORD_SALT_BYTES or len(hash_bytes) != 32:
            raise RuntimeError("Teacher credentials file contains an invalid hash")
        validated[username] = {"salt": salt, "password_hash": password_hash}

    return validated


def write_teacher_credentials(
    teachers: dict[str, dict[str, str]],
    path: Path | None = None,
) -> None:
    credentials_path = path or get_credentials_path()
    if credentials_path.is_symlink():
        raise RuntimeError("Teacher credentials file must not be a symbolic link")

    data = {"version": 1, "teachers": teachers}
    credentials_path.parent.mkdir(parents=True, exist_ok=True)
    credentials_path.write_text(
        json.dumps(data, indent=2) + "\n",
        encoding="utf-8",
    )
    if os.name == "posix":
        credentials_path.chmod(0o600)


TEACHERS = load_teacher_credentials()


def verify_teacher_password(username: str, password: str) -> bool:
    record = TEACHERS.get(username)
    salt = bytes.fromhex(record["salt"]) if record else bytes(PASSWORD_SALT_BYTES)
    expected_hash = bytes.fromhex(record["password_hash"]) if record else bytes(32)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_HASH_ITERATIONS,
    )
    return record is not None and hmac.compare_digest(password_hash, expected_hash)


def create_teacher_session(username: str) -> str:
    now = time.time()
    for session_id, (_, expires_at) in list(_active_sessions.items()):
        if expires_at <= now:
            del _active_sessions[session_id]

    session_token = secrets.token_urlsafe(32)
    session_id = hashlib.sha256(session_token.encode("ascii")).hexdigest()
    _active_sessions[session_id] = (
        username,
        now + SESSION_DURATION_SECONDS,
    )
    return session_token


def get_teacher_from_session(request: Request) -> str | None:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if session_token is None:
        return None

    session_id = hashlib.sha256(session_token.encode("utf-8")).hexdigest()
    session = _active_sessions.get(session_id)
    if session is None:
        return None

    username, expires_at = session
    if expires_at <= time.time() or username not in TEACHERS:
        del _active_sessions[session_id]
        return None
    return username


def revoke_teacher_session(request: Request) -> None:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if session_token is None:
        return
    session_id = hashlib.sha256(session_token.encode("utf-8")).hexdigest()
    _active_sessions.pop(session_id, None)
