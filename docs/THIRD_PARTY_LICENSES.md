# Third-party licenses and source facts

RAGNATELA's core package declares no mandatory third-party runtime dependency.
The project license does not replace the licenses of independently distributed
dependencies or source facts.

## Optional and development dependencies

The reviewed dependency set is installed separately and is not vendored in this
repository:

| Component | Use | Reviewed license |
| --- | --- | --- |
| Textual | optional terminal dashboard | MIT |
| Rich | optional terminal rendering | MIT |
| DuckDB | optional research queries | MIT |
| PyArrow | optional Parquet export | Apache-2.0 |
| pytest | tests | MIT |
| setuptools | build backend | MIT |
| markdown-it-py, mdit-py-plugins, mdurl | Textual/Rich transitive dependencies | MIT |
| Colorama | transitive terminal support | BSD-3-Clause |
| Pygments | transitive syntax rendering | BSD-2-Clause |
| Packaging | build/test transitive dependency | Apache-2.0 OR BSD-2-Clause |
| typing-extensions | transitive typing support | PSF-2.0 |

Their upstream license terms apply when those packages are installed or
redistributed. Re-audit is required before vendoring or bundling any dependency.

## Federal Reserve Board source facts

Two minimal historical test fixtures reproduce factual values from Board of
Governors H.10 and H.15 releases. The Board's website reuse statement says Board
information is public domain unless otherwise indicated and requests citation.
The facts are therefore not relicensed under Apache-2.0. Source links, dates and
the non-endorsement statement appear in `FEDERAL_RESERVE_ATTRIBUTION.md`.

No Board seal, logo, page formatting or third-party material hosted on a Board
page is included.
