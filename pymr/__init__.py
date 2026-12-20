"""The Python side of the MapReduce project.

reference   the whole job in one process, with no scheduling at all: what a cluster run must reproduce
cluster     start a coordinator and workers, inject faults, collect the summary and the event log
jobs        the job descriptions used by tests and experiments
data        synthetic text, documents, sort records and web graphs
pagerank    PageRank as a chain of jobs, and the same computation in NumPy
analysis    the DuckDB queries over an event log
"""
