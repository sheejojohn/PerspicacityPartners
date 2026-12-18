"""Fetch posts and comments from Reddit through the official API (PRAW).

Read-only, application-only OAuth: no Reddit username or password is used.
PRAW respects Reddit's rate-limit headers itself, sleeping when needed.

Author names are never read into the Item, so they cannot be stored.
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Iterator

log = logging.getLogger(__name__)


@dataclass
class Item:
    id: str              # Reddit fullname: t3_xxx (post) or t1_xxx (comment)
    kind: str            # "post" | "comment"
    subreddit: str
    permalink: str
    created_utc: float
    title: str           # post title (for comments: title of the parent post)
    body: str            # post selftext or comment body
    score: int = 0
    num_comments: int = 0

    @property
    def text(self) -> str:
        return f"{self.title}\n\n{self.body}".strip()


class RedditSource:
    def __init__(self, cfg):
        import praw  # imported lazily so offline tests do not need credentials

        missing = [v for v in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USER_AGENT")
                   if not os.environ.get(v)]
        if missing:
            raise SystemExit(
                f"Missing environment variables: {', '.join(missing)}. See README.md -> Reddit access."
            )
        self.reddit = praw.Reddit(
            client_id=os.environ["REDDIT_CLIENT_ID"],
            client_secret=os.environ["REDDIT_CLIENT_SECRET"],
            user_agent=os.environ["REDDIT_USER_AGENT"],
        )
        self.reddit.read_only = True
        self.cfg = cfg

    def fetch(self) -> Iterator[Item]:
        import prawcore

        cutoff = time.time() - self.cfg.lookback_days * 86400
        for group, names in self.cfg.subreddits.items():
            for name in names:
                try:
                    yield from self._fetch_subreddit(name, cutoff)
                except (prawcore.exceptions.NotFound, prawcore.exceptions.Redirect,
                        prawcore.exceptions.Forbidden) as e:
                    log.warning("Skipping r/%s (%s): missing, private or banned", name, type(e).__name__)

    def _fetch_subreddit(self, name: str, cutoff: float) -> Iterator[Item]:
        sub = self.reddit.subreddit(name)
        posts = []
        for s in sub.new(limit=self.cfg.max_posts_per_subreddit):
            if s.created_utc < cutoff:
                break
            if getattr(s, "stickied", False):
                continue
            item = Item(
                id=s.name, kind="post", subreddit=str(s.subreddit),
                permalink="https://www.reddit.com" + s.permalink,
                created_utc=s.created_utc, title=s.title or "", body=s.selftext or "",
                score=s.score, num_comments=s.num_comments,
            )
            posts.append((s, item))
            yield item
        log.info("r/%s: %d posts in window", name, len(posts))

        if not self.cfg.fetch_comments:
            return
        busiest = sorted(posts, key=lambda p: p[1].num_comments, reverse=True)
        for s, post in busiest[: self.cfg.max_posts_with_comments_per_subreddit]:
            if post.num_comments == 0:
                break
            s.comment_sort = "top"
            s.comments.replace_more(limit=0)
            taken = 0
            for c in s.comments.list():
                if taken >= self.cfg.max_comments_per_post:
                    break
                body = c.body or ""
                if body in ("[deleted]", "[removed]") or len(body.split()) < self.cfg.min_comment_words:
                    continue
                taken += 1
                yield Item(
                    id=c.name, kind="comment", subreddit=post.subreddit,
                    permalink="https://www.reddit.com" + c.permalink,
                    created_utc=c.created_utc, title=post.title, body=body, score=c.score,
                )


class FileSource:
    """Read items from a JSON file (a list of Item dicts). For testing offline."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def fetch(self) -> Iterable[Item]:
        return [Item(**d) for d in json.loads(self.path.read_text())]


def dump_items(items: Iterable[Item], path: str | Path) -> None:
    Path(path).write_text(json.dumps([asdict(i) for i in items], indent=2))
