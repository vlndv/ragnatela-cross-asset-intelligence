# Windows clock safety

An ordinary observation at `2026-12-13T19:23:40.785171Z` recorded a synchronized clock, Leap Indicator 0, stratum 5, source `time.windows.com,0x8`, sync error 0, last successful synchronization at `2026-12-13T18:27:57Z` and absolute phase offset 0.0591106 seconds. The offset was inside the frozen two-second threshold. This was a time-bounded observation.

The ordinary selection and full suites retain synthetic Windows Time parsing and validation tests for stopped or unsynchronized service, invalid status/source/stratum, missing or stale synchronization evidence and excessive offset. The integrated adapter test injected error 2 and observed denial before its synthetic credential boundary. No system time configuration changed.
