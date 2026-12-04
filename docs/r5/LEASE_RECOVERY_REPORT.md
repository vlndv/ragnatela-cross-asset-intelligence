# Lease Recovery Report

Status: `LEASE_RECOVERY_PASS`.

Forced termination left the verified lease. A restart before the two-second synthetic stale interval
failed with `ActiveLeaseError`. No lease was manually deleted. After expiry, the old lease was
archived and one new process acquired ownership. Graceful stop removed the active lease. The
production default remains 120 seconds; the shortened interval was confined to the synthetic test.
