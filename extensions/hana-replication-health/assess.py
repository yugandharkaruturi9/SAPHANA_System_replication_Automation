#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline assessment of an explicitly normalized, synthetic two-site snapshot."""
import argparse
import datetime as dt
import json
import math
from pathlib import Path

SCHEMA_VERSION = 1
UTC = dt.timezone.utc


def parse_timestamp(value):
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    result = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError("timestamp requires a UTC offset")
    return result.astimezone(UTC)


def nonnegative_number(value):
    return (isinstance(value, (float, int)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def assess(snapshot, as_of, max_age=120, max_lag=30):
    """Return status, stable reason codes and human-readable evidence."""
    unknown = []
    degraded = []
    evidence = {}

    def finish():
        status = "UNKNOWN" if unknown else "DEGRADED" if degraded else "HEALTHY"
        return {"status": status, "reason_codes": list(dict.fromkeys(unknown + degraded)) or ["WITHIN_POLICY"],
                "evidence": evidence,
                "note": "Observation only; never authorizes promotion or failover."}

    if not isinstance(snapshot, dict) or type(snapshot.get("schema_version")) is not int or snapshot["schema_version"] != SCHEMA_VERSION:
        unknown.append("INVALID_SCHEMA")
        return finish()
    if (not nonnegative_number(max_age) or not nonnegative_number(max_lag)
            or as_of.tzinfo is None or as_of.utcoffset() is None):
        unknown.append("INVALID_POLICY")
        return finish()
    evidence.update({"max_age_seconds": max_age, "max_lag_seconds": max_lag})
    try:
        observed = parse_timestamp(snapshot.get("observed_at"))
        age = (as_of - observed).total_seconds()
        evidence["snapshot_age_seconds"] = age
    except (ValueError, OverflowError):
        unknown.append("INVALID_TIMESTAMP")
        return finish()
    if age < 0:
        unknown.append("FUTURE_SNAPSHOT")
        return finish()
    if age > max_age:
        unknown.append("STALE_SNAPSHOT")
        return finish()

    sites = snapshot.get("sites")
    if not isinstance(sites, list) or len(sites) != 2 or not all(isinstance(site, dict) for site in sites):
        unknown.append("INVALID_TOPOLOGY")
        return finish()
    names = [site.get("site_id") for site in sites]
    if not all(isinstance(name, str) and name.strip() for name in names) or len(set(names)) != 2:
        unknown.append("INVALID_SITE_IDENTITIES")
        return finish()
    roles = [site.get("role") for site in sites]
    evidence["reported_roles"] = dict(zip(names, roles))
    if not all(role in ("PRIMARY", "SECONDARY") for role in roles):
        unknown.append("UNKNOWN_ROLE")
        return finish()
    if roles.count("PRIMARY") != 1 or roles.count("SECONDARY") != 1:
        degraded.append("ROLE_MISMATCH")
        return finish()
    primary = sites[roles.index("PRIMARY")]
    secondary = sites[roles.index("SECONDARY")]
    evidence["reported_health"] = {site["site_id"]: site.get("health") for site in (primary, secondary)}
    for site in (primary, secondary):
        health = site.get("health")
        if health not in ("OK", "ERROR"):
            unknown.append("UNKNOWN_SITE_HEALTH")
        elif health == "ERROR":
            degraded.append("SITE_HEALTH_ERROR")
    state = secondary.get("replication_state")
    evidence["secondary_replication_state"] = state
    if state not in ("ACTIVE", "ERROR", "INACTIVE"):
        unknown.append("UNKNOWN_REPLICATION_STATE")
    elif state != "ACTIVE":
        degraded.append("REPLICATION_NOT_ACTIVE")
    lag = secondary.get("lag_seconds")
    if not nonnegative_number(lag):
        unknown.append("UNKNOWN_LAG")
    else:
        evidence["secondary_lag_seconds"] = lag
        if lag > max_lag:
            degraded.append("LAG_EXCEEDS_THRESHOLD")
    return finish()


def reject_constant(value):
    raise ValueError("non-finite JSON constant: " + value)


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: " + key)
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="normalized local JSON file")
    parser.add_argument("--as-of", help="timezone-aware ISO timestamp; defaults to current UTC")
    parser.add_argument("--max-age", type=float, default=120)
    parser.add_argument("--max-lag", type=float, default=30)
    args = parser.parse_args()
    try:
        as_of = parse_timestamp(args.as_of) if args.as_of else dt.datetime.now(UTC)
        with args.snapshot.open(encoding="utf-8") as source:
            snapshot = json.load(source, parse_constant=reject_constant, object_pairs_hook=object_pairs)
        result = assess(snapshot, as_of, args.max_age, args.max_lag)
    except (OSError, ValueError, RecursionError, OverflowError):
        result = {"status": "UNKNOWN", "reason_codes": ["UNREADABLE_OR_INVALID_INPUT"],
                  "evidence": {}, "note": "Observation only; never authorizes promotion or failover."}
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return {"HEALTHY": 0, "DEGRADED": 1, "UNKNOWN": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
