# Copyright (c) 2026 Wayne Davies
# SPDX-License-Identifier: GPL-3.0-or-later (see LICENSE at the repository root)

"""Tests for notarize.py's reading of signing.local (make check runs every tools/*_test.py)."""

import unittest

from notarize import problems, settings

DEV_ID = "Developer ID Application: Maya Example (ABCDE12345)"


class SettingsTest(unittest.TestCase):
    def test_reads_keys_and_skips_comments(self):
        text = (
            f"# a comment\nAPPLE_SIGNING_IDENTITY = {DEV_ID}\n\n"
            "# NOTARY_PROFILE = old\nNOTARY_PROFILE = apple-notary  # trailing\n"
        )
        self.assertEqual(
            settings(text),
            {"APPLE_SIGNING_IDENTITY": DEV_ID, "NOTARY_PROFILE": "apple-notary"},
        )

    def test_ready(self):
        conf = {"APPLE_SIGNING_IDENTITY": DEV_ID, "NOTARY_PROFILE": "apple-notary"}
        self.assertEqual(problems(conf), [])

    def test_other_certificates_and_no_profile_are_refused(self):
        found = problems({"APPLE_SIGNING_IDENTITY": "Tidemark Dev"})
        self.assertEqual(len(found), 2)
        self.assertEqual(len(problems({})), 2)


if __name__ == "__main__":
    unittest.main()
