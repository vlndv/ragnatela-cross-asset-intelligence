# Parquet and DuckDB Validation

The optional storage extra exported and queried five partitions:

| Instrument | Rows | SHA-256 |
|---|---:|---|
| XAUUSD | 48 | `37bd74e324ed6fc94d1087fa1bcc3bdf9297acac05af6f121addf1b19fd9b6be` |
| XAGUSD | 48 | `e295a8337c6a1d38bc1d70638c3f3aca6374195ffeb0780257d7ed85d81617a0` |
| US02Y | 18 | `7f0bd823d847685f8ddfddc7f16eef1e43529e4270697f89e2eacf235b10911f` |
| US10Y | 18 | `88e36c633f475d4e008480305b405ac8205a77f34a47961d45d0db84b19dcd55` |
| USD_INDEX_PROXY_FED_BROAD | 18 | `5c85d1c43bcbbf6e20d311c522cbae9319a7ec735709da0a1558f84b411508ff` |

DuckDB returned the same counts. PyArrow and DuckDB remain optional; SQLite alone supports collection. The generated partitions contain licensed/provider data and remain outside Git.
