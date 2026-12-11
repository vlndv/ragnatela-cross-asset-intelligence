# Shutdown ordering audit

V6 registered general service closure before entering the ownership context.
ExitStack unwinds in reverse registration order, so normal shutdown released
SQLite before the general transport closes. The deterministic recorder
reproduced this on the V6 path before comparison with V7.

V7 stops the scheduling loop, seals GET admission and closes both transports.
Every in-flight attempt is synchronous and has settled or thrown by this point.
Its terminal journal record is already persisted where possible. A failed close
still attempts the other close and does not produce a graceful STOPPED.

Next, under a fenced SQLite transaction, V7 writes the no-resume marker and
the operational-final record. It records the normal lifecycle states through
STOPPED and writes the terminal checkpoint while fenced. The supervisor and
collector store exit before the current generation is released. There are no
collector-owned writes after that release. A read-only verification and
independent result/manifest assembly can follow.

The post-release manifest hashes the pre-release operational snapshot and
immutable private evidence rather than the mutable SQLite file. This avoids
claiming that the old owner can stabilize or attest the bytes of a successor's
database. The final result records the generation released by this runner,
separately from what the later read-only check observes.

SQLite still validates owner token and generation in write transactions.
Release compares the token, owner and generation before updating authoritative
state or touching the lease mirror. Loss of ownership is recorded in a unique
private incident file, when possible, without writing the successor's SQLite
data or an authoritative STOPPED checkpoint.
