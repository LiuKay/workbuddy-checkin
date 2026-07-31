#!/usr/bin/env python3
"""使用 Python 标准库完成一次 WorkBuddy/CodeBuddy CN 签到。"""

import json
import os
import stat
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE_URL = "https://www.codebuddy.cn"
URL = f"{BASE_URL}/v2/billing/meter/daily-checkin"
STATUS_PATHS = ("/v2/billing/meter/checkin-activity-status", "/v2/billing/meter/checkin-status")


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def default_auth_file(env=os.environ, home=None, platform=sys.platform):
    home = Path.home() if home is None else Path(home)
    if platform == "darwin":
        base = home / "Library/Application Support"
    elif platform == "win32":
        base = Path(env.get("LOCALAPPDATA") or home / "AppData/Local")
    else:
        base = Path(env.get("XDG_DATA_HOME") or home / ".local/share")
    return base / "CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info"


def read_login_file(path):
    if path.is_symlink():
        raise ValueError("WorkBuddy 登录文件不能是符号链接")
    try:
        info = path.stat()
    except FileNotFoundError:
        return {}
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("WorkBuddy 登录路径不是普通文件")
    if hasattr(os, "getuid") and info.st_uid != os.getuid():
        raise ValueError("WorkBuddy 登录文件属于其他用户")
    if os.name != "nt" and info.st_mode & 0o022:
        raise ValueError("WorkBuddy 登录文件可被其他用户写入")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError("WorkBuddy 登录文件不是有效的 JSON") from error
    if not isinstance(data, dict) or not isinstance(data.get("auth"), dict):
        raise ValueError("WorkBuddy 登录文件缺少 auth 字段")
    return data


def load_credentials(env=os.environ, home=None, platform=sys.platform):
    path = default_auth_file(env, home, platform)
    if Path(f"{path}.logged-out").exists():
        raise ValueError("WorkBuddy 已退出登录，请先在客户端登录")
    data = read_login_file(path)
    if not data:
        raise ValueError(f"未找到 WorkBuddy 登录文件：{path}")
    auth = data.get("auth") if isinstance(data.get("auth"), dict) else {}
    file_token = auth.get("accessToken") or auth.get("access_token") or ""
    token = file_token.strip() if isinstance(file_token, str) else ""

    if "+" in token:
        token_uid, token = (part.strip() for part in token.split("+", 1))
    else:
        token_uid = ""
    if not token:
        raise ValueError("WorkBuddy 登录文件缺少 access token")

    account = data.get("account") if isinstance(data.get("account"), dict) else {}
    return {
        "token": token,
        "uid": str(account.get("uid") or account.get("id") or token_uid).strip(),
        "enterprise_id": str(
            account.get("enterpriseId") or account.get("enterprise_id") or ""
        ).strip(),
        "domain": str(auth.get("domain") or data.get("domain") or "").strip(),
    }


def build_headers(credentials):
    token = credentials["token"]

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    optional = {
        "uid": ("X-User-Id",),
        "enterprise_id": ("X-Enterprise-Id", "X-Tenant-Id"),
        "domain": ("X-Domain",),
    }
    for field, names in optional.items():
        value = credentials[field]
        for name in names:
            if value:
                headers[name] = value
    return headers


def request_json(url, headers):
    request = Request(url, data=b"{}", headers=headers, method="POST")
    try:
        with build_opener(NoRedirects).open(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
    except HTTPError as error:
        try:
            body = json.loads(error.read().decode("utf-8"))
            message = body.get("message") if isinstance(body, dict) else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            message = None
        raise ValueError(f"HTTP {error.code}：{message or error.reason}") from error
    try:
        body = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError("WorkBuddy 返回了无效 JSON") from error
    if not isinstance(body, dict):
        raise ValueError("WorkBuddy 返回了无效 JSON")
    return body


def checked_state(data):
    if "today_checked_in" in data:
        value = data["today_checked_in"]
    elif "todayCheckedIn" in data:
        value = data["todayCheckedIn"]
    else:
        return None
    if value is True or value == 1 or (
        isinstance(value, str) and value.strip().lower() in {"true", "1"}
    ):
        return True
    if value is False or value == 0 or (
        isinstance(value, str) and value.strip().lower() in {"false", "0"}
    ):
        return False
    return None


def already_checked_result(data):
    if checked_state(data) is not True:
        return None
    return {
        "status": "already_checked",
        "success": True,
        "message": "今天已经签到过了",
        "credit": data.get("today_credit", data.get("todayCredit", data.get("daily_credit", data.get("dailyCredit")))),
        "streak_days": data.get("streak_days", data.get("streakDays")),
        "reward": None,
    }


def get_checkin_status(headers):
    for path in STATUS_PATHS:
        try:
            body = request_json(f"{BASE_URL}{path}", headers)
            data = body.get("data")
            if body.get("code") == 0 and isinstance(data, dict) and checked_state(data) is not None:
                return data
        except (URLError, TimeoutError, ValueError):
            continue
    return None


def parse_response(body):

    if body.get("code") != 0:
        raise ValueError(body.get("message") or body.get("msg") or "签到失败")
    data = body.get("data")
    if not isinstance(data, dict):
        raise ValueError("WorkBuddy 响应缺少 data 字段")
    return {
        "success": data.get("success", True),
        "message": data.get("message") or body.get("message") or "签到成功",
        "credit": data.get("credit", data.get("today_credit")),
        "streak_days": data.get("streak_days"),
        "reward": data.get("reward"),
    }


def self_test():
    import tempfile

    with tempfile.TemporaryDirectory() as home:
        path = default_auth_file({}, home, "linux")
        path.parent.mkdir(parents=True)
        path.write_text(
            '{"auth":{"accessToken":"uid+file-token","domain":"cn"},"account":{"uid":"file-uid"}}',
            encoding="utf-8",
        )
        credentials = load_credentials({}, home, "linux")
        headers = build_headers(credentials)
        assert headers["Authorization"] == "Bearer file-token"
        assert headers["X-User-Id"] == "file-uid"
        assert headers["X-Domain"] == "cn"
    assert str(default_auth_file({}, "/home/me", "linux")) == "/home/me/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info"
    assert str(default_auth_file({"LOCALAPPDATA": "C:/Users/me/AppData/Local"}, "C:/Users/me", "win32")) == "C:/Users/me/AppData/Local/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info"
    assert NoRedirects().redirect_request(None, None, 302, "", {}, "https://example.com") is None
    already = already_checked_result({"todayCheckedIn": True, "todayCredit": 5})
    assert already and already["status"] == "already_checked" and already["credit"] == 5
    original_request_json = globals()["request_json"]
    calls = []
    try:
        def fake_request_json(url, _headers):
            calls.append(url)
            if url.endswith("checkin-activity-status"):
                return {"code": 0, "data": {}}
            return {"code": 0, "data": {"today_checked_in": True}}

        globals()["request_json"] = fake_request_json
        assert get_checkin_status({})["today_checked_in"] is True
        assert len(calls) == 2
    finally:
        globals()["request_json"] = original_request_json
    result = parse_response({"code": 0, "data": {"credit": 10, "streak_days": 2}})
    assert result["success"] and result["credit"] == 10 and result["streak_days"] == 2
    print("自检通过")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    if sys.argv[1:]:
        raise SystemExit("用法：checkin.py [--self-test]")

    try:
        headers = build_headers(load_credentials())
        status = get_checkin_status(headers)
        result = already_checked_result(status) if status else None
        if result is None:
            result = parse_response(request_json(URL, headers))
    except (URLError, TimeoutError, ValueError) as error:
        raise SystemExit(f"签到失败：{error}")

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
