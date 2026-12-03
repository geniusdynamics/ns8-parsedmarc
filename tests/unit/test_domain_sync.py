#
# Copyright (C) 2026 Genius Dynamics
# SPDX-License-Identifier: GPL-3.0-or-later
#

"""Unit tests of the domain sync of other modules (parsedmarc_ns8.sync_tenants).

    python3 -m unittest discover -s tests/unit -v
"""

import importlib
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
pdm = importlib.import_module("parsedmarc_ns8")


def tenants():
    return [{"name": "acme", "domains": ["acme.example"]}, {"name": "beta", "domains": ["beta.example"]}]


def event(*items):
    return {"domains": [{"domain": d, "tenant": t} for d, t in items]}


class DomainSyncTest(unittest.TestCase):
    def test_tenant_names(self):
        self.assertEqual(pdm.sync_tenant_name("Customer-Acme"), "customeracme")
        self.assertEqual(pdm.sync_tenant_name("1abc"), "")
        self.assertEqual(pdm.sync_tenant_name(""), "")

    def test_adds_to_existing_tenants_only(self):
        result, synced, changed = pdm.sync_tenants(
            tenants(), event(("shop.acme.test", "Acme"), ("new.test", "gamma"), ("plain.test", "")), {})
        self.assertTrue(changed)
        self.assertEqual(result[0]["domains"], ["acme.example", "shop.acme.test"])
        self.assertEqual(synced, {"shop.acme.test": "acme"})
        # Nothing modified in place
        self.assertEqual(tenants()[0]["domains"], ["acme.example"])

    def test_hand_listed_domains_are_kept(self):
        # beta.example belongs to beta by hand: an event for acme does not move it
        result, synced, changed = pdm.sync_tenants(tenants(), event(("beta.example", "acme")), {})
        self.assertFalse(changed)
        self.assertEqual(result[1]["domains"], ["beta.example"])
        self.assertEqual(synced, {})
        # Nor is it removed when gone from ns8-kumomta
        result, synced, changed = pdm.sync_tenants(tenants(), event(), {})
        self.assertFalse(changed)
        self.assertEqual(result[1]["domains"], ["beta.example"])

    def test_removed_and_moved_domains(self):
        start, synced, _ = pdm.sync_tenants(tenants(), event(("shop.test", "acme")), {})
        moved, synced2, changed = pdm.sync_tenants(start, event(("shop.test", "beta")), synced)
        self.assertTrue(changed)
        self.assertEqual(moved[0]["domains"], ["acme.example"])
        self.assertEqual(moved[1]["domains"], ["beta.example", "shop.test"])
        gone, synced3, changed = pdm.sync_tenants(moved, event(), synced2)
        self.assertTrue(changed)
        self.assertEqual(gone[1]["domains"], ["beta.example"])
        self.assertEqual(synced3, {})

    def test_two_sources_do_not_remove_each_other(self):
        # postal1 syncs shop.test, then kumomta1 sends an event without it:
        # kumomta1 never added it, so it stays
        start, postal_synced, _ = pdm.sync_tenants(tenants(), event(("shop.test", "acme")), {})
        after, kumo_synced, changed = pdm.sync_tenants(start, event(("mail.test", "acme")), {})
        self.assertTrue(changed)
        self.assertEqual(after[0]["domains"], ["acme.example", "mail.test", "shop.test"])
        self.assertEqual(kumo_synced, {"mail.test": "acme"})
        # Nor can kumomta1 move a domain postal1 synced to another tenant
        moved, _, changed = pdm.sync_tenants(after, event(("shop.test", "beta")), kumo_synced)
        self.assertEqual(moved[0]["domains"], ["acme.example", "shop.test"])

    def test_unchanged_event(self):
        start, synced, _ = pdm.sync_tenants(tenants(), event(("shop.test", "acme")), {})
        _, _, changed = pdm.sync_tenants(start, event(("shop.test", "acme")), synced)
        self.assertFalse(changed)


if __name__ == "__main__":
    unittest.main()
