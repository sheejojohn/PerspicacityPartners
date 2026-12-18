# Reddit Problem Finder

**New here?** Follow [GETTING_STARTED.md](GETTING_STARTED.md) (setup, Mac and Windows) and
[LABELLING_GUIDE.md](LABELLING_GUIDE.md) (how to hand-check the classifier).

Weekly market research on what small-business owners in the US and Canada say
about three finance problems: **cash flow forecasting**, **pricing** and
**financing**. Each week's output is a Markdown digest. It ranks posts by how
likely the business is to be able to pay for advice, keeps owners' own words,
and splits results by region.

This is a research tool. It does not contact anyone, and it is not built for
that.

## How it works

```
Reddit API (read-only) ─► keyword pre-filter (free) ─► Claude classification ─► SQLite ─► weekly digest
```

1. **Fetch:** new posts from the subreddits in `config.yaml` (last 7 days by
   default), plus top comments on the most-discussed posts.
2. **Pre-filter:** an item goes on only if it matches a keyword from one of the
   three problem areas. Everything else is dropped without cost.
3. **Classify:** Claude labels each item with:
   - problem areas (more than one allowed);
   - **chain**: pricing → cash → financing linked in one story;
   - **fit 0–5**: can this business pay for advice? Based on staff, revenue,
     existing debt, or a lender or investor asking for numbers;
   - region (US / CA / unknown);
   - trigger event;
   - a one-line summary and a short quote.
4. **Digest:** `digests/digest-YYYY-MM-DD.md` contains:
   - a volume table with week-over-week change;
   - chain problems;
   - the top items per region and problem area;
   - stated triggers;
   - a separate section for CFO and accounting subreddits.

**What is stored:** the Reddit ID and link, subreddit, date, keyword hits and
Claude's labels. Full post text is held only until the item is classified, then
deleted. Usernames are never read into the tool, so they can't be stored.

## Setup

Requires Python 3.10+.

```bash
cd reddit-problem-finder
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Reddit access

1. Read Reddit's Data API Terms and Developer Terms first. Using this to find
   work for a paid advisory practice may count as commercial use. If in doubt,
   ask Reddit before running it regularly.
2. Logged in to Reddit, open https://www.reddit.com/prefs/apps, choose
   **create another app**, and pick type **script**.
3. Set these environment variables (in your shell profile or a `.env` file
   that you `source`; never commit them):

```bash
export REDDIT_CLIENT_ID="the string under 'personal use script'"
export REDDIT_CLIENT_SECRET="the 'secret' value"
export REDDIT_USER_AGENT="script:problem-finder:v0.1 (by u/YOUR_REDDIT_USERNAME)"
```

### Claude access

Either sign in with `ant auth login`, or create an API key in the Claude
Console and set `ANTHROPIC_API_KEY`. The Console account is separate from your
claude.ai subscription and is billed per use.

## Running it

**Phase 1: by hand, on your laptop.**

```bash
# 1. Fetch and see what it would cost, without calling Claude
python -m problem_finder run --dry-run

# 2. Small first run, immediate results, full price
python -m problem_finder classify --mode direct --limit 100
python -m problem_finder digest

# 3. Check the classifier against your own judgement BEFORE trusting the digest
python -m problem_finder review-export --n 100 --out review.csv
#    open review.csv, follow each link, fill in the you_* columns
python -m problem_finder review-score review.csv
```

The `review-score` command reports four checks:

- **Precision:** of the posts the model called a problem, how many you agree
  with.
- **Recall:** of the posts you call a problem, how many the model found.
- **Fit score:** how often the model's score is within one point of yours.
- **Region:** how often the model's region matches yours.

If precision is low, tighten the definitions in `SYSTEM_PROMPT`
(`problem_finder/classify.py`). If recall is low, add keywords in
`config.yaml`. Re-run on the same 100 items until you're satisfied.

**Weekly, once trusted:**

```bash
python -m problem_finder run        # batch mode: half price, usually done within an hour
```

**Phase 2: automatic.** Move the weekly command to a scheduled job, such as
GitHub Actions or a cron job. Store the Reddit and Anthropic credentials as
that service's secrets. Keep `data/` somewhere persistent, otherwise
week-over-week comparisons reset.

## Tuning

| You want | Change |
|---|---|
| Different subreddits | `subreddits` in `config.yaml`. The Canadian names there are **unverified**; a missing one is skipped with a warning |
| Fewer misses | Add keywords; the filter is meant to let in too much rather than too little |
| Lower cost | `claude.model: claude-haiku-5-5`, but only after `review-score` shows it agrees with your labels as well as Opus does |
| Spending cap | `claude.max_items_per_run` |
| More or fewer digest entries | `digest_top_n`, `min_fit_for_digest` |

`classify --dry-run` prints a rough cost estimate from text length and the list
prices in `problem_finder/cli.py`. It is an estimate, not a quote, so check
current prices on Anthropic's pricing page.

## Other commands

- `python -m problem_finder purge t3_abc123 t1_def456`: delete everything
  stored for those Reddit IDs, for example when a user deletes their post.
- `python -m problem_finder fetch --from-file items.json`: load items from a
  file instead of Reddit (used by the tests).

## Tests

```bash
pip install pytest && python -m pytest -q
```

The tests run offline with fake Reddit and Claude data.

## Known limits

- Reddit's users lean American and toward very small businesses, so the counts
  describe Reddit, not your market.
- Region is "unknown" for most posts, because most posts never say where the
  business is. Unknown is kept as its own bucket and isn't treated as US.
- Classification direct mode falls back to another Claude model if a request is
  refused. Batch mode has no fallback, so a refused item is marked `refused`
  and skipped.
- Data isn't deleted automatically when a Reddit user deletes their post. Use
  `purge` as needed.
