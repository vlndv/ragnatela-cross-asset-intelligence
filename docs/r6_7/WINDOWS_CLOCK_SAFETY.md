# Windows clock safety

Frozen V7 evaluated source, leap state and phase offset. A synthetic sample with a valid source and a small offset still passed when the status included error 2. The revised probe reads Windows status and W32Time service state without a service change. It requires a running service, Leap Indicator 0, stratum 1–15, a non-local source, error 0 and absolute offset at most 2 seconds.

The reported successful synchronization must be timezone-interpretable, no more than one hour old and no later than the sample. The status sample must be at most 30 seconds old and no later than its evaluation. One hour and 30 seconds are conservative R6.7 engineering limits. The parser rejects incomplete, duplicate and unsupported status formats. It uses the Windows session's date culture for the timestamp and expects English status labels. A host outside that format requires a separately qualified adapter.

The ordinary non-elevated Windows sample reported zero synchronization error, stratum 5, Leap Indicator 0 and 0.311984-second absolute offset. Its reported last synchronization was 2026-12-13 14:04:42 UTC, and the status was sampled at 14:18:00 UTC. This establishes the observed clock result only. [Microsoft W32Time tools and settings](https://learn.microsoft.com/en-us/windows-server/networking/windows-time-service/windows-time-service-tools-and-settings)
