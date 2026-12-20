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
