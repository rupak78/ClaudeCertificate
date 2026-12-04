"""Thresholds for matching and routing live in config.json, not in code.

Override the file with the TRIAGE_CONFIG environment variable.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CONFIG = Path(__file__).resolve().parent / "config.json"


@dataclass(frozen=True)
class Config:
    window_days: int = 180
    min_similarity: float = 0.6
    min_match_count: int = 5
    false_positive_rate_threshold: float = 0.5
    high_severities: tuple[str, ...] = ("high", "critical")
    known_severities: tuple[str, ...] = ("low", "medium", "high", "critical")

    def __post_init__(self) -> None:
        if self.window_days <= 0:
            raise ValueError("window_days must be positive")
        if not 0 <= self.min_similarity <= 1:
            raise ValueError("min_similarity must be between 0 and 1")
        if self.min_match_count < 1:
            raise ValueError("min_match_count must be at least 1")
        if not 0 <= self.false_positive_rate_threshold <= 1:
            raise ValueError("false_positive_rate_threshold must be between 0 and 1")


def load_config(path: str | os.PathLike | None = None) -> Config:
    path = Path(path or os.environ.get("TRIAGE_CONFIG") or DEFAULT_CONFIG)
    raw = json.loads(path.read_text())
    unknown = set(raw) - set(Config.__dataclass_fields__)
    if unknown:
        raise ValueError(f"Unknown config keys in {path}: {sorted(unknown)}")
    for key in ("high_severities", "known_severities"):
        if key in raw:
            raw[key] = tuple(str(v).lower() for v in raw[key])
    return Config(**raw)
