"""Run from the project root:  python -m unittest tests.test_allowlist"""
import unittest
from unittest import mock

import settings


class AllowlistTest(unittest.TestCase):
    def test_matching(self):
        for allowed, owner, expected in (({"sam"}, "Sam", True), ({"sam"}, "eve", False),
                                         (set(), "sam", False), ({"*"}, "eve", True)):
            with mock.patch.object(settings, "ALLOWED_INSTALL_OWNERS", allowed):
                self.assertEqual(settings.owner_allowed(owner), expected, (allowed, owner))


if __name__ == "__main__":
    unittest.main()