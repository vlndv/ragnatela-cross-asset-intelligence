# Original Missing-Runner Root Cause

The R6.5 candidate `e24abbbc3474a29f199da34a106e072afb9a6c15` contained protocol, scheduling, budget and analysis utilities but no CLI path that could cross the authorization boundary into a bounded collector lifecycle. The later blocker commit `d4013bec8a4f3911d00b5443468f417cf6d15c4c` correctly classified the attempted launch as `R6_5_LIVE_PREFLIGHT_BLOCKED` before credential access or provider traffic.

R6.5.1 adds a new versioned runner. It does not alter, authorize or reclassify the prior candidate or blocked attempt.

