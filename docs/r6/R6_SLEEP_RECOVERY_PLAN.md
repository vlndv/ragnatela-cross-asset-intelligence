# R6 Sleep and Hibernation Recovery Plan

Classification: sleep/hibernation recovery not tested.

Sleep is not healthy collection time. In a separately approved test, record the UTC/monotonic
boundary and cursors, let the owner initiate sleep, resume, verify clock synchronization and network,
then confirm explicit outage duration, missed completed candles, bounded catch-up, daily-source
semantics, gap closure, cursor continuity, no duplicates, and graph/snapshot determinism. Do not
change power settings or wake timers. No sleep or hibernation was initiated by R6.
