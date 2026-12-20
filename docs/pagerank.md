# PageRank as MapReduce jobs

PageRank is the power iteration

    r'(v) = (1 - d)/N + d * ( sum over pages u linking to v of r(u)/outdegree(u) + D/N )

where `d` is the damping factor (0.85 here), `N` the number of pages and `D` the total rank of
*dangling* pages, those with no links, whose rank is spread over everybody.

## One job per step

A line of the data is `node<TAB>partial<TAB>targets<TAB>rank`.

**Map**, for each page: compute its rank from `partial` (the sum of what it was sent last time) and
last step's `D`; emit its link list under its own key, its rank divided by its out-degree to every
target, and, if it has no links, its rank under the key `!dangling`.

**Reduce**, for each page: add up the contributions, carry the link list through, write the next line.
The key `!dangling` reduces to the single number `D`.

The awkward part is `D`: a page's new rank needs the dangling mass of the *same* step, which no reduce
task can know while it runs. The usual fixes are a second job per step, or a side channel. Here the
correction is postponed instead: reduce writes only the partial sums, and the *next* map step finishes
the formula, taking `D` from an environment variable that the driver read out of the previous output.
One job per step, no second pass, and the first job is marked so that it starts from `1/N`.

The link structure travels through every shuffle, which is the well-known waste of this formulation:
finding 7 in the README puts a number on it.

## Why the ranks are equal, not just close

A reduce task adds floating-point numbers, and floating-point addition depends on order. Because the
framework sorts values as well as keys, every run adds the same numbers in the same order whichever
map task finished first, so a run with crashed workers gives the same bits as a run without. The
comparison with NumPy is different: NumPy adds in another order, and the largest difference measured
after 20 steps on 20,000 pages was 1.7e-16.
