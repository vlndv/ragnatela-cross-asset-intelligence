# R6.5.3 Windows launch engineering qualification

**Outcome** R6_5_3_WINDOWS_LAUNCH_ENGINEERING_PASS. Live execution remains unauthorized.

## What changed

The frozen V3 console launch failed because the Windows console executable starts a
Python redirector and a base interpreter. V3 matched the console parent as a same-root
independent collector and could not attest the Python worker. Its parser also did not
recognize the functioning package module entry point.

V4 matches the actual current Windows image and Python runtime, the complete CLI
arguments, and one explicit, absolute state root and run ID. It checks each required
parent PID and chronological link through the redirector and console launcher to the
invoking process. A missing, cyclic, or later-created required parent blocks. Python
3.14 may retain the redirector path as the base process's first command-line token.
That alias is accepted only for the current process when both images, the parent
link and the argument vector match.

Only attested chain members are exempted. An immediate PowerShell launcher with an
explicit console command must match the launcher path and arguments. Unreadable
processes, image/command mismatches, a competing same-root collector even with a
different run ID, and active or unreadable authoritative ownership continue to block.
SQLite discovery reads the ownership table in read-only mode. The ownership and
collector implementation files are unchanged.

## Observed Windows execution

The final wheel was installed offline into separate Python 3.11.16 and 3.14.9 virtual
environments. The real Windows process table was sampled while the installed console
and documented package module displayed argparse help. The test supplied no receipt,
did not enter the runner and did not create a state root. V4 assessed the real launch
shapes and the frozen V3 classifier replayed them with the previous command ID.
Results matched on both interpreters.

| Path | V3 replay | V4 |
|---|---|---|
| Console launcher | INDEPENDENT_COLLECTOR | LAUNCHER_HELPER |
| Console Python redirector | Not recognized | LAUNCHER_HELPER |
| Console Python worker | AMBIGUOUS_PROCESS | SELF_RUNNER |
| Package-module Python redirector | Not recognized | LAUNCHER_HELPER |
| Package-module Python worker | AMBIGUOUS_PROCESS | SELF_RUNNER |

The full snapshot still reported an inaccessible PowerShell process and one or two
unrelated Python records with unresolved image/argument mismatches. Earlier read-only
inspection established the PowerShell process's session, owner, creation time and
Explorer parent, but not its executable path or command line. A console-host child
does not establish its role. No settings, permissions or processes were changed.
A future live preflight must obtain sufficient process evidence or stop. The help
tests do not certify unobserved launcher implementations, a clean future host,
OANDA or 24-hour reliability.

## Regression and preservation evidence

| Check | Result |
|---|---|
| Python 3.11.16 complete suite | 429 passed, 1 established real-time lease skip |
| Python 3.14.9 complete suite | 429 passed, 1 established real-time lease skip |
| New deterministic launch and receipt tests | 28 included in each complete suite |
| Certified numerical subset | 74/74 on each interpreter |
| Changed-path Ruff and formatting, complete compileall | Passed |
| Wheel, source distribution, strict Twine metadata | Passed |
| Installed wheel on both interpreters | Passed, all 58 Python modules matched the candidate's Git blobs after Windows newline normalization |
| Bandit | Zero changed-path medium or high findings. Full source had zero high and nine unchanged B608 findings in previously reviewed modules. |
| Changed-path secret scan | No credential findings. Documentation alerts were reviewed as public Git, protocol, root-identity, draft or artifact digests. |
| Offline dependency advisory replay | All 14 installed external dependency versions covered, zero active advisories in cached PyPI responses dated 2026-12-07T16:59:16Z. No fresh advisory API queried. |
| Historical evidence and owner decisions | No historical documentation, evidence, or fixture Git blob changed. Protected owner reports and the unused private V3 receipt matched their previous byte hashes. Production main was unchanged. |

Windows checkout converted three certified JSON fixtures from LF to CRLF on the
initial test runs. The authoritative runs used their byte-identical Git blobs in
the isolated worktree. No expected checksum or historical checkout was changed.

The manifest records the executable candidate. The pending draft has no approval
timestamp and was rejected by the executable validator. There were zero OANDA GETs
and no credential access, trading, production activation, or new authorized receipt.
