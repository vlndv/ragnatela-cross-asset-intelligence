# R6 Market Memory Continuity

Classification: `MARKET_MEMORY_ENGINEERING_PASS`.

R5.1's certified state was never opened for mutation; the R6 smoke used a new isolated state root.
All 151 smoke records retained provider/canonical identities, price basis, source/first-available/
receipt timestamps, timeframe, units, completion/quality flags and fingerprints. OANDA midpoint was
retained as non-executable with bid/ask context; official daily data remained delayed and
asynchronous. No synthetic fixture entered the authentic ledger.

SQLite integrity was `ok`, single writer and read-only readers held, zero duplicates persisted, the
closed market gap remained explicit, cursors survived backup, and no history was deleted or
overwritten. Correction/revision behavior remains append-only and all certified temporal rules are
unchanged.
