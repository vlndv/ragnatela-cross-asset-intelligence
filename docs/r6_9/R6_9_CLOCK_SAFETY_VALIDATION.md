# Clock safety validation

The existing R6.7 Windows Time semantics are intact. Stopped W32Time, unsynchronized leap indicator, invalid stratum or source, error 2, missing evidence, excessive offset and stale evidence remain blocking. The prospective R6.9 boundary takes a fresh sample after resource acquisition, then rechecks sample validity and consent immediately before the synthetic credential boundary. An injected error 2 after reservation prevented consumption and halted admission.

A fresh ordinary read-only status sample reported Leap Indicator 0, stratum 5, source `time.windows.com,0x8`, last successful sync 17:46:52 in the reported Windows local time, phase offset −0.3147037 s and Last Sync Error 0. Both actual ordinary module diagnostics observed `CLOCK_VERIFIED` on this sample interval. Restricted diagnostics could not establish the clock. The ordinary clock pass does not clear the launcher or audit-directory gates. No Windows settings were changed.
