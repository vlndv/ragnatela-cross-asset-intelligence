# Owner public-key trust

**`OWNER_PUBLIC_KEY_TRUST_PENDING`**. No owner public key or independently confirmed fingerprint was available. There is no actual trust pin, no operational trust record and no permanent owner signing key generated for this work.

The supported verifier is Windows CNG RSA-PSS with SHA-256, a 2,048-, 3,072- or 4,096-bit RSA modulus and exponent 65537. `owner_key_fingerprint` checks canonical Base64 public parameters and hashes their canonical JSON serialization. The actual consent verifier takes a separately configured expected fingerprint and checks both the presented public key and the signed receipt's fingerprint against it.

1. The owner selects an existing owner-controlled signing identity and exports **public** RSA modulus and exponent as Base64 fields `modulus` and `exponent`.
2. The owner calculates the same fingerprint in a separately controlled environment on the selected public key and communicates the expected SHA-256 using an independent trusted channel.
3. The operator computes `owner_key_fingerprint` from the supplied public key and compares all 64 hex digits. A mismatch leaves trust pending.
4. A follow-up qualification must provision the independently confirmed digest as a protected policy input outside the mutable receipt, re-read it, and prove that replacing the public-key file cannot replace the trusted digest. Key rotation and revocation require a separate owner decision.

No private key material should be supplied for this procedure. The tests exercised an ephemeral synthetic key and an independently computed test pin. A production pin storage and rotation ceremony remain open.
