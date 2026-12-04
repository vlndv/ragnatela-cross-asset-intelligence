# R5.1 Preservation Report

- Parent commit/tree and protected main remained unchanged.
- Candidate-03 was restored through SQLite backup from the preserved Candidate-02 post-failure
  state; its source was not overwritten.
- Existing observations increased append-only from 222 to 369; relationships and graph edges from
  54 to 161; graph orphan references and relationships without source provenance remained zero.
- The pre-run historical snapshot reproduced exactly after all new data and restarts.
- Certified analytical modules were not edited; 74/74 R3-R10/R12 tests passed.
- PLEROMA-XAU and every other protected trading project were untouched.
- No broker mutation, paid service, startup installation, production merge or 24-hour soak occurred.
