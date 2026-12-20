# Design

This is the system of Dean and Ghemawat's MapReduce paper (OSDI 2004), built small enough to read in an
afternoon and tested hard enough to trust. This page says what each part does and why.

## The contract with an application

An application is two commands (and optionally a third):

| Command | Reads on standard input | Writes on standard output |
|---|---|---|
| map | one input split, as is | `key<TAB>value` lines, any number, any order |
| reduce | all records of one partition, sorted by key and then by value | output lines, as is |
| combine (optional) | the records one map task produced for one partition, sorted | `key<TAB>value` lines |

Commands rather than functions for one reason: the framework is in Go and the applications in this
repository are in Python, C++, Rust, Java and TypeScript. The price is a process start per task, which
finding 6 in the README measures.

A command must be **deterministic**: the same input must give the same bytes. Everything the framework
promises about failures rests on that, exactly as in the paper (section 3.3). A combiner must also be
safe to apply zero or more times, which in practice means the reduce function is associative and
commutative, as addition is.
