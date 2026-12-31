import json
import unittest
from replay import CPU, TEMPLATE, policy, replay


class TemplateTests(unittest.TestCase):
    def setUp(self):
        template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
        self.resources = {r["name"]: r for r in template["resources"]}

    def props(self, name):
        return self.resources[name]["properties"]

    def test_private_interface(self):
        self.assertNotIn("publicIPAddress", json.dumps(self.resources))
        config, = self.props("nic-ops")["ipConfigurations"]
        self.assertIn("workload", config["properties"]["subnet"]["id"])

    def test_inbound_rule(self):
        subnet, = self.props("vnet-ops")["subnets"]
        self.assertFalse(subnet["properties"]["defaultOutboundAccess"])
        self.assertIn("nsg-ops", subnet["properties"]["networkSecurityGroup"]["id"])
        rule, = self.props("nsg-ops")["securityRules"]
        self.assertEqual(rule["properties"]["direction"], "Inbound")
        self.assertEqual(rule["properties"]["access"], "Deny")

    def test_password_disabled(self):
        profile = self.props("vm-ops")["osProfile"]
        self.assertTrue(profile["linuxConfiguration"]["disablePasswordAuthentication"])
        self.assertNotIn("adminPassword", profile)

    def test_scope(self):
        alert = self.resources["vm-ops-cpu"]
        self.assertEqual(alert["dependsOn"], alert["properties"]["scopes"])
        self.assertIn("'vm-ops'", alert["properties"]["scopes"][0])
        self.assertEqual(policy(TEMPLATE), 80)


class IncidentTests(unittest.TestCase):
    def run_trace(self, values):
        return list(replay(values, 80))

    def test_sample(self):
        rows = self.run_trace(CPU)
        events = [(i, r["state"]) for i, r in enumerate(rows)
                  if r["state"] in ("FIRED", "RESOLVED")]
        self.assertEqual(events, [(9, "FIRED"), (13, "RESOLVED")])

    def test_exact_limit(self):
        self.assertEqual(self.run_trace([80]*5)[-1]["state"], "OK")

    def test_short_spike(self):
        self.assertFalse(self.run_trace([20, 20, 100, 20, 20])[-1]["active"])

    def test_no_repeat(self):
        rows = self.run_trace([95]*20)
        self.assertEqual(sum(r["state"] == "FIRED" for r in rows), 1)

    def test_missing_data_keeps_incident_open(self):
        rows = self.run_trace([90]*5 + [0, None] + [10]*5)
        self.assertTrue(rows[-1]["active"])
        self.assertEqual(rows[-1]["state"], "RECOVERY 1/3")

    def test_new_violation_resets_recovery(self):
        rows = self.run_trace([81]*5 + [75, 100, 0])
        self.assertEqual(rows[-1]["state"], "RECOVERY 1/3")

    def test_invalid_input(self):
        for value in [-1, 101, float("nan"), True]:
            with self.assertRaises(ValueError):
                self.run_trace([value])

    def test_higher_threshold(self):
        self.assertFalse(any(r["active"] for r in replay(CPU, 95)))
