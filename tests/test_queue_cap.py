"""Run from the project root:  python -m unittest tests.test_queue_cap"""
import unittest
from unittest import mock

from flask import Flask

import jobs
import settings
from database import db
from models import ReviewJob


class QueueCapTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"   # in memory; your MySQL data isn't touched
        db.init_app(app)
        context = app.app_context()
        context.push()
        self.addCleanup(context.pop)
        db.create_all()
        patcher = mock.patch.object(settings, "MAX_QUEUED_JOBS_PER_REPO", 2)
        patcher.start()
        self.addCleanup(patcher.stop)

    def add(self, pr_number, repo_name="demo", source="webhook"):
        return jobs.enqueue_review(
            source=source, owner="sam", repo_name=repo_name, installation_id=1, pr_number=pr_number,
            pr_title="t", pr_author="sam", post_to_github=source == "webhook")

    def test_cap(self):
        first, _ = self.add(1)
        self.add(2)
        with self.assertRaises(jobs.QueueFull):
            self.add(3)
        with self.assertRaises(jobs.QueueFull):
            self.add(1, source="rerun")
        self.assertEqual(self.add(1), (first, False))            # a repeat push still merges
        self.assertTrue(self.add(3, repo_name="other")[1])       # other repositories are unaffected
        ReviewJob.query.filter_by(id=first.id).update({"status": "running"})
        db.session.commit()
        self.assertTrue(self.add(3)[1])                          # a running job doesn't count

    def test_zero_means_no_limit(self):
        with mock.patch.object(settings, "MAX_QUEUED_JOBS_PER_REPO", 0):
            for number in range(1, 8):
                self.assertTrue(self.add(number)[1])


if __name__ == "__main__":
    unittest.main()