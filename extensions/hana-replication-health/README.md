# Offline HANA replication health assessment

This independent, **AI-assisted prototype** was prepared for the repository owner's review. It is not part of SUSE's upstream resource agent and is not a claim of personal authorship or real-world deployment by the owner. The imported upstream implementation and its attribution remain unchanged. See [SUSE SAPHanaSR](https://github.com/SUSE/SAPHanaSR), whose agents and supported deployment guidance are the source project, and the repository's [GPL v2 license](../../LICENSE). This new extension is offered under GPL-2.0-only.

## What it demonstrates

A small deterministic policy evaluator converts a synthetic normalized snapshot into a documented health assessment for a two-site scenario. An agent or operator could consume this assessment as one read-only input to an incident workflow. There is no LLM, actual HANA adapter, cluster integration, credential handling, networking, execution of commands on machines, or promotion logic. The prototype has no ability to change infrastructure.

**Never use HEALTHY as a failover authorization.** True operational decisions require supported vendor tooling and independent validation of all prerequisites, fencing, quorum, service state, topology, data-loss exposure, and human approval. This example does not evaluate those conditions or guarantee any RPO/RTO.

## Run locally

Requires Python 3.9+; standard library only. From this directory:

```sh
python assess.py fixtures/healthy.json --as-of 2026-01-15T12:01:00Z
python -m unittest -v
```

The timestamp is fixed for repeatability. Without --as-of the actual UTC clock is used; the historical fixture intentionally becomes stale. Optional --max-age and --max-lag specify example thresholds (default 120 and 30 seconds); they are illustrative, not recommended production values.

Exit codes: 0 = HEALTHY, 1 = DEGRADED, 2 = UNKNOWN. Output is JSON with status, reason codes and evidence.

## Input contract

- schema_version: integer 1
- observed_at: ISO timestamp with explicit UTC offset, representing the whole snapshot collection time
- sites: exactly two records with distinct site_id strings
- role: PRIMARY or SECONDARY
- health: OK or ERROR
- secondary replication_state: ACTIVE, INACTIVE or ERROR
- secondary lag_seconds: finite, nonnegative number

All are **normalized synthetic fields**, not names/values asserted to come from HANA or Pacemaker directly. Mapping real telemetry and checking sampling consistency are future design questions. ACTIVE alone is not treated as sufficient evidence of healthy replication.

| Observation | Classification |
|---|---|
| Complete, fresh, one primary + one secondary, both OK, ACTIVE and lag within policy | HEALTHY |
| Fresh, known role mismatch, explicit ERROR/INACTIVE or excessive lag | DEGRADED |
| Stale/future timestamp, malformed/missing/unknown required data, invalid threshold | UNKNOWN |

UNKNOWN takes precedence over degraded reasons if required evidence is missing, but known degraded reasons are retained when both can be evaluated. Equality with a threshold is permitted. The model covers only a two-record snapshot and does not prove actual cluster consistency or monitor multi-service lag.

## Verified in this prototype

The 16 standard-library unit tests include threshold equality, excessive lag, stale/future data, dual primary/secondary, missing roles, inactive/unknown replication, malformed lag, missing lag with a known problem, site error, duplicate IDs, ambiguous timestamp and CLI exit codes (including an invalid policy). They ran against synthetic fixtures only; neither real SAP HANA infrastructure nor the upstream resource-agent test suite was executed.

## Review path

A reviewer can run the tests, check the deliberately conservative policy, specify a versioned normalization contract and add additional synthetic scenarios. Any eventual real collector requires separately authorized validation against official supported interfaces. Record actual reviews and implemented changes honestly rather than attributing the upstream or AI-assisted work to the repository owner.
