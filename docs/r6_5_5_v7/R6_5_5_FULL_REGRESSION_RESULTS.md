# Candidate validation results

Both full runs and both numerical runs used the exact committed bytes of 103
source and test blobs, including all three hash-pinned fixtures. The
qualification snapshot was produced from the Git archive with command-local
line-ending conversion disabled. No protected file or expected fingerprint
was edited.

| Check | Python 3.11.16 | Python 3.14.9 |
|---|---|---|
| Full regression | 594 passed, 1 skipped, 107.15 s | 594 passed, 1 skipped, 104.56 s |
| Numerical certification | 74/74, 31.55 s | 74/74, 31.57 s |
| Real-time synthetic SQLite lease test | Passed separately, 121.719 s elapsed, contender rejected, original owner write OK, integrity ok | Passed separately, 121.693 s elapsed, contender rejected, original owner write OK, integrity ok |
| Compileall | Exit 0 | Exit 0 |
| Installed wheel | Isolated import, module help and console help exit 0 | Isolated import, module help and console help exit 0 |

All 73 added cases ran on both interpreters, including six certificate-verified
V7 loopback cases. The only default-suite skip was the established opt-in
real-time SQLite test. The opt-in runs tested this same executable commit.
The [sanitized test receipts](observed-case-results.json) include actual
recorded dispositions and immutable raw receipt hashes. Raw JUnit and console
outputs remain local in dist/v7-qualified, with the separate lease receipts
in dist/v7-qualification. The old worktree runs are retained independently.

The preliminary source revision with a direct-socket fallback experiment
was rejected by the unchanged dependency-boundary regression. The initial
Windows checkout also converted the three pinned JSON fixture files to CRLF,
causing 20 byte-hash-dependent failures per interpreter. Neither the
direct-socket refinement nor the intermediate commits are ancestors of
the qualified publication branch. The final suites used the repository's
canonical LF blob bytes without normalizing the expected test values.

Both local 1.4.1.dev0 archives passed strict Twine. All 64 wheel Python modules
and all seven changed paths in the source archive matched the candidate
Git blobs byte for byte. Wheel SHA-256 is
360ec12d4d93fc200c66c959c3897c7c9bb3054a88cc5452722f23800e1f0d4e.
Source archive SHA-256 is
856f8eee92d73eaa2d86a8e3ad36d6511d028bd47560e043d4d865b8da9c6f89.
These packages were built and installed offline. They were not published
as release artifacts.
