# RAGNATELA R5.1 Executive Report

R5.1 confirmed that R3 and R5 used the same process-environment configuration names. R3 retained
evidence of successful use of the owner's practice token; R5.1 found no token or enable flag in
process, user or machine environment scope, and no credential in the exact RAGNATELA Credential
Manager target. The confirmed classification is `CONFIGURATION_NOT_PRESENT`. Whether R3's value was
limited to its original shell is plausible but not retained as proof.

R5.1 adds a fail-closed `provider-check --provider oanda --read-only` command and explicit
RAGNATELA-only sources: process environment or `RAGNATELA/OANDA/PRACTICE` in Windows Credential
Manager. The latter is never searched implicitly. The command exposes presence, source type,
practice environment, authentication, two instrument entitlements, endpoint qualification, error
class and UTC time—never secret material.

Both allowed sources reported credential present NO. Consequently no authenticated request,
collector, database, lease or live evidence was created. Authentication and XAUUSD/XAGUSD
entitlements are NOT_TESTED. `OANDA_CREDENTIAL_CONFIGURATION_BLOCKED`,
`OANDA_PROVIDER_QUALIFICATION_BLOCKED` and `FOUR_HOUR_TEST_NOT_COMPLETED` are the only defensible
classifications.

Engineering remains green: 271 tests on Python 3.11.16 and 3.14.6; 74/74 numerical fingerprints;
Ruff, compileall, wheel/sdist, Twine and clean-wheel import pass. R5 recovery, Market Memory, graph
and read-only API qualifications remain preserved but are not misrepresented as new R5.1 live
evidence.

No secret was copied/disclosed, no broker/account endpoint was accessed, no paid service was used,
and no protected project, Task Scheduler, service account, 24-hour soak or production system was
modified.
