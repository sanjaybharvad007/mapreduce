//! PageRank, map, in Rust: the same computation as apps/python/pr_map.py, for timing comparisons.
//! Ranks are written with Rust's shortest round-trip formatting, which parses back to the same f64 as
//! Python's repr, but the text can differ (1e-5 against 1e-05), so its output is compared by value.
use std::env;
use std::io::{self, BufRead, BufWriter, Write};

fn main() -> io::Result<()> {
    let nodes: f64 = env::var("MR_NODES").expect("MR_NODES").parse().expect("a number");
    let damping: f64 = env::var("MR_DAMPING").expect("MR_DAMPING").parse().expect("a number");
    let dangling: f64 = env::var("MR_DANGLING").ok().and_then(|v| v.parse().ok()).unwrap_or(0.0);
    let first = env::var("MR_FIRST").as_deref() == Ok("1");
    let mut out = BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line?;
        let mut fields = line.split('\t');
        let (node, partial, targets) = (fields.next().unwrap_or(""), fields.next().unwrap_or("0"), fields.next().unwrap_or(""));
        if node == "!dangling" {
            continue;
        }
        let rank = if first { 1.0 / nodes } else { (1.0 - damping) / nodes + damping * (partial.parse::<f64>().unwrap_or(0.0) + dangling / nodes) };
        writeln!(out, "{node}\tL{targets}\n{node}\tR{rank:?}")?;
        if targets.is_empty() {
            writeln!(out, "!dangling\tC{rank:?}")?;
        } else {
            let share = rank / targets.split(',').count() as f64;
            for target in targets.split(',') {
                writeln!(out, "{target}\tC{share:?}")?;
            }
        }
    }
    out.flush()
}
