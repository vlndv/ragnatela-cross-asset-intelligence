# V7 security and package audit

The validated code retains the existing application networking dependency
boundary. Only the receipt-gated, exact OANDA practice HTTPS routes are
permitted. The connection guard rejects tunneling and requires hostname and
certificate verification. V7 prevents an unresolved run from loading
credentials on restart. The actual practice credential was neither queried
nor read. Credential checks used synthetic fixtures and no live request was
made.

Ruff lint and formatting passed on all seven changed code/test paths.
The unchanged observatory_contracts.py baseline still reports I001, UP017
and TRY004. They were not fixed or represented as new regressions.
Bandit reported zero medium/high findings on changed production paths and
zero high findings across production source. No source secret hits were
returned on the changed paths. The public evidence bundle contains synthetic
outcomes and identity digests, not private receipts, raw traffic or restricted
market data. The approval draft is intentionally non-authorizing.

The offline advisory replay covered 14 installed external versions on each
interpreter using the Dec 7 2026 16:59:16 UTC cached PyPI records. There were
no missing cache records or active advisories in that snapshot. This is not a
fresh online advisory claim. The installed distribution declares no mandatory
third-party runtime dependencies.

The candidate wheel and source archive were built offline and checked with
strict Twine. The archive verification and installed-wheel evidence are
recorded in the [full validation report](R6_5_5_FULL_REGRESSION_RESULTS.md).
Installed import and harmless help from both entry points do not establish
ordinary-session host preflight.
