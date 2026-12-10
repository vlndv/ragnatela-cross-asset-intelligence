# R6.5.4 comprehensive report

The historical V4 candidate, tree, protocol and unused authorization history
remain unchanged. V5 layers a corroborated Windows discovery contract over
the existing process and SQLite gates. Its engineering pass does not certify
this host for a live attempt.

## Required questions

| # | Finding |
|---|---|
| 1 | Windows returned WBEM_E_ACCESS_DENIED, 0x80041003, for root/cimv2. A PID-only query and a different class also failed. The exact ACL, token restriction or provider access check was not established. |
| 2 | Yes. The denial reproduced on the target Windows host from PowerShell and the packaged runner's offline discovery code. |
| 3 | Not in the tested non-admin execution context. No other logged-in user's current CIM access was inferred. |
| 4 | Explicit CIM first, WMI only on typed access-denied/unavailable outcomes, and documented Toolhelp/query-limited corroboration. |
| 5 | Complete provider records plus matching native observations can supply the mandatory fields. The native-only result on this host does not supply external command lines. |
| 6 | Native corroboration and launcher checks ran without administrator privileges. Complete provider-backed enumeration did not pass in that context. |
| 7 | Relevant backend disagreements and duplicate or incomplete identity records produce blockers. Fields are not opportunistically mixed into an apparently clean record. |
| 8 | The two native samples must agree on exact FILETIME ticks, image, parent and session. A missing record, inconsistent PID, or image opened after the original inventory cut blocks. |
| 9 | Child-to-parent links require a non-later parent creation time. Visible cycles, missing required parents and impossible chronology block. |
| 10 | V4 rejected non-self image/argv[0] mismatches before classifying the Python command. Its own redirector allowance did not apply to external BELIAL. |
| 11 | Same-session adjacent Python redirector, actual paths, chronological parent, identical argument tail, and the redirector's venv home matching the physical base image. A recognized module entry and absence of a collector/root binding complete the classification, subject to SQLite. |
| 12 | Yes. V5 parses collector invocation and exact state-root binding before granting any external non-collector result. |
| 13 | No. A different run ID does not exempt a collector bound to the target state root. |
| 14 | Yes. Ownership SQL, generation fences and storage writes are unchanged. |
| 15 | No. Incomplete mandatory identity stays blocked and the attempt statuses remain visible. The only ephemeral helper accounted for is the exact fixed-command child created, verified and waited for by the discovery code. |
| 16 | Yes, four installed help-only runs attested the two launch routes across both Python versions. Supported whole-host discovery still failed. |
| 17 | Yes, 479 passed and one established skip on each version. |
| 18 | Yes, 74/74 on each version. |
| 19 | Yes within scope. Wheel, sdist, Twine, installed import, lint, compileall, Bandit, secret scan, and cached dependency audit passed the documented gates. |
| 20 | No real credential was accessed. |
| 21 | No OANDA requests were transmitted. |
| 22 | No. Historical Git objects, evidence, protected projects and production main were preserved. |
| 23 | e467fb02bda5a07d3d892e07235bc9e43fbfd776, tree 1a34f4dd248ec256f5bad6075e62b5c652588ede. |
| 24 | 96abf12d803c7323e943d21d19e63f34dd64aa8192fa93cda7af0abe0cac9eae. |
| 25 | No. R6_5_4_ENGINEERING_PASS_HOST_BLOCKED. |
| 26 | A later separate owner decision must bind the exact candidate, tree, protocol fingerprint, proposed run ID and both root identities and supply a fresh offset-aware UTC timestamp. A complete preflight remains mandatory. |

See [the fault matrix](PROCESS_DISCOVERY_FAULT_MATRIX.md), [actual Windows evidence](WINDOWS_REAL_HOST_OFFLINE_QUALIFICATION.md)
and [the frozen authorization register](R6_5_4_OWNER_DECISION_REGISTER.md) for
reproduction, boundaries and the exact proposed approval scope.
