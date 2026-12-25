import ast
import hmac
import json
import os
import pathlib
import unittest
from unittest.mock import Mock, patch

from flask import Flask, jsonify, request
from smart_core.private_reference import load_owner_reference

ROOT = pathlib.Path(__file__).resolve().parents[1]


class Response:
    def __init__(self, data, status=200):
        self.status_code = status
        self.data = data
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def iter_content(self, chunk_size=8192):
        yield json.dumps(self.data).encode("utf-8")


class TestPrivateReference(unittest.TestCase):
    def setUp(self):
        self.doc = {"schema": 1, "title": "Fixture title", "updated_at": "2026-12-25",
                    "source_note": "Synthetic fixture only",
                    "sections": [{"title": "Part", "items": ["Detail"]}]}

    def test_private_fixed_read(self):
        get = Mock(side_effect=[Response({"private": True, "has_pages": False}), Response(self.doc)])
        result = load_owner_reference("fixture-token", get)
        self.assertEqual(result["title"], "Fixture title")
        self.assertEqual(get.call_count, 2)
        self.assertTrue(all(not c.kwargs["allow_redirects"] for c in get.call_args_list))
        self.assertTrue(all(c.kwargs["headers"]["Authorization"] == "Bearer fixture-token" for c in get.call_args_list))
        self.assertTrue(get.call_args.args[0].endswith("/contents/architecture/OWNER_REFERENCE.json?ref=main"))
        self.assertNotIn("fixture-token", json.dumps(result))

    def test_public_or_pages_fail_closed(self):
        for meta in ({"private": False, "has_pages": False}, {"private": True, "has_pages": True}):
            get = Mock(return_value=Response(meta))
            with self.assertRaises(ValueError):
                load_owner_reference("fixture-token", get)
            self.assertEqual(get.call_count, 1)

    def test_missing_redirect_or_invalid(self):
        get = Mock()
        with self.assertRaises(ValueError):
            load_owner_reference("", get)
        get.assert_not_called()
        get = Mock(side_effect=[Response({"private": True, "has_pages": False}), Response({}, 302)])
        with self.assertRaises(ValueError):
            load_owner_reference("fixture-token", get)
        get = Mock(side_effect=[Response({"private": True, "has_pages": False}), Response({"schema": 1})])
        with self.assertRaises(ValueError):
            load_owner_reference("fixture-token", get)

    def test_entry_point_real_flask_denies_staff_and_public(self):
        source = ast.parse((ROOT / "bot.py").read_text(encoding="utf-8"))
        route = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == "admin_api_project_reference")
        app = Flask(__name__)
        env = {"app": app, "request": request, "jsonify": jsonify, "hmac": hmac, "os": os,
               "ADMIN_WEB_TOKEN": "owner-fixture", "ADMIN_ACCESS_PIN": "",
               "_is_admin_web_authorized": lambda required_roles: bool(request.headers.get("X-Admin-Key"))}
        exec(compile(ast.Module(body=[route], type_ignores=[]), "fixture", "exec"), env)
        with patch("smart_core.private_reference.load_owner_reference", return_value=self.doc) as mock, app.test_client() as c:
            path = "/admin/api/project-reference"
            for headers in ({}, {"X-Admin-Key": "staff-even-super-admin"}):
                response = c.get(path, headers=headers)
                self.assertEqual(response.status_code, 403)
                self.assertIn("no-store", response.headers["Cache-Control"])
                self.assertNotIn("Fixture title", response.get_data(as_text=True))
            mock.assert_not_called()
            response = c.get(path, headers={"X-Admin-Key": "owner-fixture"})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["reference"]["title"], "Fixture title")
            self.assertIn("no-store", response.headers["Cache-Control"])
            self.assertEqual(c.post(path, headers={"X-Admin-Key": "owner-fixture"}).status_code, 405)
            mock.side_effect = ValueError("private credential or reference detail")
            response = c.get(path, headers={"X-Admin-Key": "owner-fixture"})
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private credential", response.get_data(as_text=True))

    def test_static_shell_does_not_embed_document(self):
        html = (ROOT / "docs/admin.html").read_text(encoding="utf-8")
        self.assertIn("api('/admin/api/project-reference')", html)
        self.assertIn("node.textContent = String(text || '')", html)
        self.assertIn("clearPrivateProjectReference();", html)
        self.assertNotIn("OWNER_REFERENCE.json", html)
        self.assertNotIn("PRIVATE_DATA_PAT", html[html.index("let _privateProjectReferenceEpoch"):html.index("function lockAdminDashboard")])
        self.assertNotIn("Fixture title", html)


if __name__ == "__main__":
    unittest.main()
