"""Command-line entry point: python -m problem_finder <command>."""
from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .classify import SYSTEM_PROMPT, classify_batch, classify_direct
from .config import CATEGORIES, load_config
from .digest import build_digest
from .prefilter import Prefilter
from .store import Store

log = logging.getLogger("problem_finder")

# USD per 1M tokens (input, output), list prices. Used only for the
# pre-run estimate; check current prices before relying on them.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def cmd_fetch(cfg, store: Store, args) -> None:
    if args.from_file:
        from .reddit_source import FileSource
        source = FileSource(args.from_file)
    else:
        from .reddit_source import RedditSource
        source = RedditSource(cfg)
    pf = Prefilter(cfg.keywords)
    known = store.known_ids()
    seen = kept = 0
    for item in source.fetch():
        seen += 1
        if item.id in known:
            continue
        hits = pf.match(item.text)
        if hits:
            store.add_pending(item, cfg.subreddit_group(item.subreddit), hits)
            known.add(item.id)
            kept += 1
    log.info("Fetched %d new or seen items; %d passed the keyword filter and are queued", seen, kept)


def estimate(rows, model: str) -> str:
    chars = sum(len(r["text"]) for r in rows) + len(rows) * (len(SYSTEM_PROMPT) + 200)
    in_tok = chars / 4                       # rough: ~4 characters per token
    out_tok = len(rows) * 600                # JSON answer plus brief reasoning
    p_in, p_out = PRICES.get(model, (None, None))
    if p_in is None:
        return f"{len(rows)} items, ~{in_tok/1e6:.2f}M input tokens (no price on file for {model})"
    full = in_tok / 1e6 * p_in + out_tok / 1e6 * p_out
    return (f"{len(rows)} items, ~{in_tok/1e6:.2f}M input / ~{out_tok/1e6:.2f}M output tokens. "
            f"Rough cost: ${full:.2f} direct, ${full/2:.2f} batch (list prices; an estimate, not a quote)")


def cmd_classify(cfg, store: Store, args) -> None:
    rows = store.pending(args.limit or cfg.claude.max_items_per_run)
    if not rows:
        log.info("Nothing to classify")
        return
    log.info("Estimate: %s", estimate(rows, cfg.claude.model))
    if args.dry_run:
        return
    mode = args.mode or cfg.claude.mode
    save = lambda item_id, result, status: store.save_result(item_id, cfg.claude.model, result, status)
    (classify_batch if mode == "batch" else classify_direct)(rows, cfg, save)
    log.info("Done. Status counts: %s", store.counts())


def _parse_day(s: str | None) -> float:
    if not s:
        return time.time()
    return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()


def cmd_digest(cfg, store: Store, args) -> Path:
    end = _parse_day(args.end)
    week = 7 * 86400
    md = build_digest(
        store.classified_between(end - week, end),
        store.classified_between(end - 2 * week, end - week),
        end - week, end, cfg.digest_top_n, cfg.min_fit_for_digest, store.counts(),
    )
    out_dir = cfg.path(cfg.digest_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"digest-{datetime.fromtimestamp(end, tz=timezone.utc):%Y-%m-%d}.md"
    out.write_text(md)
    log.info("Digest written to %s", out)
    return out


MODEL_FIELDS = ["model_is_problem", "model_categories", "model_fit", "model_region", "model_summary"]
YOU_FIELDS = ["you_is_problem", "you_categories", "you_fit", "you_region", "notes"]


def _model_cols(r: dict) -> dict:
    return {"model_is_problem": "yes" if r["is_problem"] else "no",
            "model_categories": ";".join(r["categories"]),
            "model_fit": r["fit_score"], "model_region": r["region"],
            "model_summary": r["summary"]}


def cmd_review_export(cfg, store: Store, args) -> None:
    rows = store.classified_between(0, time.time() + 1)
    random.Random(args.seed).shuffle(rows)
    rows = rows[: args.n]
    fields = ["item_id", "permalink"] + (MODEL_FIELDS if args.show_model else []) + YOU_FIELDS
    # utf-8-sig so Excel opens accented characters correctly
    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            row = {"item_id": r["id"], "permalink": r["permalink"]}
            if args.show_model:
                row.update(_model_cols(r))
            w.writerow(row)
    log.info("Wrote %d items to %s. Open each link, fill in the you_* columns (see LABELLING_GUIDE.md), "
             "then run review-score.", len(rows), args.out)


def _cats(s: str) -> set[str]:
    return {c.strip() for c in (s or "").replace(",", ";").split(";") if c.strip()}


def cmd_review_score(cfg, store: Store, args) -> None:
    with open(args.file, newline="", encoding="utf-8-sig") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("you_is_problem") or "").strip()]
    if not rows:
        sys.exit("No rows with you_is_problem filled in.")
    # Blind exports carry no model columns: look the model's answers up in the database.
    model = {r["id"]: _model_cols(r) for r in store.classified_between(0, time.time() + 1)}
    for r in rows:
        if not r.get("model_is_problem"):
            if r["item_id"] not in model:
                sys.exit(f"{r['item_id']} is not in the database; was the CSV exported from another machine?")
            r.update({k: str(v) for k, v in model[r["item_id"]].items()})
    n = len(rows)
    yes = lambda v: v.strip().lower() in ("yes", "y", "true", "1")
    problem_agree = sum(yes(r["model_is_problem"]) == yes(r["you_is_problem"]) for r in rows)
    tp = sum(yes(r["model_is_problem"]) and yes(r["you_is_problem"]) for r in rows)
    model_pos = sum(yes(r["model_is_problem"]) for r in rows)
    you_pos = sum(yes(r["you_is_problem"]) for r in rows)
    print(f"Items reviewed: {n}")
    print(f"is_problem agreement: {problem_agree}/{n} ({problem_agree/n:.0%})")
    if model_pos:
        print(f"  precision (model 'yes' that you agree with): {tp}/{model_pos} ({tp/model_pos:.0%})")
    if you_pos:
        print(f"  recall (your 'yes' the model also found): {tp}/{you_pos} ({tp/you_pos:.0%})")
    both = [r for r in rows if yes(r["model_is_problem"]) and yes(r["you_is_problem"])]
    if both:
        cat_ok = sum(_cats(r["model_categories"]) == _cats(r["you_categories"]) for r in both
                     if r.get("you_categories"))
        fit = [(int(r["model_fit"]), int(r["you_fit"])) for r in both if (r.get("you_fit") or "").strip()]
        reg = [(r["model_region"], r["you_region"].strip()) for r in both if (r.get("you_region") or "").strip()]
        print(f"Exact category match (where both say problem): {cat_ok}/{len(both)}")
        if fit:
            within1 = sum(abs(a - b) <= 1 for a, b in fit)
            print(f"Fit score within 1 point: {within1}/{len(fit)} ({within1/len(fit):.0%})")
        if reg:
            r_ok = sum(a == b for a, b in reg)
            print(f"Region match: {r_ok}/{len(reg)}")
    _print_disagreements(rows, yes)


