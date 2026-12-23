# SPDX-License-Identifier: GPL-2.0-only
import copy
import datetime as dt
import json
import subprocess
import sys
import unittest
from pathlib import Path
from assess import assess, parse_timestamp

ROOT = Path(__file__).resolve().parent
FIXTURE = json.loads((ROOT / "fixtures/healthy.json").read_text())
AS_OF = parse_timestamp("2026-01-15T12:01:00Z")


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = copy.deepcopy(FIXTURE)

    def check(self, status, reason, **kwargs):
        result = assess(self.snapshot, AS_OF, **kwargs)
        self.assertEqual(status, result["status"])
        self.assertIn(reason, result["reason_codes"])

    def test_healthy(self):
        self.check("HEALTHY", "WITHIN_POLICY")

    def test_boundary_inclusive(self):
        self.snapshot["sites"][1]["lag_seconds"] = 30
        self.check("HEALTHY", "WITHIN_POLICY", max_age=60)

    def test_lag_exceeded(self):
        self.snapshot["sites"][1]["lag_seconds"] = 31
        self.check("DEGRADED", "LAG_EXCEEDS_THRESHOLD")

    def test_stale(self):
        self.check("UNKNOWN", "STALE_SNAPSHOT", max_age=59)

    def test_future(self):
        self.snapshot["observed_at"] = "2026-01-15T12:02:00Z"
        self.check("UNKNOWN", "FUTURE_SNAPSHOT")

    def test_dual_primary(self):
        self.snapshot["sites"][1]["role"] = "PRIMARY"
        self.check("DEGRADED", "ROLE_MISMATCH")

    def test_dual_secondary(self):
        self.snapshot["sites"][0]["role"] = "SECONDARY"
        self.check("DEGRADED", "ROLE_MISMATCH")

    def test_role_missing(self):
        del self.snapshot["sites"][1]["role"]
        self.check("UNKNOWN", "UNKNOWN_ROLE")

    def test_inactive_replication(self):
        self.snapshot["sites"][1]["replication_state"] = "INACTIVE"
        self.check("DEGRADED", "REPLICATION_NOT_ACTIVE")

    def test_unknown_state(self):
        self.snapshot["sites"][1]["replication_state"] = "SOMETHING_ELSE"
        self.check("UNKNOWN", "UNKNOWN_REPLICATION_STATE")

    def test_missing_lag_with_inactive(self):
        self.snapshot["sites"][1]["replication_state"] = "INACTIVE"
        del self.snapshot["sites"][1]["lag_seconds"]
        self.check("UNKNOWN", "UNKNOWN_LAG")
        self.assertIn("REPLICATION_NOT_ACTIVE", assess(self.snapshot, AS_OF)["reason_codes"])

    def test_invalid_lag(self):
        for value in (-1, True, "12", float("nan")):
            self.snapshot["sites"][1]["lag_seconds"] = value
            with self.subTest(value=value):
                self.check("UNKNOWN", "UNKNOWN_LAG")

    def test_health_error(self):
        self.snapshot["sites"][0]["health"] = "ERROR"
        self.check("DEGRADED", "SITE_HEALTH_ERROR")

    def test_duplicate_identity(self):
        self.snapshot["sites"][1]["site_id"] = self.snapshot["sites"][0]["site_id"]
        self.check("UNKNOWN", "INVALID_SITE_IDENTITIES")

    def test_naive_timestamp(self):
        self.snapshot["observed_at"] = "2026-01-15T12:00:00"
        self.check("UNKNOWN", "INVALID_TIMESTAMP")

    def test_cli_exit_codes(self):
        for policy, expected in (([], 0), (["--max-lag", "1"], 1), (["--max-age", "1"], 2),
                                 (["--max-lag", "nan"], 2)):
            result = subprocess.run([sys.executable, str(ROOT / "assess.py"), str(ROOT / "fixtures/healthy.json"),
                                     "--as-of", "2026-01-15T12:01:00Z", *policy],
                                    check=False, capture_output=True, text=True)
            self.assertEqual(expected, result.returncode, result.stderr)
            self.assertIn("status", json.loads(result.stdout))


if __name__ == "__main__":
    unittest.main()
