# RAGNATELA Apache-2.0 Release Status

Apache-2.0 is the expressly authorized project license for original material Valentino De Vivo has authority to license. The complete official January 2004 English text is present as root `LICENSE` and is byte-identical to the text verified in Phase 7B-11. Package metadata uses the SPDX expression `Apache-2.0` and includes the license file in distributions.

The executed declaration includes a knowledge-qualified statement that no relevant patent restrictions are known. That supports application of Apache-2.0 to licensable contributions within the reviewed scope; it is not independent patent clearance. No concrete patent conflict was identified.

The resolved optional/runtime-development dependency set is compatible with a future Apache-2.0 project release: Textual, Rich, DuckDB, markdown-it-py, mdit-py-plugins, mdurl and pytest use MIT-family terms; Colorama uses BSD-3-Clause; Pygments BSD-2-Clause; Packaging Apache-2.0 or BSD-2-Clause; PyArrow Apache-2.0; typing-extensions PSF-2.0. These packages are installation dependencies and are not vendored. Installed upstream license files were inspected where metadata lacked an SPDX expression. Re-audit is required if any dependency is bundled.

Federal Reserve H.10/H.15 facts are not claimed as exclusively owned and are not relicensed; their Board attribution is preserved in a dedicated document. No upstream NOTICE file or bundled dependency imposes a NOTICE carry-forward obligation, so a root NOTICE is not required for this release. Dependency licenses remain separately applicable.

The remaining release procedure is to rebuild and inspect wheel/sdist, validate the exact staged index, calculate the new manifest and tree hashes, and obtain owner approval bound to those new hashes. The earlier approval for the unlicensed tree does not authorize the changed tree.

Current classification: `PROJECT_LICENSE_AUTHORIZED`; public commit/push remains pending exact final-candidate approval.