def _print_disagreements(rows, yes) -> None:
    bad = [r for r in rows if yes(r["model_is_problem"]) != yes(r["you_is_problem"])]
    if bad:
        print("\nDisagreements on is_problem (read these to decide what to fix):")
        for r in bad:
            print(f"  model={r['model_is_problem']:<3} you={r['you_is_problem']:<3} {r['permalink']}")


def cmd_purge(cfg, store: Store, args) -> None:
    log.info("Purged %d items", store.purge_ids(args.ids))


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="problem_finder", description=__doc__)
    p.add_argument("--config", default=str(Path(__file__).resolve().parent.parent / "config.yaml"))
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    f = sub.add_parser("fetch", help="Fetch from Reddit and queue items that pass the keyword filter")
    f.add_argument("--from-file", help="Read items from a JSON file instead of Reddit (offline testing)")

    c = sub.add_parser("classify", help="Classify queued items with Claude")
    c.add_argument("--mode", choices=["batch", "direct"])
    c.add_argument("--limit", type=int)
    c.add_argument("--dry-run", action="store_true", help="Print the cost estimate and stop")

    d = sub.add_parser("digest", help="Write the weekly Markdown digest")
    d.add_argument("--end", help="Last day (exclusive) as YYYY-MM-DD; default now")

    r = sub.add_parser("run", help="fetch + classify + digest")
    r.add_argument("--from-file")
    r.add_argument("--mode", choices=["batch", "direct"])
    r.add_argument("--limit", type=int)
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--end")

    re_ = sub.add_parser("review-export", help="Export a random sample to CSV for hand-checking")
    re_.add_argument("--n", type=int, default=100)
    re_.add_argument("--out", default="review.csv")
    re_.add_argument("--seed", type=int, default=1)
    re_.add_argument("--show-model", action="store_true",
                     help="Include the model's answers (off by default so they do not sway your labels)")

    rs = sub.add_parser("review-score", help="Compare your hand labels with the model's")
    rs.add_argument("file")

    pg = sub.add_parser("purge", help="Delete stored data for Reddit IDs (e.g. removed by their author)")
    pg.add_argument("ids", nargs="+")

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config)
    store = Store(cfg.path(cfg.database))
    try:
        if args.command == "run":
            cmd_fetch(cfg, store, args)
            cmd_classify(cfg, store, args)
            if not args.dry_run:
                cmd_digest(cfg, store, args)
        else:
            {"fetch": cmd_fetch, "classify": cmd_classify, "digest": cmd_digest,
             "review-export": cmd_review_export, "review-score": cmd_review_score,
             "purge": cmd_purge}[args.command](cfg, store, args)
    finally:
        store.close()


if __name__ == "__main__":
    main()
