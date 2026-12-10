#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""Unit tests of the INI writer (imageroot/pypkg/parsedmarc_ns8.py).

Run from the repository root, without a node:

    python3 -m unittest discover -s tests/unit -v

The NS8 agent package is replaced by a stub.
"""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PYPKG = os.path.join(HERE, "..", "..", "imageroot", "pypkg")

agent_stub = types.ModuleType("agent")
agent_stub.SD_WARNING = "<4>"
agent_stub.SD_ERR = "<3>"
agent_stub.redis_connect = lambda **kw: None
sys.modules.setdefault("agent", agent_stub)
sys.path.insert(0, PYPKG)

import parsedmarc_ns8  # noqa: E402


class IniValue(unittest.TestCase):
    def test_percent_is_literal(self):
        # parsedmarc parses with interpolation=None: no escaping, no unescaping
        self.assertEqual(parsedmarc_ns8._ini_value("pass%word"), "pass%word")

    def test_double_percent_is_kept(self):
        self.assertEqual(parsedmarc_ns8._ini_value("pass%%word"), "pass%%word")

    def test_newline_becomes_space(self):
        self.assertEqual(parsedmarc_ns8._ini_value("a\nb"), "a b")

    def test_bool(self):
        self.assertEqual(parsedmarc_ns8._ini_value(True), "True")
        self.assertEqual(parsedmarc_ns8._ini_value(False), "False")

    def test_ini_section(self):
        text = parsedmarc_ns8._ini([("imap", {"password": "p%w", "host": "h"})])
        self.assertIn("password = p%w", text)
        self.assertIn("[imap]", text)


if __name__ == "__main__":
    unittest.main()
