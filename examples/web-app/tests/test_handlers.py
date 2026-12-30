import tempfile
import unittest
from pathlib import Path

from server import handlers, routes
from server.db import Database
from server.errors import ApiError
from server.http_types import Request

VOTER = "a" * 32


class HandlerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Database(str(Path(tmp.name) / "test.db"))
        self.db.init_schema()

    def new_poll(self, question="Best season?", options=("Summer", "Winter")):
        body = {"question": question, "options": list(options)}
        response = handlers.create_poll(Request("POST", body=body), self.db)
        return response.body["poll"]

    def vote(self, poll, option_index, cookies=None):
        request = Request(
            "POST",
            params={"poll_id": str(poll["id"])},
            cookies=cookies or {},
            body={"option_id": poll["options"][option_index]["id"]},
        )
        return handlers.cast_vote(request, self.db)

    def test_create_poll_returns_201_with_location(self):
        response = handlers.create_poll(
            Request("POST", body={"question": "  Cats?  ", "options": [" Yes ", "No"]}),
            self.db,
        )
        self.assertEqual(response.status, 201)
        poll = response.body["poll"]
        self.assertEqual(poll["question"], "Cats?")
        self.assertEqual([o["label"] for o in poll["options"]], ["Yes", "No"])
        self.assertEqual(response.headers["Location"], "/api/polls/%d" % poll["id"])

    def test_create_poll_validation(self):
        bad_bodies = [
            None,
            [],
            {"options": ["a", "b"]},
            {"question": "  ", "options": ["a", "b"]},
            {"question": "Q?", "options": ["only one"]},
            {"question": "Q?", "options": ["a", "  "]},
            {"question": "Q?", "options": ["a", "A"]},
            {"question": "Q?", "options": ["a", 2]},
            {"question": "Q?", "options": ["o%d" % i for i in range(11)]},
            {"question": "x" * 201, "options": ["a", "b"]},
        ]
        for body in bad_bodies:
            with self.subTest(body=body):
                with self.assertRaises(ApiError) as caught:
                    handlers.create_poll(Request("POST", body=body), self.db)
                self.assertEqual(caught.exception.status, 400)

    def test_list_and_get(self):
        poll = self.new_poll()
        listed = handlers.list_polls(Request("GET"), self.db).body["polls"]
        self.assertEqual([p["id"] for p in listed], [poll["id"]])
        fetched = handlers.get_poll(
            Request("GET", params={"poll_id": str(poll["id"])}), self.db
        )
        self.assertEqual(fetched.body["poll"]["question"], "Best season?")

    def test_get_missing_poll_is_404(self):
        with self.assertRaises(ApiError) as caught:
            handlers.get_poll(Request("GET", params={"poll_id": "42"}), self.db)
        self.assertEqual(caught.exception.status, 404)

    def test_first_vote_issues_voter_cookie_and_returns_totals(self):
        poll = self.new_poll()
        response = self.vote(poll, 1)
        self.assertEqual(response.status, 201)
        self.assertIn("voter=", response.headers["Set-Cookie"])
        self.assertIn("HttpOnly", response.headers["Set-Cookie"])
        self.assertEqual([o["votes"] for o in response.body["poll"]["options"]], [0, 1])
        self.assertEqual(response.body["poll"]["total_votes"], 1)

    def test_known_voter_cookie_is_not_reissued(self):
        poll = self.new_poll()
        response = self.vote(poll, 0, cookies={"voter": VOTER})
        self.assertNotIn("Set-Cookie", response.headers)

    def test_repeat_vote_from_same_voter_is_409_and_not_counted(self):
        poll = self.new_poll()
        self.vote(poll, 0, cookies={"voter": VOTER})
        with self.assertRaises(ApiError) as caught:
            self.vote(poll, 1, cookies={"voter": VOTER})
        self.assertEqual(caught.exception.status, 409)
        total = self.db.get_poll(poll["id"]).total_votes
        self.assertEqual(total, 1)

    def test_different_voters_can_both_vote(self):
        poll = self.new_poll()
        self.vote(poll, 0, cookies={"voter": VOTER})
        response = self.vote(poll, 0, cookies={"voter": "b" * 32})
        self.assertEqual(response.body["poll"]["options"][0]["votes"], 2)

    def test_malformed_voter_cookie_is_replaced(self):
        poll = self.new_poll()
        response = self.vote(poll, 0, cookies={"voter": "not-a-real-id"})
        self.assertIn("Set-Cookie", response.headers)

    def test_option_from_another_poll_is_rejected(self):
        first, second = self.new_poll("One?"), self.new_poll("Two?")
        request = Request(
            "POST", params={"poll_id": str(first["id"])},
            body={"option_id": second["options"][0]["id"]},
        )
        with self.assertRaises(ApiError) as caught:
            handlers.cast_vote(request, self.db)
        self.assertEqual(caught.exception.status, 400)
        self.assertEqual(self.db.get_poll(second["id"]).total_votes, 0)

    def test_vote_on_missing_poll_is_404(self):
        request = Request("POST", params={"poll_id": "77"}, body={"option_id": 1})
        with self.assertRaises(ApiError) as caught:
            handlers.cast_vote(request, self.db)
        self.assertEqual(caught.exception.status, 404)

    def test_vote_body_must_have_integer_option_id(self):
        poll = self.new_poll()
        for body in (None, {}, {"option_id": "1"}, {"option_id": True}, {"option_id": 1.5}):
            with self.subTest(body=body):
                request = Request("POST", params={"poll_id": str(poll["id"])}, body=body)
                with self.assertRaises(ApiError) as caught:
                    handlers.cast_vote(request, self.db)
                self.assertEqual(caught.exception.status, 400)


class RouteTests(unittest.TestCase):
    def test_resolves_handler_and_params(self):
        handler, params = routes.resolve("POST", "/api/polls/12/votes")
        self.assertIs(handler, handlers.cast_vote)
        self.assertEqual(params, {"poll_id": "12"})

    def test_collection_routes(self):
        self.assertIs(routes.resolve("GET", "/api/polls")[0], handlers.list_polls)
        self.assertIs(routes.resolve("POST", "/api/polls")[0], handlers.create_poll)

    def test_wrong_method_lists_allowed_methods(self):
        with self.assertRaises(ApiError) as caught:
            routes.resolve("DELETE", "/api/polls")
        self.assertEqual(caught.exception.headers["Allow"], "GET, POST")
        with self.assertRaises(ApiError) as caught:
            routes.resolve("GET", "/api/polls/1/votes")
        self.assertEqual(caught.exception.headers["Allow"], "POST")

    def test_ids_too_large_for_sqlite_do_not_match_a_route(self):
        # 20 digits overflows SQLite's 64-bit integers; it must be a 404, never a 500.
        with self.assertRaises(ApiError) as caught:
            routes.resolve("GET", "/api/polls/" + "9" * 20)
        self.assertEqual(caught.exception.status, 404)
        handler, params = routes.resolve("GET", "/api/polls/" + "9" * 18)
        self.assertIs(handler, handlers.get_poll)

    def test_unknown_path_is_404_and_wrong_method_is_405(self):
        for method, path, status in [
            ("GET", "/api/nope", 404),
            ("GET", "/api/polls/abc", 404),
            ("DELETE", "/api/polls", 405),
            ("GET", "/api/polls/1/votes", 405),
        ]:
            with self.subTest(method=method, path=path):
                with self.assertRaises(ApiError) as caught:
                    routes.resolve(method, path)
                self.assertEqual(caught.exception.status, status)


if __name__ == "__main__":
    unittest.main()
