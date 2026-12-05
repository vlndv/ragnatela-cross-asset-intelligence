# R6 Windows Reboot Test Plan

Classification: `WINDOWS_REBOOT_RECOVERY_NOT_TESTED`.

In an owner-approved maintenance window: create a consistent backup; record lease/cursors/counts;
stop gracefully; owner reboots; verify clock and network; confirm the dedicated credential remains
available; manually start the disabled task; confirm stale-lease rules, cursor non-regression,
SQLite integrity, gap recording/reconstruction, graph/event continuity, API authentication, and no
duplicates. Repeat separately for an owner-controlled Windows Update restart.

Do not automate reboot. Simulation is not a PASS. No reboot occurred in R6.
