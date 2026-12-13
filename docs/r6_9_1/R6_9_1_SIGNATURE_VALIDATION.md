# Signed-consent validation

The ordinary focused suite exercises a complete canonical synthetic consent payload signed with an ephemeral Windows CNG RSA-PSS key, successful verification against the fixture pin, a substituted pin and a modified signed timestamp. The fixture signs in process and exports only public parameters and one synthetic signature. Historical R6.9 tests also cover malformed signatures, absent pin, versions, candidate and resource binding, freshness, attempt exhaustion and the atomic consumed-run marker.

Workload binding remains exact. R6.9 policy permits approval age under 900 seconds, permits at most two seconds of future skew and allocates three attempt slots. Forward key replacement is rejected against the independently supplied pin. No actual revocation or operational replacement event was performed.
