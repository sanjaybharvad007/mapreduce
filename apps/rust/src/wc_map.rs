//! Word count, map, in Rust. A word is a run of ASCII letters and digits, lower-cased.
use std::io::{self, BufWriter, Read, Write};

fn main() -> io::Result<()> {
    let mut input = Vec::new();
    io::stdin().lock().read_to_end(&mut input)?;
    let mut out = BufWriter::new(io::stdout().lock());
    for word in input.split(|b| !b.is_ascii_alphanumeric()).filter(|w| !w.is_empty()) {
        out.write_all(&word.to_ascii_lowercase())?;
        out.write_all(b"\t1\n")?;
    }
    out.flush()
}
