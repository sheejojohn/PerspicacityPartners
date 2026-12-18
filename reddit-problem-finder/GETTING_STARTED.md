# Getting started: step by step

This guide takes you from nothing installed to your first weekly digest. Every
step has a Mac and a Windows version where the two differ.

The tool is on the branch `claude/sleepy-goldberg-bnpfym`, not on `main`. A
plain download of the repository gets you only the website, so follow Step 2
exactly.

---

## Step 0: What you need (one-off, about 30 minutes)

| Item | Where | Cost |
|---|---|---|
| Python 3.10 or newer | https://www.python.org/downloads/ | Free |
| Git (optional; a ZIP download also works) | https://git-scm.com/downloads | Free |
| A Reddit account | reddit.com | Free |
| A Claude Console account with credits | https://platform.claude.com | Pay per use; US$10 covers several weeks of testing (estimate) |

The Claude Console account is separate from your claude.ai subscription and is
billed separately.

Check that Python is installed. Open **Terminal** (Mac) or **PowerShell**
(Windows):

```bash
# Mac
python3 --version
# Windows
py --version
```

You need 3.10 or higher.

---

## Step 1: Open a terminal in a working folder

- **Mac:** open Terminal, then `cd ~/Documents`
- **Windows:** open PowerShell, then `cd $HOME\Documents`

---

## Step 2: Get the code

**With Git:**

```bash
git clone -b claude/sleepy-goldberg-bnpfym https://github.com/sheejojohn/PerspicacityPartners.git
cd PerspicacityPartners/reddit-problem-finder
```

**Without Git:**

1. Go to https://github.com/sheejojohn/PerspicacityPartners/tree/claude/sleepy-goldberg-bnpfym
2. Click **Code → Download ZIP** and unzip it into Documents.
3. In the terminal, `cd` into the unzipped folder, then into `reddit-problem-finder`.

Every command from here on is run **inside the `reddit-problem-finder`
folder**.

---

## Step 3: Install the tool's dependencies (one-off)

**Mac:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest
```

**Windows (PowerShell):**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt pytest
```

If Windows says scripts are disabled, run this once, then try again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

When it is active, your prompt starts with `(.venv)`. Every time you open a new
terminal later, `cd` into the folder and run the activate line again.

**Check it works** (no accounts needed yet):

```bash
python -m pytest -q
```

Expected result: `10 passed`.

---

## Step 4: Create your Reddit API app (one-off)

1. Log in to Reddit in your browser.
2. Go to https://www.reddit.com/prefs/apps
3. Scroll down and click **create another app...**
4. Fill in:
   - **name:** `problem-finder`
   - **type:** choose **script**
   - **redirect uri:** `http://localhost:8080`. It is never used, but the form
     requires it.
5. Click **create app**.
6. Copy two values:
   - **Client ID:** the short string just under the app name, below
     "personal use script".
   - **Client secret:** the value next to **secret**.

If Reddit shows a page asking you to request API access or accept developer
terms first, do that. Reddit has been tightening API access, and this guide
can't predict the exact screens. Read the terms; using the tool for an
advisory business may count as commercial use.

---

## Step 5: Get your Claude API key (one-off)

