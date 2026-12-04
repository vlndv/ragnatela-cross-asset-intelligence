# Matched Control Design

`select_matched_controls` accepts a frozen event time and pre-event candidates. It matches instrument, direction, session and volatility regime, excludes candidates at or after the event, sorts deterministically by prior time and identity, and caps results at 100.

The selector never reads the candidate outcome field. A test proves that a recent negative-outcome control is selected ahead of an older positive-outcome control while future and wrong-regime rows are excluded. This is design support, not a completed study or optimization.
