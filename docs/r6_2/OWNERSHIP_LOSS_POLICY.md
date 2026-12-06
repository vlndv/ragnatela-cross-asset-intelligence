# Ownership Loss Policy

Ownership loss is security-relevant and terminal for the affected collector instance.

- Stop admitting provider observations and analytical processing.
- Allow the persistence fence to reject every subsequent mutation.
- Request controlled process shutdown without reacquiring.
- Do not write `STOPPED`, advance cursors, complete events, or overwrite service state.
- Do not release or delete a successor's lease mirror.
- Write a sanitized incident record only to the configured private evidence channel when available.
- Preserve the last confirmed checkpoint and return a non-success classification.

Legitimate recovery always creates a new token and generation. The prior process can never inherit that generation.