1. Go to https://platform.claude.com and sign up or log in.
2. **Billing:** add credits (US$10 is plenty to start).
3. **API keys** (https://platform.claude.com/keys/api-keys): **Create key**,
   name it `problem-finder`, and copy it. It is shown only once.

Treat the key like a password. Don't email it, paste it into chats or commit
it to GitHub. If it leaks, delete it in the Console and create a new one.

(Advanced alternative: install Anthropic's `ant` command-line tool and run
`ant auth login` instead of creating a key.)

---

## Step 6: Save your credentials locally (one-off)

These files stay on your computer. They are listed in `.gitignore`, so Git
won't upload them.

**Mac:** create a file called `.env` in the `reddit-problem-finder` folder:

```bash
cat > .env <<'EOF'
export REDDIT_CLIENT_ID="paste-client-id"
export REDDIT_CLIENT_SECRET="paste-client-secret"
export REDDIT_USER_AGENT="script:problem-finder:v0.1 (by u/YOUR_REDDIT_USERNAME)"
export ANTHROPIC_API_KEY="paste-claude-key"
EOF
```

Open `.env` in a text editor and replace the placeholders. Then load it, in
every new terminal:

```bash
source .env
```

**Windows:** create a file called `env.ps1` in the folder (Notepad is fine):

```powershell
$env:REDDIT_CLIENT_ID="paste-client-id"
$env:REDDIT_CLIENT_SECRET="paste-client-secret"
$env:REDDIT_USER_AGENT="script:problem-finder:v0.1 (by u/YOUR_REDDIT_USERNAME)"
$env:ANTHROPIC_API_KEY="paste-claude-key"
```

Load it, in every new PowerShell window:

```powershell
. .\env.ps1
```

---

## Step 7: First run, fetch only and see the cost (free)

```bash
python -m problem_finder run --dry-run
```

This pulls the last 7 days of posts, keeps those matching your keywords, and
prints a line like:

```
Estimate: 1840 items, ~1.10M input / ~1.10M output tokens. Rough cost: $26.40 direct, $13.20 batch
```

No Claude calls are made yet. The estimate is deliberately pessimistic.

Read the log for `Skipping r/...` lines. Those subreddits don't exist or are
private. Delete them from `config.yaml` under `subreddits:`.

---

## Step 8: Small paid test, 100 items (about US$2)

```bash
python -m problem_finder classify --mode direct --limit 100
python -m problem_finder digest
```

Open the newest file in the `digests` folder:
- **Mac:** `open digests/`
- **Windows:** `explorer digests`

It is Markdown. It reads fine in any text editor, and better in VS Code's
preview or by pasting it into a Markdown viewer.

---

## Step 9: Check the classifier against your judgement (the important step)

```bash
python -m problem_finder review-export --n 100 --out review.csv
```

Open `review.csv` in Excel or Google Sheets. The model's answers are hidden on
purpose, so they don't sway you. Follow **[LABELLING_GUIDE.md](LABELLING_GUIDE.md)** for the
full rules and examples. In short, for each row click the link, read the post, and fill in:

| Column | What to type |
|---|---|
| `you_is_problem` | `yes` or `no`: a real cash flow, pricing or financing problem? |
| `you_categories` | any of `cash_flow_forecasting;pricing;financing`, separated by `;` |
| `you_fit` | 0–5: could this business pay you? (0 = not a business, 5 = established business plus a lender or investor deadline) |
| `you_region` | `US`, `CA` or `unknown` |
| `notes` | anything that surprised you |

Save it **as CSV**. In Excel, use File → Save As → "CSV UTF-8". Then:

```bash
python -m problem_finder review-score review.csv
```

**How to read the result.** These are rules of thumb, not standards:
- **Precision below ~80%:** too much noise. The fix is tightening the
  definitions in `problem_finder/classify.py` (`SYSTEM_PROMPT`).
- **Recall below ~80%:** it misses real problems. Look at what it missed. If
  those posts never reached Claude, add keywords to `config.yaml`; otherwise
  fix the instructions.
- **Fit within 1 point below ~70%:** the 0–5 scale needs your own examples
  added to the instructions.

Fix, re-run Step 8 on new items, and check again. Don't rely on the digest
until these numbers satisfy you.

---

## Step 10: Weekly routine (about 5 minutes of your time)

```bash
cd ~/Documents/PerspicacityPartners/reddit-problem-finder   # Windows: cd $HOME\Documents\...
source .venv/bin/activate && source .env                     # Windows: .venv\Scripts\Activate.ps1 ; . .\env.ps1
python -m problem_finder run
```

Batch mode is half price but can take up to an hour (occasionally longer).
Leave the terminal open until it prints `Digest written to ...`.

Run it on the same weekday each week so the week-over-week numbers compare
like with like. Keep the `data` folder: it holds the history those comparisons
use.

---

## Troubleshooting

| Message | Cause | Fix |
|---|---|---|
| `Missing environment variables: ...` | Credentials not loaded in this terminal | Step 6: `source .env` / `. .\env.ps1` |
| `received 401 HTTP response` (Reddit) | Wrong client ID or secret, or app not type "script" | Re-copy from https://www.reddit.com/prefs/apps |
| `Skipping r/xyz ... missing, private or banned` | Subreddit doesn't exist | Remove it from `config.yaml` |
| `Your credit balance is too low` | No Claude credits | Console → Billing |
| `authentication_error` / `Invalid API key` | Wrong or deleted Claude key | Create a new key, update `.env` / `env.ps1` |
| `Nothing to classify` | Everything was already processed, or nothing matched keywords | Normal after a second run in the same week |
| `Hit max_tokens` | Unusually long reasoning | Raise `claude.max_tokens` in `config.yaml` to 8000 |
| `ModuleNotFoundError` | Virtual environment not active | Run the activate line in Step 3 |

## Files you will touch

- `config.yaml`: subreddits, keywords, model, how much to fetch.
- `problem_finder/classify.py`: `SYSTEM_PROMPT`, the definitions Claude
  classifies against.
- `digests/`: your weekly output.
- `data/`: the database. Keep it; never commit it.
