# Labelling guide: hand-checking the classifier

You're checking whether Claude labels posts the way you would. Your labels are
the reference answers, so they have to be **yours**. Don't hand this to another
AI: that would test one model against another and tell you nothing about
whether the digest matches your judgement.

**Time:** about 1 minute per item, so roughly 1.5–2 hours for 100. Split it
into two sittings; accuracy drops after about 50 items.

---

## Before you start

1. Export a sample:
   `python -m problem_finder review-export --n 100 --out review.csv`
2. Open `review.csv` in Excel or Google Sheets.
3. The file deliberately **doesn't show the model's answers**. Seeing them
   first nudges you towards agreeing and inflates the score. The tool looks
   them up itself when you run `review-score`.
4. Keep this guide open beside the spreadsheet.

For each row, click the link, read the post (and, for a comment, the post it
replies to), and fill in the columns **in the order below**.

---

## Column 1: `you_is_problem` (yes / no)

Ask: **"Is the author, or the business they describe, dealing with a cash flow,
pricing or financing problem right now or recently?"**

| Answer `yes` | Answer `no` |
|---|---|
| "We can't make payroll next Friday" | "What's the best accounting software?", with no problem behind it |
| "Our bank wants a forecast for the renewal" | Someone **giving** advice to another poster |
| "I think we're underpricing every job" | Promotions, "DM me, I help with cash flow" |
| "Looking at an SBA loan to cover a slow season" | Job-hunting, career or salary posts |
| A comment saying "same here: our biggest client went to net 90 and we're stretched" | Personal finance (mortgages, personal debt), unless it's about funding the business |
| | Hypotheticals: "If I ever start a business, how do I price?" |
| | Problems outside the three areas: hiring, marketing, tax filing on its own |

**Borderline cases:**
- **Tax bill causing a cash squeeze:** `yes`, under cash flow. The cash
  problem counts even though tax isn't one of your areas.
- **"How do I price my services?" from an operating business:** `yes`, if
  there's a sign their current pricing is causing trouble. `no` if it's
  curiosity with no stated pain.
- **Finance staff asking how to build a 13-week forecast for their
  employer:** `yes`. The problem is real even though the poster isn't the
  owner. The digest already shows these separately.

If `no`, leave the other `you_*` columns blank and move on.

---

## Column 2: `you_categories`

Type every area that applies, separated by `;`, spelled exactly as here:

```
cash_flow_forecasting;pricing;financing
```

| Category | Includes |
|---|---|
| `cash_flow_forecasting` | Running out of cash, payroll or bills at risk, slow payers or receivables, working-capital squeeze, not knowing the cash position, someone asking for a cash forecast |
| `pricing` | Prices or quotes below cost, thin or unknown margins, fear of raising prices, not knowing which jobs, products or customers make money |
| `financing` | Loans, lines of credit, SBA / BDC / CSBFP, covenants, factoring, merchant cash advances, investors, refinancing, personal guarantees |

Tick an area only if the post describes **that** problem, not just mentions
the word. "I have a loan, but my real issue is margins" is `pricing` only.

---

## Column 3: `you_fit` (0–5)

Ask: **"From what's written, could this business pay for outside financial
advice?"** Score only on evidence in the text. Don't fill gaps with guesses.

| Score | Meaning | Example (made up, for illustration) |
|---|---|---|
| **0** | Not a business problem, or the business hasn't started | "Thinking of starting a bakery, how do I price cakes?" |
| **1** | Side business or solo with no revenue signals | "My Etsy shop isn't covering material costs" |
| **2** | Operating business, small or no size clues | "Our cleaning business keeps getting paid late" |
| **3** | Clearly established: staff or payroll, regular customers, a bookkeeper or accountant, revenue in the low hundreds of thousands | "Six employees, ~$400k revenue, cash is always tight in Q1" |
| **4** | Strong signals: ~10+ staff, ~$1M+ revenue, existing bank debt or LOC, several locations, fast growth | "Two locations, $2M revenue, our LOC is maxed" |
| **5** | Level 4 plus urgency or an outside demand: lender, investor, buyer or auditor asking for forecasts or financials, covenant breach, financing deadline | "Bank renewal in 30 days and they want a 13-week cash flow; we've never done one" |

Quick rules:
- **Two clues, pick the higher level only if both point that way.** "We have
  employees" alone is 3, not 4.
- **A deadline lifts the score only if the business is already at level 4.**
  A solo founder with an urgent problem is still a 1.
- **Unsure between two levels?** Pick the lower one and write why in `notes`.

---

## Column 4: `you_region` (US / CA / unknown)

Use **only explicit evidence**:

| Points to `US` | Points to `CA` |
|---|---|
| A US state or city, "USD" | A province or Canadian city, "CAD" |
| SBA, IRS, LLC, S-corp, 1099, W-2 | BDC, CSBFP, CRA, HST, GST/HST, CEBA, "incorporated in Ontario" |

- No evidence, or conflicting evidence: `unknown`. **Most posts will be
  `unknown`. That's correct, not a failure.**
- Don't guess from spelling ("colour") or from the subreddit.

---

## Column 5: `notes` (optional, but valuable)

Write one line whenever:
- you hesitated;
- the post is a great example of what you want to find (type `GREAT`);
- the post reveals a problem type you'd want to add.

Your notes are what we'll use to improve the instructions given to Claude.

---

## After labelling

1. Save **as CSV**. In Excel use File → Save As → **CSV UTF-8**. In Google
   Sheets use File → Download → CSV.
2. Run `python -m problem_finder review-score review.csv`.
3. You get the agreement figures and a list of every post where you and the
   model disagree, with links.

**What to do with the result:**

| Result | Meaning | Fix |
|---|---|---|
| Low **precision** (model says problem, you say no) | Too much noise | Tighten the definitions in `problem_finder/classify.py` (`SYSTEM_PROMPT`) |
| Low **recall** (you say problem, model says no) | Real problems missed | Tighten or loosen the instructions, judged from the missed examples |
| Fit often off by 2+ | The scale isn't calibrated to you | Add 3–5 of your `GREAT` examples to the instructions, with your scores |
| Region wrong | Usually the model guessing | Add the misread clue to the region rules |

**One blind spot:** this check only covers posts that passed the keyword
filter. Problems the keyword filter dropped never reach the sample. Once a
month, skim one subreddit for 15 minutes and note any real problem the digest
didn't show. Those point to missing keywords in `config.yaml`.

---

## Consistency checks for yourself

- Halfway through, re-label 5 items you've already done, without looking at
  your first answers. If you change more than one, re-read this guide: the
  rules aren't yet clear in your head, and the score will be noisy.
- Label with the same mindset every time: "would I want to know about this
  post for my advisory work?"
