# Federal Reserve H.15 Qualification

Official source: Board Data Download Program H.15, package `bf17364827e38702b42a58cf8eaa3f78`.

Qualified series: `RIFLGFCY02_N.B` (two-year nominal Treasury constant-maturity yield) and `RIFLGFCY10_N.B` (ten-year nominal Treasury constant-maturity yield), both percent per year. The request returned 18 non-missing values for each series. `ND` remains missing.

These are delayed official daily observations, not tick yields. R3 computes only D1-to-D1 relationships and the ten-year-minus-two-year spread in percentage points. It does not correlate them with M5 gold as though simultaneous.

The selected H.15 DDP package contains no qualified ten-year real-yield series. `US10Y_REAL` therefore remains `SOURCE_UNAVAILABLE` in R3.
