"""Load and validate config.yaml."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

CATEGORIES = ("cash_flow_forecasting", "pricing", "financing")


@dataclass
class ClaudeSettings:
    model: str = "claude-opus-5-5"
    effort: str = "low"
    max_tokens: int = 4000
    mode: str = "batch"
    max_items_per_run: int = 2500


@dataclass
class Config:
    subreddits: dict[str, list[str]]
    keywords: dict[str, list[str]]
    lookback_days: int = 7
    max_posts_per_subreddit: int = 300
    fetch_comments: bool = True
    max_posts_with_comments_per_subreddit: int = 40
    max_comments_per_post: int = 15
    min_comment_words: int = 25
    claude: ClaudeSettings = field(default_factory=ClaudeSettings)
    database: str = "data/problem_finder.sqlite"
    digest_dir: str = "digests"
    digest_top_n: int = 8
    min_fit_for_digest: int = 2
    base_dir: Path = Path(".")

    def path(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else self.base_dir / p

    def subreddit_group(self, name: str) -> str:
        for group, names in self.subreddits.items():
            if name.lower() in (n.lower() for n in names):
                return group
        return "other"


def load_config(path: str | Path) -> Config:
    path = Path(path)
    raw = yaml.safe_load(path.read_text()) or {}

    unknown = set(raw.get("keywords", {})) - set(CATEGORIES)
    if unknown:
        raise ValueError(
            f"Unknown keyword categories {sorted(unknown)}; expected {CATEGORIES}"
        )
    claude_raw = raw.pop("claude", {}) or {}
    claude = ClaudeSettings(**claude_raw)
    if claude.mode not in ("batch", "direct"):
        raise ValueError("claude.mode must be 'batch' or 'direct'")

    known = set(Config.__dataclass_fields__) - {"claude", "base_dir"}
    extra = set(raw) - known
    if extra:
        raise ValueError(f"Unknown config keys: {sorted(extra)}")
    return Config(**raw, claude=claude, base_dir=path.parent.resolve())
