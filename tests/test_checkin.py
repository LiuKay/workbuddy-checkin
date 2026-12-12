#!/usr/bin/env python3
"""checkin.py 回归测试：不连网络、不需要真实账号。"""

import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "checkin.py"
_spec = importlib.util.spec_from_file_location("checkin", SCRIPT)
checkin = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checkin)

PLAIN_LOGIN = json.dumps(
    {
        "auth": {"accessToken": "uid-from-file+file-token", "domain": "cn"},
        "account": {"uid": "file-uid"},
    }
)
ENCRYPTED_LOGIN = json.dumps(
    {
        "auth": {
            "accessToken": {"$wbEncrypted": 1, "envelope": "base64-ciphertext"},
            "domain": "cn",
        },
        "account": {"uid": "file-uid"},
    }
)


class CredentialTests(unittest.TestCase):
    def make_login(self, tmp, content):
        home = Path(tmp)
        path = checkin.default_auth_file({}, home, "linux")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return home, path

    def test_plaintext_login_file_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, _ = self.make_login(tmp, PLAIN_LOGIN)
            creds = checkin.load_credentials({}, home, "linux")
            self.assertEqual(creds["token"], "file-token")
            self.assertEqual(creds["uid"], "file-uid")
            headers = checkin.build_headers(creds)
            self.assertEqual(headers["Authorization"], "Bearer file-token")
            self.assertEqual(headers["X-Domain"], "cn")

    def test_encrypted_login_file_has_actionable_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, _ = self.make_login(tmp, ENCRYPTED_LOGIN)
            with self.assertRaises(ValueError) as caught:
                checkin.load_credentials({}, home, "linux")
            message = str(caught.exception)
            self.assertIn("加密", message)
            self.assertIn("WORKBUDDY_ACCESS_TOKEN", message)

    def test_env_token_overrides_encrypted_login_and_logged_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, path = self.make_login(tmp, ENCRYPTED_LOGIN)
            Path(f"{path}.logged-out").write_text("", encoding="utf-8")
            env = {
                "WORKBUDDY_ACCESS_TOKEN": "env-uid+env-token",
                "WORKBUDDY_UID": "override-uid",
                "WORKBUDDY_ENTERPRISE_ID": "ent-1",
                "WORKBUDDY_DOMAIN": "cn",
            }
            creds = checkin.load_credentials(env, home, "linux")
            self.assertEqual(creds["token"], "env-token")
            self.assertEqual(creds["uid"], "override-uid")
            self.assertEqual(creds["enterprise_id"], "ent-1")
            headers = checkin.build_headers(creds)
            self.assertEqual(headers["Authorization"], "Bearer env-token")
            self.assertEqual(headers["X-Enterprise-Id"], "ent-1")

    def test_cli_token_has_highest_priority(self):
        env = {"WORKBUDDY_ACCESS_TOKEN": "env-token"}
        creds = checkin.load_credentials(env, token="arg-uid+arg-token")
        self.assertEqual(creds["token"], "arg-token")
        self.assertEqual(creds["uid"], "arg-uid")

    def test_empty_explicit_token_is_rejected(self):
        with self.assertRaises(ValueError):
            checkin.load_credentials({}, token="   ")


class MainTests(unittest.TestCase):
    def test_main_signs_in_with_env_token(self):
        seen = []

        def fake_request_json(url, headers):
            seen.append((url, dict(headers)))
            if url.endswith("checkin-activity-status"):
                return {"code": 0, "data": {}}
            return {"code": 0, "data": {"credit": 5, "streak_days": 3}}

        env = {"WORKBUDDY_ACCESS_TOKEN": "env-uid+env-token"}
        output = io.StringIO()
        with patch.dict(os.environ, env, clear=False), patch.object(
            checkin, "request_json", fake_request_json
        ), patch.object(sys, "argv", ["checkin.py"]), redirect_stdout(output):
            checkin.main()

        result = json.loads(output.getvalue())
        self.assertTrue(result["success"])
        self.assertEqual(result["credit"], 5)
        self.assertEqual(seen[-1][0], checkin.URL)
        self.assertEqual(seen[-1][1]["Authorization"], "Bearer env-token")

    def test_main_reports_encrypted_login_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, path = self.make_login_for_main(tmp)
            env = {"WORKBUDDY_ACCESS_TOKEN": "", "CODEBUDDY_ACCESS_TOKEN": ""}
            with patch.dict(os.environ, env, clear=False), patch.object(
                checkin, "default_auth_file", return_value=path
            ), patch.object(sys, "argv", ["checkin.py"]):
                with self.assertRaises(SystemExit) as caught:
                    checkin.main()
            message = str(caught.exception)
            self.assertIn("加密", message)
            self.assertIn("WORKBUDDY_ACCESS_TOKEN", message)

    def test_401_has_actionable_message(self):
        class UnauthorizedOpener:
            def open(self, _request, timeout=None):
                raise HTTPError(
                    checkin.URL,
                    401,
                    "Authorization Required",
                    {},
                    io.BytesIO(b"<html>401 Authorization Required</html>"),
                )

        with patch.object(checkin, "build_opener", return_value=UnauthorizedOpener()):
            with self.assertRaises(ValueError) as caught:
                checkin.request_json(checkin.URL, {})
        message = str(caught.exception)
        self.assertIn("401", message)
        self.assertIn("WORKBUDDY_ACCESS_TOKEN", message)

    def make_login_for_main(self, tmp):
        home = Path(tmp)
        path = checkin.default_auth_file({}, home, "linux")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(ENCRYPTED_LOGIN, encoding="utf-8")
        return home, path

    def test_already_checked_short_circuits_checkin_call(self):
        seen = []

        def fake_request_json(url, _headers):
            seen.append(url)
            return {"code": 0, "data": {"today_checked_in": True, "today_credit": 5}}

        with patch.dict(
            os.environ, {"WORKBUDDY_ACCESS_TOKEN": "env-token"}, clear=False
        ), patch.object(checkin, "request_json", fake_request_json), patch.object(
            sys, "argv", ["checkin.py"]
        ), redirect_stdout(io.StringIO()) as output:
            checkin.main()

        result = json.loads(output.getvalue())
        self.assertEqual(result["status"], "already_checked")
        self.assertNotIn(checkin.URL, seen)


if __name__ == "__main__":
    unittest.main(verbosity=2)
