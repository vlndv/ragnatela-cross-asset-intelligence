# R5.1 Terminal Live Validation

The actual Textual application was launched against Candidate-03 while the collector ran, navigated
through all eight screens and closed normally with exit code 0. The collector PID, heartbeat and
lease remained active after closure.

In addition, 48 scheduled read-only samples exercised all eight screen projections (384 projection
reads) across normal collection, adapter recovery, process recovery and backup. Every sample found
genuine XAUUSD and XAGUSD observations; zero screen read failed. No synthetic value was presented as
live data.
