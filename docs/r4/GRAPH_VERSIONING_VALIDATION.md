# Graph Versioning Validation

The existing append-only graph test records a relationship, later records a relationship with a new value and algorithm version, and confirms that the later snapshot contains more edges without deleting the first. R4 retains this behavior and adds evidence metadata.

Schema migration preserved the eight R3 edges. Live R4 processing appended five more; final private state contains 13. No update or delete statement exists in the graph append path.
