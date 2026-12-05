# R6 Preservation Report

The local/remote R5.1 parent was independently verified at
`d08e4e404507b1aa54df79fa65823da50ec9cd1c`, tree
`af63de165a22b170f9fdc251dc6ba39a339f3abb`; remote main was
`5f99c50ea4ccb639dcd0c6699db9aec3cb91c9d7`. The initial worktree was clean.

None of the sixteen certified modules (`contracts`, `acquisition`, `providers`, `alignment`, `board`,
`local_data`, `hypotheses`, `driver_registry`, `features`, `association`, `relationship`,
`transmission`, `regimes`, `market_state`, `replay`, and their public certification boundary) was
modified. The exact R3-R10/R12 suite passed 74/74. Full regression passed 282/282 on Python 3.11.16
and 282/282 on Python 3.14.6 after adding R6 tests; the parent baseline independently passed 275/275
on Python 3.11.16 before changes.

R5.1 Market Memory, graph and evidence were read-only. R6 used isolated ignored roots. Read-only
status checks found pre-existing owner changes in protected repositories; R6 wrote none of them.
PLEROMA-XAU evidence still classifies V4 owner-suspended/entry-locked and C04 inactive. No protected
process or broker infrastructure was invoked.
