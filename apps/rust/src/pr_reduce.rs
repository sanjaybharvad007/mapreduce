//! PageRank, reduce, in Rust: see apps/python/pr_reduce.py.
use std::io::{self, BufRead, BufWriter, Write};

fn flush(out: &mut impl Write, node: &str, partial: f64, targets: &str, rank: &str) -> io::Result<()> {
    if node == "!dangling" {
        writeln!(out, "!dangling\t{partial:?}\t")
    } else {
        writeln!(out, "{node}\t{partial:?}\t{targets}\t{rank}")
    }
}

fn main() -> io::Result<()> {
    let mut out = BufWriter::new(io::stdout().lock());
    let mut current: Option<String> = None;
    let (mut partial, mut targets, mut rank) = (0.0f64, String::new(), String::new());
    for line in io::stdin().lock().lines() {
        let line = line?;
        let (node, value) = line.split_once('\t').unwrap_or((&line, ""));
        if current.as_deref() != Some(node) {
            if let Some(done) = current.take() {
                flush(&mut out, &done, partial, &targets, &rank)?;
            }
            current = Some(node.to_string());
            partial = 0.0;
            targets.clear();
            rank.clear();
        }
        match value.as_bytes().first() {
            Some(b'C') => partial += value[1..].parse::<f64>().unwrap_or(0.0),
            Some(b'L') => targets = value[1..].to_string(),
            _ => rank = value.get(1..).unwrap_or("").to_string(),
        }
    }
    if let Some(done) = current {
        flush(&mut out, &done, partial, &targets, &rank)?;
    }
    out.flush()
}
