import unittest
from unittest import mock

import github_client
from diff_utils import build_line_to_position_map


def _post(*responses):
    with mock.patch.object(github_client.requests, "post", side_effect=responses) as post:
        github_client.post_pr_review("o", "r", 1, "t", "body", [{"path": "a.py", "position": 1, "body": "x"}])
    return post


class ReviewPostingTests(unittest.TestCase):
    ok = mock.Mock(status_code=200, ok=True, text="{}")
    bad = mock.Mock(status_code=422, ok=False, text="Position could not be resolved")

    def test_successful_review_is_sent_once(self):
        self.assertEqual(_post(self.ok).call_count, 1)

    def test_rejected_position_is_resent_without_inline_comments(self):
        post = _post(self.bad, self.ok)
        self.assertEqual(post.call_count, 2)
        self.assertEqual(post.call_args.kwargs["json"]["comments"], [])

    def test_position_counts_from_line_below_first_header(self):
        self.assertEqual(build_line_to_position_map("@@ -1 +1,2 @@\n a\n+b"), {1: 1, 2: 2})
