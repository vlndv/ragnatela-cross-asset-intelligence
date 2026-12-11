# Recorded shutdown events

The V6 and V7 runner paths were each exercised with the failure injected in
each transport arm. The V6 runs used only synthetic writes and a placeholder
fixture receipt. V7 used the same pinned schedule with test transport faults.
The paired records appear under shutdown_recorder in
[observed-case-results.json](observed-case-results.json).

| Version | Relevant recorded order |
|---|---|
| V6 | STOPPED → STOPPED checkpoint → RELEASE → both general CLOSE events |
| V7 | Both CLOSE events → FENCED_FINAL → STOPPED → one STOPPED checkpoint → RELEASE |

The V7 recorder checked actual successful SQLite commits during the run and
none after release. It checked all six immutable evidence hashes. It verified
that a durable STOPPED precluded resume, and that the affected socket was
invalidated and no additional write occurred after uncertainty. When
ownership was taken by a synthetic successor, the stale owner's release
returned false. There was no stale STOPPED or request-ledger commit.
