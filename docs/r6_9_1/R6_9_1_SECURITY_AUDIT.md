# Security and publication audit

Changed Python paths passed Ruff lint and format. Whole-repository source/test lint reported 187 existing findings. Bandit reported 0 high, 9 medium and 21 low findings, matching R6.9's counts. The secret scan found existing public data identifiers, numerical test fingerprints and a synthetic credential keyword. No live credentials, private signing key, live authorization receipt, raw provider response or historical private evidence was included in the changed tracked files.

The installed dependency versions were queried using an initially empty advisory cache. Pip-audit reported no known vulnerabilities across 14 unique pinned versions, without skipped packages. This is a time-bounded public PyPI result. It covers the two installed qualification environments and does not establish coverage for optional dependencies absent from both.

Files were preserved in the local research worktree. Actual owner trust, stable live host admission and signed same-run recovery did not qualify, so there is no outbound branch publication.
