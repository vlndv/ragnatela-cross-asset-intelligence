# R6 Windows Logout Test Plan

Classification: logout recovery not tested.

After account/task approval, start the collector under the dedicated batch identity, capture its PID,
lease and heartbeat, then have the owner log out of the interactive account. Verify continued
heartbeats and collection from a separate approved administrator session; log back in and verify
credential availability, cursor continuity, API loopback access, and zero duplicates. Stop
gracefully. No logout was triggered during R6.
