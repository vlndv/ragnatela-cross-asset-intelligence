# GET budget accounting

The limit remains 480, derived from 30 blocks × two arms × two instruments ×
at most four attempts per collection. The journal reserves one slot before the
transport is entered. Admission 481 is rejected before a connection, write or
extra reservation. A definite non-send releases the provisional slot. A full
local write and every unresolved or indeterminate reservation consume a slot.

Every append is flushed and synced. Local write completion is recorded before
response handling. A 503, a later response timeout, an owner stop after a
fully recorded write, or parsing failure does not decrease charges. No
transport-level request is silently replayed. An ordinary determinate
collection retry gets a new reservation and is subject to the original window.

The anchored prefix in each checkpoint must be present on recovery. Extra
records can only extend an intact prefix and must obey the legal transition
sequence. The original boot marker and monotonic start/cutoff are retained.
No uncertain suffix can be used to resume, restore empty accounting or replay
an arm. A missing, damaged or mismatched journal fails closed. A process crash
is covered by the durable protocol. The design does not claim resistance to
arbitrary same-user tampering or physical storage failure.
