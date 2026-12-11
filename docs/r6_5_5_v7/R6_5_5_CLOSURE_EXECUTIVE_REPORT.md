# RAGNATELA R6.5.5 engineering closure

**R6_5_5_DEADLINE_CLOSURE_ENGINEERING_PASS** for the frozen V7
application-level contract. The candidate is not live authorized or
production qualified. Actual ordinary Windows host preflight remains unrun.

V5 could admit a GET before cutoff and send after a delayed TLS setup. V6
guarded the write boundary but still generally closed transports after
releasing SQLite ownership. V7 prevents setup-crossing GETs and stops new
admission, retries, TLS writes and raw response reads when their guards
observe the cutoff. It classifies a potentially late or partial write as
uncertain, charges it, and stops without replay. A physical-egress guarantee
was neither adopted nor proven.

The test recorder observed both V7 transports close before fenced final
evidence and STOPPED, then ownership release. It observed no post-release
collector commits, and a stale owner could not release its successor.

Python 3.11.16 and 3.14.9 each passed 594 tests with one established opt-in
SQLite test skipped in the default suite and passed separately. Numerical
certification remained 74/74 on both. Packaging, installed-wheel checks and
the scoped security checks passed. Advisory results use a dated local cache.

Executable: 25672118885c224f22144c8c7e3dcace4d73d7d3.
Tree: fa70a3853b487e9fe6c75b1c2ea3c719c9822f23.
Protocol fingerprint: 6737f9224ad1b10a5043ce10263aa1d251922fae3c14ad1a4df43545300e3f4d.
Proposed run: R6-5-5-V7-LIVE-AB-PROPOSED-001. The approval draft remains
PENDING_OWNER_DECISION with no timestamp. No OANDA credentials were read,
no collectors were started, and no live GETs were sent.

The next owner action, only if electing to run the comparison, is a separate
explicit approval for this exact candidate, protocol, run and roots with a
fresh UTC timestamp, followed by complete preflight in the intended ordinary
Windows session. V5 and V6 approvals or drafts cannot authorize V7.
