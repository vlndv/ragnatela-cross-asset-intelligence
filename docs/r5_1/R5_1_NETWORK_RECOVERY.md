# R5.1 Network Recovery

`NETWORK_RECOVERY_PASS`.

At minute 60 the verified collector stopped gracefully and the OANDA adapter received four
deliberately injected timeout attempts. One collection run failed, one closed `TIMEOUTERROR` gap
was recorded, existing observations remained intact, and the next authentic OANDA collection
succeeded. Recovery completed in 8.504207 seconds with SQLite `ok` and zero open gaps.

Separately, the live provider returned two real HTTP 504 responses (one metal each). Both succeeded
on bounded retry and caused neither a failed collection run nor a persistent gap. Synthetic and
actual provider evidence are not conflated.
