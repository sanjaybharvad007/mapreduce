"""Synthetic inputs. Everything is generated from a seed, so tests and experiments repeat exactly."""
from __future__ import annotations

from pathlib import Path

import numpy as np

SYLLABLES = ["ka", "to", "mi", "ra", "ne", "su", "lo", "vi", "da", "po", "en", "ur", "is", "ta", "ol", "ek", "an", "ir", "ob", "ys"]


def vocabulary(size: int, rng: np.random.Generator) -> list[str]:
    words = set()
    while len(words) < size:
        words.add("".join(rng.choice(SYLLABLES, rng.integers(1, 5))))
    return sorted(words)


def text_lines(lines: int, seed: int = 0, vocabulary_size: int = 5000, zipf: float = 1.1, words_per_line: int = 12) -> list[str]:
    """Lines of words whose frequencies follow a Zipf law, as in natural text: a few words very often, most rarely."""
    rng = np.random.default_rng(seed)
    words = np.array(vocabulary(vocabulary_size, rng))
    weights = 1.0 / np.arange(1, vocabulary_size + 1) ** zipf
    picks = rng.choice(vocabulary_size, size=(lines, words_per_line), p=weights / weights.sum())
    punctuation = np.array([" ", " ", " ", ", ", ". ", "; ", " - "])
    out = []
    for row in picks:
        marks = punctuation[rng.integers(0, len(punctuation), len(row))]
        line = "".join(w.capitalize() if rng.random() < 0.1 else w for pair in zip(words[row], marks) for w in pair)
        out.append(line.strip())
    return out


def write_splits(directory: Path | str, lines: list[str], splits: int, prefix: str = "split") -> list[str]:
    """Write the lines into `splits` files of about equal size; returns their paths. One map task per file."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    per = -(-len(lines) // splits)
    for i in range(splits):
        path = directory / f"{prefix}-{i:04d}.txt"
        chunk = lines[i * per:(i + 1) * per]
        path.write_text("".join(line + "\n" for line in chunk))
        paths.append(str(path))
    return paths


def documents(count: int, seed: int = 0, lines_per_document: int = 4) -> list[str]:
    """`document<TAB>text` lines for the inverted index."""
    lines = text_lines(count * lines_per_document, seed, vocabulary_size=2000)
    return [f"doc{d:05d}\t" + " ".join(lines[d * lines_per_document:(d + 1) * lines_per_document]) for d in range(count)]


def sort_records(count: int, seed: int = 0, skew: float = 0.0) -> list[str]:
    """`key<TAB>payload` lines with ten-character keys. With skew > 0 the keys crowd towards the start of the alphabet."""
    rng = np.random.default_rng(seed)
    letters = np.array(list("abcdefghijklmnopqrstuvwxyz"))
    if skew > 0:
        weights = np.exp(-skew * np.arange(26))
        first = rng.choice(26, size=count, p=weights / weights.sum())
    else:
        first = rng.integers(0, 26, count)
    rest = rng.integers(0, 26, (count, 9))
    return ["".join(letters[[f, *r]]) + f"\tpayload-{i:08d}" for i, (f, r) in enumerate(zip(first, rest))]


def web_graph(nodes: int, seed: int = 0, mean_links: float = 8.0, dangling: float = 0.05) -> dict[int, list[int]]:
    """A directed graph in which popular pages attract more links (preferential attachment), with some pages
    that link nowhere. Returns node -> sorted list of distinct targets."""
    rng = np.random.default_rng(seed)
    targets: list[int] = [0]             # a node appears once per incoming link, plus once for existing
    graph: dict[int, list[int]] = {0: []}
    for node in range(1, nodes):
        if rng.random() < dangling:
            graph[node] = []
        else:
            count = max(1, int(rng.poisson(mean_links)))
            pool = np.array(targets)
            picks = set(int(x) for x in pool[rng.integers(0, len(pool), count)])
            picks |= set(int(x) for x in rng.integers(0, node, max(1, count // 4)))     # some links to anywhere
            picks.discard(node)
            graph[node] = sorted(picks)
        targets.append(node)
        targets.extend(graph[node])
    return graph
