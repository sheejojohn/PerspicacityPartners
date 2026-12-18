"""Build the weekly Markdown digest."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from .config import CATEGORIES

LABEL = {
    "cash_flow_forecasting": "Cash flow forecasting",
    "pricing": "Pricing",
    "financing": "Financing",
}
REGIONS = [("CA", "Canada"), ("US", "United States"), ("unknown", "Region not stated")]


def _date(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")


def _rank_key(r: dict):
    return (r["fit_score"], r["chain"], len(r["categories"]))


def _item_md(r: dict) -> str:
    cats = ", ".join(LABEL[c] for c in r["categories"])
    lines = [f"- **Fit {r['fit_score']}/5** - {r['summary']}  "]
    if r["quote"]:
        lines.append(f"  > \"{r['quote']}\"  ")
    meta = [f"r/{r['subreddit']} {r['kind']}", _date(r["created_utc"]), cats]
    if r["chain"]:
        meta.append("**chain**")
    lines.append(f"  _{' · '.join(meta)}_ · [link]({r['permalink']})  ")
    if r["trigger"]:
        lines.append(f"  Trigger: {r['trigger']}  ")
    if r["fit_signals"]:
        lines.append(f"  Signals: {'; '.join(r['fit_signals'])}")
    return "\n".join(lines)


def _counts(rows: list[dict]) -> Counter:
    c = Counter()
    for r in rows:
        if r["is_problem"]:
            for cat in r["categories"]:
                c[(r["region"], cat)] += 1
    return c


def build_digest(this_week: list[dict], last_week: list[dict], start: float, end: float,
                 top_n: int, min_fit: int, store_counts: dict | None = None) -> str:
    owners = [r for r in this_week if r["sub_group"] != "finance_practitioners"]
    practitioners = [r for r in this_week if r["sub_group"] == "finance_practitioners"]
    problems = [r for r in owners if r["is_problem"]]
    now_c, prev_c = _counts(owners), _counts(
        [r for r in last_week if r["sub_group"] != "finance_practitioners"])

    out = [
        f"# Reddit problem digest: {_date(start)} to {_date(end - 1)}",
        "",
        "Market research only. Counts describe what Reddit users posted, not your "
        "market as a whole; use them for week-over-week change and for owners' own "
        "words, not for market sizing.",
        "",
        f"Classified this week: {len(this_week)} items. Business problems in your three "
        f"areas (owner subreddits): {len(problems)}. "
        f"Chain items (two or more areas linked): {sum(r['chain'] for r in problems)}.",
    ]
    if store_counts:
        out.append("Pipeline status (all time): " +
                   ", ".join(f"{k} {v}" for k, v in sorted(store_counts.items())) + ".")

    out += ["", "## Volume by region and problem (owner subreddits)", "",
            "| Region | " + " | ".join(LABEL[c] for c in CATEGORIES) + " |",
            "|---|" + "---|" * len(CATEGORIES)]
    for code, name in REGIONS:
        cells = []
        for cat in CATEGORIES:
            n, p = now_c[(code, cat)], prev_c[(code, cat)]
            delta = n - p
            cells.append(f"{n} ({'+' if delta >= 0 else ''}{delta})")
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    out.append("")
    out.append("_(change versus the previous 7 days)_")

    chain = sorted([r for r in problems if r["chain"] and r["fit_score"] >= min_fit],
                   key=_rank_key, reverse=True)[:top_n]
    out += ["", "## Chain problems (highest value)", ""]
    out += [_item_md(r) for r in chain] or ["_None this week._"]

    for code, name in REGIONS:
        regional = [r for r in problems if r["region"] == code]
        out += ["", f"## {name}", ""]
        if not regional:
            out.append("_No problems found this week._")
            continue
        for cat in CATEGORIES:
            top = sorted([r for r in regional if cat in r["categories"] and r["fit_score"] >= min_fit],
                         key=_rank_key, reverse=True)[:top_n]
            out += [f"### {LABEL[cat]}", ""]
            out += [_item_md(r) for r in top] or [f"_Nothing at fit {min_fit}+._"]
            out.append("")

    triggers = Counter(r["trigger"].strip().lower() for r in problems
                       if r["trigger"] and r["fit_score"] >= min_fit)
    out += ["## Stated triggers (fit %d+)" % min_fit, ""]
    out += [f"- {t} ({n})" if n > 1 else f"- {t}" for t, n in triggers.most_common(25)] or ["_None._"]

    prac = sorted([r for r in practitioners if r["is_problem"]], key=_rank_key, reverse=True)[:top_n]
    out += ["", "## Finance practitioners (CFO, FP&A, accounting subreddits)", "",
            "What finance staff struggle with in-house: these posters are more likely "
            "peers or referral partners than clients.", ""]
    out += [_item_md(r) for r in prac] or ["_None this week._"]
    out.append("")
    return "\n".join(out)
