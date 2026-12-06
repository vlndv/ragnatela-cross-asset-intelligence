# API and Terminal Safety

The existing loopback WSGI API remains bearer-authenticated and GET-only. Protected GET, missing-token 401 and POST 405 behavior passed the R6 regression. No ownership or write route was added.

All eight terminal screens passed. API and terminal open `READ_ONLY_READER` connections and cannot acquire, renew or release ownership. Reader probes compare stable owner ID, token hash, generation and authority rather than the naturally changing heartbeat timestamp. Terminal close remains independent of collector lifecycle.
