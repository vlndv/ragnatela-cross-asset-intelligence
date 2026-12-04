# Graceful Shutdown Test

Both the 180-second official-source segment and the post-crash synthetic restart recorded:

`RUNNING -> STOP_REQUESTED -> FINAL_CHECKPOINT -> STOPPED`.

For the official-source segment the request was recorded at `2026-12-04T11:57:53.080619Z`,
final checkpoint at `2026-12-04T11:57:53.082141Z`, and stopped at
`2026-12-04T11:57:53.084148Z`. The lease was released, integrity was `ok`, cursors were committed,
and exit status was zero.
