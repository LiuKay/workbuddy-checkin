#!/usr/bin/env python3
"""使用 Python 标准库完成一次 WorkBuddy/CodeBuddy CN 签到。

凭据读取顺序：
1. --token 命令行参数（临时用，注意命令行历史可能留存）
2. WORKBUDDY_ACCESS_TOKEN / CODEBUDDY_ACCESS_TOKEN 环境变量（推荐）
3. WorkBuddy 登录文件中的明文 accessToken（老版本客户端）

新版客户端把 accessToken 加密存放在受保护的信封中，脚本无法解密；遇到该
情况会给出明确提示，请改用上面两种方式显式提供 token。
"""

import argparse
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

TOKEN_ENV_VARS = ("WORKBUDDY_ACCESS_TOKEN", "CODEBUDDY_ACCESS_TOKEN")
UID_ENV_VARS = ("WORKBUDDY_UID", "CODEBUDDY_UID")
ENTERPRISE_ENV_VARS = ("WORKBUDDY_ENTERPRISE_ID", "CODEBUDDY_ENTERPRISE_ID")
DOMAIN_ENV_VARS = ("WORKBUDDY_DOMAIN", "CODEBUDDY_DOMAIN")
ENCRYPTED_TOKEN_MESSAGE = (
    "登录文件中的 access token 已被新版 WorkBuddy 加密，脚本无法解密。"
    "请设置环境变量 WORKBUDDY_ACCESS_TOKEN 后重试，或改用客户端自带签到入口。"
)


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


def env_value(env, names):
    for name in names:
        value = env.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def split_token(raw):
    """兼容老登录文件里 "uid+token" 的写法。"""
    raw = raw.strip()
    if "+" in raw:
        token_uid, token = (part.strip() for part in raw.split("+", 1))
    else:
        token_uid, token = "", raw
    return token_uid, token


def credentials_from_token(raw_token, env):
    token_uid, token = split_token(raw_token)
    if not token:
        raise ValueError("提供的 access token 为空")
    return {
        "token": token,
        "uid": env_value(env, UID_ENV_VARS) or token_uid,
        "enterprise_id": env_value(env, ENTERPRISE_ENV_VARS),
        "domain": env_value(env, DOMAIN_ENV_VARS),
    }


def load_credentials(env=os.environ, home=None, platform=sys.platform, token=None):
    # 显式提供的 token 完全绕开登录文件：即使文件已加密、被标记退出登录也能用。
    explicit_token = token if token is not None else env_value(env, TOKEN_ENV_VARS)
    if explicit_token:
        return credentials_from_token(explicit_token, env)

    path = default_auth_file(env, home, platform)
    if Path(f"{path}.logged-out").exists():
        raise ValueError("WorkBuddy 已退出登录，请先在客户端登录")
    data = read_login_file(path)
    if not data:
        raise ValueError(f"未找到 WorkBuddy 登录文件：{path}")
    auth = data.get("auth") if isinstance(data.get("auth"), dict) else {}
    file_token = auth.get("accessToken") or auth.get("access_token") or ""

    if isinstance(file_token, dict):
        if "$wbEncrypted" in file_token or "envelope" in file_token:
            raise ValueError(ENCRYPTED_TOKEN_MESSAGE)
        raise ValueError("WorkBuddy 登录文件中的 accessToken 格式无法识别")

    file_token = file_token.strip() if isinstance(file_token, str) else ""
    token_uid, file_token = split_token(file_token)
    if not file_token:
        raise ValueError("WorkBuddy 登录文件缺少 access token")

    account = data.get("account") if isinstance(data.get("account"), dict) else {}
    return {
        "token": file_token,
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
        body = None
        try:
            body = json.loads(error.read().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass
        message = body.get("message") if isinstance(body, dict) else None
        if not message and isinstance(body, dict):
            message = body.get("error_description") or body.get("error")
            data = body.get("data")
            if not message and isinstance(data, dict):
                message = data.get("msg")
        if not message and error.code in (401, 403):
            message = "access token 无效或已过期，请检查 WORKBUDDY_ACCESS_TOKEN 或客户端登录态"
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

    def make_home(tmp, token_json):
        home = Path(tmp)
        path = default_auth_file({}, home, "linux")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(token_json, encoding="utf-8")
        return home

    # 1. 老客户端明文 token 仍然可用
    with tempfile.TemporaryDirectory() as tmp:
        home = make_home(tmp, '{"auth":{"accessToken":"uid+file-token","domain":"cn"},"account":{"uid":"file-uid"}}')
        credentials = load_credentials({}, home, "linux")
        headers = build_headers(credentials)
        assert headers["Authorization"] == "Bearer file-token"
        assert headers["X-User-Id"] == "file-uid"
        assert headers["X-Domain"] == "cn"

    # 2. 新版加密 token 给出可操作提示
    encrypted = '{"auth":{"accessToken":{"$wbEncrypted":1,"envelope":"xxxx"}},"account":{"uid":"u"}}'
    with tempfile.TemporaryDirectory() as tmp:
        home = make_home(tmp, encrypted)
        try:
            load_credentials({}, home, "linux")
        except ValueError as error:
            assert "加密" in str(error) and "WORKBUDDY_ACCESS_TOKEN" in str(error)
        else:
            raise AssertionError("加密 token 应报错")

    # 3. 环境变量 token 覆盖加密文件，且忽略 .logged-out 标记
    with tempfile.TemporaryDirectory() as tmp:
        home = make_home(tmp, encrypted)
        Path(f"{default_auth_file({}, home, 'linux')}.logged-out").write_text("", encoding="utf-8")
        credentials = load_credentials(
            {"WORKBUDDY_ACCESS_TOKEN": "env-uid+env-token", "WORKBUDDY_UID": "env-uid"},
            home,
            "linux",
        )
        assert credentials["token"] == "env-token"
        assert credentials["uid"] == "env-uid"

    # 4. --token 参数优先于环境变量
    credentials = load_credentials(
        {"WORKBUDDY_ACCESS_TOKEN": "env-token"}, token="arg-uid+arg-token"
    )
    assert credentials["token"] == "arg-token" and credentials["uid"] == "arg-uid"

    assert default_auth_file({}, "/home/me", "linux") == Path(
        "/home/me/.local/share/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info"
    )
    assert default_auth_file(
        {"LOCALAPPDATA": "C:/Users/me/AppData/Local"}, "C:/Users/me", "win32"
    ) == Path("C:/Users/me/AppData/Local/CodeBuddyExtension/Data/Public/auth/workbuddy-desktop.info")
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="使用当前 WorkBuddy/CodeBuddy CN 账号签到")
    parser.add_argument("--self-test", action="store_true", help="运行本地自检")
    parser.add_argument(
        "--token",
        metavar="TOKEN",
        help="显式指定 access token；命令行历史可能留存，优先使用环境变量 WORKBUDDY_ACCESS_TOKEN",
    )
    args = parser.parse_args(argv)

    if args.self_test:
        self_test()
        return

    try:
        headers = build_headers(load_credentials(token=args.token))
        status = get_checkin_status(headers)
        result = already_checked_result(status) if status else None
        if result is None:
            result = parse_response(request_json(URL, headers))
    except (URLError, TimeoutError, ValueError) as error:
        raise SystemExit(f"签到失败：{error}") from error

    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
