"""Run from the project root:  python -m unittest tests.test_review_rules"""
import unittest
from unittest import mock

import settings
from review_rules import skip_reason


class ReviewRulesTest(unittest.TestCase):
    def test_rules(self):
        label = {"name": "skip-review"}
        with mock.patch.multiple(settings, SKIP_DRAFT_PRS=True, SKIP_BOT_PRS=True, SKIP_LABEL="skip-review"):
            for action, pr, removed, reviewed in (
                ("opened", {}, None, True),
                ("opened", {"draft": True}, None, False),
                ("ready_for_review", {"draft": False}, None, True),
                ("synchronize", {"user": {"type": "Bot"}}, None, False),
                ("synchronize", {"labels": [label]}, None, False),
                ("unlabeled", {"state": "open", "labels": []}, label, True),
                ("unlabeled", {"state": "open"}, {"name": "bug"}, False),
                ("unlabeled", {"state": "closed"}, label, False),
                ("edited", {}, None, False),
            ):
                self.assertEqual(skip_reason(action, pr, removed) is None, reviewed, (action, pr, removed))


if __name__ == "__main__":
    unittest.main()