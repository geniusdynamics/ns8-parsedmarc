#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""Unit tests of bin/publish-report-authorization (external report
authorization records through ns8-dnshelper).

    python3 -m unittest discover -s tests/unit -v
"""

import importlib.machinery
import importlib.util
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "imageroot")
agent_stub = sys.modules.get("agent") or types.ModuleType("agent")
agent_stub.SD_WARNING = "<4>"
agent_stub.SD_ERR = "<3>"
agent_stub.redis_connect = lambda **kw: None
sys.modules.setdefault("agent", agent_stub)
tasks_stub = types.ModuleType("agent.tasks")
tasks_stub.run = None
sys.modules.setdefault("agent.tasks", tasks_stub)
agent_stub.tasks = sys.modules["agent.tasks"]
sys.path.insert(0, os.path.join(ROOT, "pypkg"))
loader = importlib.machinery.SourceFileLoader("publish_report_authorization",
                                              os.path.join(ROOT, "bin", "publish-report-authorization"))
spec = importlib.util.spec_from_loader(loader.name, loader)
pra = importlib.util.module_from_spec(spec)
loader.exec_module(pra)
import maildns  # noqa: E402


class FakeHelper:
    def __init__(self, zone="example.net", records=None, allowed=True):
        self.zone, self.records, self.allowed, self.calls = zone, list(records or []), allowed, []

    def __call__(self, agent_id, action, data, extra=None):
        self.calls.append((action, data))
        if action == "has-zone":
            managed = data["name"] == self.zone or data["name"].endswith("." + self.zone)
            return {"exit_code": 0, "output": {"managed": managed, "zone": self.zone if managed else "",
                                               "allowed": self.allowed, "access": "write" if self.allowed else "none"}}
        if action == "get-records":
            return {"exit_code": 0, "output": {"records": [r for r in self.records if r["type"] == data.get("type", r["type"])]}}
        if action == "apply-changes":
            for r in data.get("remove", []):
                self.records.remove(r)
            self.records.extend(data.get("add", []))
            return {"exit_code": 0, "output": {}}
        return {"exit_code": 1, "output": [{"error": "invalid_request"}]}


class TestReportAuthorization(unittest.TestCase):
    def test_report_domains(self):
        settings = {"report_addresses": {"dmarc": "dmarc@Reports.Example.net, mailto:other@x.example.org, bad"}}
        self.assertEqual(pra.report_domains(settings), ["reports.example.net", "x.example.org"])

    def test_needs_authorization(self):
        self.assertFalse(pra.needs_authorization("example.net", "reports.example.net"))
        self.assertFalse(pra.needs_authorization("reports.example.net", "reports.example.net"))
        self.assertTrue(pra.needs_authorization("acme.example", "reports.example.net"))

    def test_publish_and_cleanup(self):
        fake = FakeHelper(records=[{"name": "@", "type": "TXT", "data": "v=spf1 -all"},
                                   {"name": "byhand.example._report._dmarc.reports", "type": "TXT", "data": "v=DMARC1"}])
        helper = maildns.DnsHelper("module/dnshelper1", fake)
        state = pra.publish_for(helper, "reports.example.net", ["acme.example", "beta.example", "example.net"], [])
        self.assertEqual(state["status"], "published")
        self.assertEqual(state["names"], ["acme.example._report._dmarc.reports.example.net",
                                          "beta.example._report._dmarc.reports.example.net"])
        self.assertIn({"name": "acme.example._report._dmarc.reports", "type": "TXT", "data": "v=DMARC1"}, fake.records)
        # beta leaves the tenants: its record goes, the one written by hand stays
        state = pra.publish_for(helper, "reports.example.net", ["acme.example"], state["names"])
        names = {r["name"] for r in fake.records}
        self.assertNotIn("beta.example._report._dmarc.reports", names)
        self.assertIn("byhand.example._report._dmarc.reports", names)
        self.assertEqual(state["names"], ["acme.example._report._dmarc.reports.example.net"])
        # Nothing to do
        state = pra.publish_for(helper, "reports.example.net", ["acme.example"], state["names"])
        self.assertEqual(state["status"], "in_sync")

    def test_unmanaged_and_not_permitted(self):
        helper = maildns.DnsHelper("module/dnshelper1", FakeHelper(zone="other.example"))
        self.assertEqual(pra.publish_for(helper, "reports.example.net", ["acme.example"], [])["status"], "unmanaged")
        helper = maildns.DnsHelper("module/dnshelper1", FakeHelper(allowed=False))
        state = pra.publish_for(helper, "reports.example.net", ["acme.example"], ["kept"])
        self.assertEqual((state["status"], state["names"]), ("not_permitted", ["kept"]))


if __name__ == "__main__":
    unittest.main()
