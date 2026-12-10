# Real Windows offline qualification

The wheel was installed into two independent local virtual environments. The
diagnostic ran under the existing V1N\CodexSandboxOffline context and used only
the installed r6-5-4-live-ab-run subcommand's --help path. It supplied an
offline-only run ID and an absent scratch state path, but no receipt or evidence
root. Exactly the observed argument vectors were compared by the V5 classifier
to the known help invocations.

| Interpreter | Entry point | Observed PID chain | Result |
|---|---|---|---|
| 3.11.16 | Installed console | 26648 → 15752 → 10016 | Helper → helper → self, exit 0 |
| 3.11.16 | Package module | 28924 → 27280 | Helper → self, exit 0 |
| 3.14.9 | Installed console | 24192 → 16880 → 24628 | Helper → helper → self, exit 0 |
| 3.14.9 | Package module | 8160 → 9464 | Helper → self, exit 0 |

The chains were observed at 01:48:15 and 01:48:18 UTC on 2026-12-10. Physical
images, redirector and base identity, parent PIDs and creation order were
checked. No scratch state was created. The version-dependent argv diagnostic
was restricted to the help processes that the tool started. It is not imported
by the wheel or live probe.

The same run separately executed the real supported discovery path. Both Python
versions reported CIM:ACCESS_DENIED, WMI:ACCESS_DENIED, and native-only provenance
with 13 corroborated native records and 10 discovery issue entries per sample.
These snapshots did not establish complete identity or host readiness. No
collector, broker connection or credential lookup was executed.

Reproduction from the corresponding isolated wheel environment:

    python -I -B tools/r6_5_4_windows_launch_evidence.py
