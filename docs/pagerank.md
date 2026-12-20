# PageRank as MapReduce jobs

PageRank is the power iteration

    r'(v) = (1 - d)/N + d * ( sum over pages u linking to v of r(u)/outdegree(u) + D/N )

where `d` is the damping factor (0.85 here), `N` the number of pages and `D` the total rank of
*dangling* pages, those with no links, whose rank is spread over everybody.
