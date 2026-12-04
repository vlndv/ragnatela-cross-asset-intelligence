# R5.1 Final Engineering Validation

| Check | Result |
|---|---|
| Parent commit/tree | exact: `c9d6a328c655c2126f7f18c21f0ea6a17395c51a` / `ddc65ddee8922500078fa41767d771ec9bc4a851` |
| Protected main | unchanged: `5f99c50ea4ccb639dcd0c6699db9aec3cb91c9d7` |
| Frozen credential candidate/tree | `ee9cb10f4d229a7063e98fe73147acdfa7275611` / `a9f95fa659cf9e81b67a3e69cff94da49f2619bb` |
| Focused credential/provider tests | 19 passed |
| Python 3.11.16 full suite | 271 passed in 38.15 s |
| Python 3.14.6 full suite | 271 passed in 38.85 s |
| R3-R10/R12 fingerprints | 74 passed in 22.35 s |
| Changed-path Ruff / compileall | pass / pass |
| Package | `1.4.1.dev0` wheel and sdist built |
| Twine / clean-wheel import | pass / pass |
| Wheel SHA-256 | `b5c8903c3e39411ae352c5202d5860ed23d4ffadc2ba508ef021a65e9b1cfc3c` |
| Sdist SHA-256 | `08960cd76a4cf2e8a5ffbb95b768036a45072201023b5e55b4c056fc6cd914d0` |
| Credential source diagnostics | process absent; exact Credential Manager target absent |
| Authenticated network / endurance | not executed; prerequisite blocked |
| Broker mutation / paid service | none / none |

The R5 baseline of 262 tests is preserved and extended by nine R5.1 tests. No numerical module or
analytical threshold changed.
