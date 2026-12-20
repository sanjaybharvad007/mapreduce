//! Word count, reduce and combine, in Rust.
use std::io::{self, BufRead, BufWriter, Write};

fn main() -> io::Result<()> {
    let mut out = BufWriter::new(io::stdout().lock());
    let mut current: Option<Vec<u8>> = None;
    let mut total: u64 = 0;
    for line in io::stdin().lock().split(b'\n') {
        let line = line?;
        let tab = line.iter().position(|&b| b == b'\t').unwrap_or(line.len());
        let (key, value) = (&line[..tab], line.get(tab + 1..).unwrap_or(b""));
        if current.as_deref() != Some(key) {
            if let Some(done) = current.take() {
                out.write_all(&done)?;
                writeln!(out, "\t{total}")?;
            }
            current = Some(key.to_vec());
            total = 0;
        }
        total += std::str::from_utf8(value).ok().and_then(|v| v.parse::<u64>().ok()).unwrap_or(0);
    }
    if let Some(done) = current {
        out.write_all(&done)?;
        writeln!(out, "\t{total}")?;
    }
    out.flush()
}
