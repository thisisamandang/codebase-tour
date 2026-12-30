import sqlite3
import tempfile
import unittest
from pathlib import Path

from server.db import Database, DuplicateVote


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Database(str(Path(tmp.name) / "test.db"))
        self.db.init_schema()

    def make_poll(self, question="Tea or coffee?", labels=("Tea", "Coffee")):
        poll_id = self.db.create_poll(question, labels)
        return self.db.get_poll(poll_id)

    def test_create_and_read_back_with_zero_votes(self):
        poll = self.make_poll()
        self.assertEqual(poll.question, "Tea or coffee?")
        self.assertEqual([o.label for o in poll.options], ["Tea", "Coffee"])
        self.assertEqual([o.votes for o in poll.options], [0, 0])
        self.assertEqual(poll.total_votes, 0)

    def test_missing_poll_is_none(self):
        self.assertIsNone(self.db.get_poll(999))

    def test_init_schema_is_idempotent_and_keeps_data(self):
        poll = self.make_poll()
        self.db.init_schema()
        self.assertEqual(self.db.get_poll(poll.id).question, poll.question)

    def test_votes_are_counted_per_option(self):
        poll = self.make_poll()
        tea, coffee = poll.options
        self.db.record_vote(poll.id, tea.id, "voter-a")
        self.db.record_vote(poll.id, tea.id, "voter-b")
        self.db.record_vote(poll.id, coffee.id, "voter-c")
        counts = {o.label: o.votes for o in self.db.get_poll(poll.id).options}
        self.assertEqual(counts, {"Tea": 2, "Coffee": 1})
        self.assertEqual(self.db.get_poll(poll.id).total_votes, 3)

    def test_same_voter_cannot_vote_twice_in_one_poll(self):
        poll = self.make_poll()
        tea, coffee = poll.options
        self.db.record_vote(poll.id, tea.id, "voter-a")
        with self.assertRaises(DuplicateVote):
            self.db.record_vote(poll.id, coffee.id, "voter-a")
        self.assertEqual(self.db.get_poll(poll.id).total_votes, 1)

    def test_same_voter_can_vote_in_different_polls(self):
        first, second = self.make_poll("One?"), self.make_poll("Two?")
        self.db.record_vote(first.id, first.options[0].id, "voter-a")
        self.db.record_vote(second.id, second.options[0].id, "voter-a")

    def test_database_rejects_an_option_from_another_poll(self):
        first, second = self.make_poll("One?"), self.make_poll("Two?")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.record_vote(first.id, second.options[0].id, "voter-a")

    def test_list_is_newest_first_and_limited(self):
        ids = [self.make_poll("Poll %d?" % i).id for i in range(3)]
        listed = self.db.list_polls()
        self.assertEqual([p.id for p in listed], list(reversed(ids)))
        self.assertEqual([p.id for p in self.db.list_polls(limit=2)], ids[:0:-1])


if __name__ == "__main__":
    unittest.main()
