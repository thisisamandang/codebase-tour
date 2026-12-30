"""End-to-end tests: a real server on an ephemeral port, spoken to over real HTTP."""
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from server.app import create_server
from server.db import Database


class HttpRoundTripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        db = Database(str(Path(cls._tmp.name) / "http.db"))
        cls.server = create_server("127.0.0.1", 0, db)  # port 0: the OS picks a free port
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)
        cls._tmp.cleanup()

    def call(self, method, path, body=None, cookie=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        payload = raw
        if body is not None:
            payload = json.dumps(body)
            headers["Content-Type"] = "application/json"
        if cookie:
            headers["Cookie"] = cookie
        try:
            conn.request(method, path, body=payload, headers=headers)
            response = conn.getresponse()
            data = response.read()
            return response.status, dict(response.getheaders()), data
        finally:
            conn.close()

    def call_json(self, *args, **kwargs):
        status, headers, data = self.call(*args, **kwargs)
        return status, headers, json.loads(data)

    def test_create_vote_and_repeat_vote(self):
        status, _, created = self.call_json(
            "POST", "/api/polls", {"question": "Pick one", "options": ["Red", "Blue"]}
        )
        self.assertEqual(status, 201)
        poll = created["poll"]
        blue = poll["options"][1]["id"]

        votes_path = "/api/polls/%d/votes" % poll["id"]
        status, headers, voted = self.call_json("POST", votes_path, {"option_id": blue})
        self.assertEqual(status, 201)
        self.assertEqual(voted["poll"]["options"][1]["votes"], 1)
        cookie = headers["Set-Cookie"].split(";")[0]  # "voter=<id>"

        status, _, error = self.call_json("POST", votes_path, {"option_id": blue}, cookie=cookie)
        self.assertEqual(status, 409)
        self.assertIn("already voted", error["error"])

        status, _, fetched = self.call_json("GET", "/api/polls/%d" % poll["id"])
        self.assertEqual(status, 200)
        self.assertEqual(fetched["poll"]["total_votes"], 1)

        status, _, listing = self.call_json("GET", "/api/polls")
        self.assertIn(poll["id"], [p["id"] for p in listing["polls"]])

    def test_invalid_json_and_unknown_routes(self):
        status, _, error = self.call_json("POST", "/api/polls", raw="{not json")
        self.assertEqual(status, 400)
        self.assertIn("JSON", error["error"])
        self.assertEqual(self.call("GET", "/api/missing")[0], 404)
        self.assertEqual(self.call("DELETE", "/api/polls")[0], 405)

    def test_huge_poll_ids_are_404_not_500(self):
        for path in ("/api/polls/" + "9" * 20, "/api/polls/" + "9" * 18):
            with self.subTest(path=path):
                self.assertEqual(self.call("GET", path)[0], 404)
        votes = "/api/polls/%s/votes" % ("9" * 20)
        self.assertEqual(self.call("POST", votes, {"option_id": 1})[0], 404)

    def test_other_methods_get_json_405_with_allow_header(self):
        status, headers, error = self.call_json("OPTIONS", "/api/polls")
        self.assertEqual(status, 405)
        self.assertEqual(headers["Allow"], "GET, POST")
        self.assertIn("not allowed", error["error"])

        status, headers, data = self.call("HEAD", "/api/polls")
        self.assertEqual((status, headers["Allow"], data), (405, "GET, POST", b""))

        status, headers, _ = self.call("POST", "/styles.css", {"x": 1})
        self.assertEqual((status, headers["Allow"]), (405, "GET"))
        status, headers, _ = self.call("HEAD", "/")
        self.assertEqual((status, headers["Allow"]), (405, "GET"))

    def test_serves_frontend_files_with_content_types(self):
        status, headers, data = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/html"))
        self.assertIn(b"Pollbox", data)

        status, headers, _ = self.call("GET", "/js/main.js")
        self.assertEqual(status, 200)
        self.assertTrue(headers["Content-Type"].startswith("text/javascript"))
        self.assertEqual(self.call("GET", "/styles.css")[0], 200)

    def test_static_server_does_not_escape_web_root(self):
        for path in ("/../server/db.py", "/%2e%2e/server/db.py", "/js/../../pyproject.toml"):
            with self.subTest(path=path):
                self.assertEqual(self.call("GET", path)[0], 404)
        self.assertEqual(self.call("GET", "/js")[0], 404)  # directories are not listed


if __name__ == "__main__":
    unittest.main()
