# ADR-002 — Commit command receipts with business effects

Status: Accepted | Related: RF-08, RNF-REL-02

## Context

A request can be retried while in progress or after its successful response was lost. A receipt outside the inventory transaction introduces a crash window and may duplicate effects.

## Alternatives

| Option | Benefits | Drawbacks |
|---|---|---|
| PostgreSQL receipt in same transaction | Atomic outcome and effect; durable across restarts | Extra writes, storage and key contention |
| Redis receipt/cache | Fast lookups | Dual-write consistency and eviction risk |
| Business resource ID only | Simple for a subset of creates | Does not cover restock, confirmation/cancellation or exact outcome replay |

## Decision

Scope the unique key to principal and operation; canonical semantic digest includes path and body. Claim with conflict-safe INSERT, commit receipt (status, safe response, Location where applicable) together with mutation or deterministic business conflict. Authorization and input checks precede receipt use. Rollbacks leave no claim; ambiguous outcomes are recovered by same-key retry. Retain at least 24h after commit, with conservative TTL and bounded cleanup.

## Consequences

Equivalent commands replay their original receipt even when state changed later; use a GET for current state and a new key for a new intent. A changed payload conflicts. Store only safe result data. Costs grow with write rate and retention; measure size and lookup plans. Verify duplicates, simultaneous same-key requests, pre/post-commit process termination and retention behavior.
