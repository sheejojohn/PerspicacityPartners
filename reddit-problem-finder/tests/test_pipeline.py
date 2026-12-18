"""Offline tests: no Reddit or Anthropic access needed."""
import json
import pathlib
import time
from types import SimpleNamespace

import pytest

from problem_finder import classify
from problem_finder.cli import main
from problem_finder.config import load_config
from problem_finder.digest import build_digest
from problem_finder.prefilter import Prefilter
from problem_finder.reddit_source import Item, dump_items
from problem_finder.store import Store

NOW = time.time()
CONFIG = str(pathlib.Path(__file__).resolve().parent.parent / "config.yaml")


def make_items():
    return [
        Item("t3_a1", "post", "smallbusiness", "https://www.reddit.com/r/smallbusiness/a1", NOW - 3600,
             "Bank wants a 13-week cash forecast", "We have 14 employees in Ontario and our line of credit renewal with BDC needs a forecast."),
        Item("t3_a2", "post", "smallbusiness", "https://www.reddit.com/r/smallbusiness/a2", NOW - 7200,
             "Logo feedback?", "What do you think of our new logo?"),
        Item("t1_c1", "comment", "Entrepreneur", "https://www.reddit.com/r/Entrepreneur/c1", NOW - 100,
             "Underpriced?", "We are underpricing every job and our margins vanished, now we can't make payroll."),
        Item("t3_p1", "post", "CFO", "https://www.reddit.com/r/CFO/p1", NOW - 50,
             "Covenant reporting", "Our lender added a covenant and the board wants rolling forecasts."),
    ]


def result(**kw):
    base = dict(is_problem=True, categories=["cash_flow_forecasting"], chain=False, fit_score=3,
                fit_signals=["14 employees"], region="CA", region_evidence="Ontario",
                poster_role="owner", trigger="line of credit renewal", summary="Needs a forecast.",
                quote="needs a forecast")
    base.update(kw)
    return base


def fake_message(payload, stop="end_turn"):
    return SimpleNamespace(stop_reason=stop,
                           content=[SimpleNamespace(type="thinking", thinking=""),
                                    SimpleNamespace(type="text", text=json.dumps(payload))])


# --- prefilter ---------------------------------------------------------------

def test_prefilter_matches_categories_and_wildcards():
    pf = Prefilter(load_config(CONFIG).keywords)
    hits = pf.match("We keep underpricing and need a loan to make payroll")
    assert set(hits) == {"pricing", "financing", "cash_flow_forecasting"}
    assert "underpric*" in hits["pricing"]


def test_prefilter_acronyms_case_sensitive_and_word_bounded():
    pf = Prefilter({"financing": ["LOC", "SBA"], "pricing": ["margin*"]})
    assert pf.match("Our LOC is maxed") == {"financing": ["LOC"]}
    assert pf.match("the local shop") == {}           # 'loc' inside a word
    assert pf.match("block of time") == {}
    assert pf.match("Margins are thin") == {"pricing": ["margin*"]}


def test_prefilter_group_alternation():
    pf = Prefilter({"pricing": ["raise (my|our) prices"]})
    assert pf.match("Should I raise our  prices?")
    assert not pf.match("raise their prices")


# --- classification parsing ---------------------------------------------------

def test_normalize_makes_fields_consistent():
    r = classify.normalize(result(is_problem=False, chain=True, quote="x", fit_score=9))
    assert r["categories"] == [] and r["chain"] is False and r["quote"] == "" and r["fit_score"] == 5
    r = classify.normalize(result(chain=True))  # chain needs two categories
    assert r["chain"] is False
    r = classify.normalize(result(categories=[]))
    assert r["is_problem"] is False


def test_parse_message_handles_refusal_and_bad_json():
    assert classify.parse_message(fake_message(result()))[1] == "classified"
    assert classify.parse_message(fake_message(result(), stop="refusal")) == (None, "refused")
    bad = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="{oops")])
    assert classify.parse_message(bad) == (None, "error")


def test_request_params_shape():
    cfg = load_config(CONFIG)
    row = {"id": "t3_x", "kind": "post", "subreddit": "smallbusiness", "text": "a" * 20000}
    p = classify.request_params(row, cfg)
    assert p["model"] == "claude-opus-5-5"
    assert p["output_config"]["format"]["type"] == "json_schema"
    assert "thinking" not in p and "temperature" not in p
    assert "[... text cut for length ...]" in p["messages"][0]["content"]


class FakeBatches:
    def __init__(self, answers):
        self.answers, self.submitted = answers, None

    def create(self, requests):
        self.submitted = requests
        return SimpleNamespace(id="b1", processing_status="in_progress")

    def retrieve(self, _id):
        return SimpleNamespace(id="b1", processing_status="ended",
                               request_counts=SimpleNamespace(processing=0, succeeded=1, errored=0))

    def results(self, _id):
        for req in reversed(self.submitted):  # results come back in any order
            cid = req["custom_id"]
            yield SimpleNamespace(custom_id=cid, result=SimpleNamespace(
                type="succeeded", message=fake_message(self.answers[cid])))


# --- end to end ------------------------------------------------------------------

@pytest.fixture
def workdir(tmp_path):
    cfg_text = open(CONFIG).read()
    (tmp_path / "config.yaml").write_text(cfg_text)
    dump_items(make_items(), tmp_path / "items.json")
    return tmp_path


def test_end_to_end_with_fake_claude(workdir, monkeypatch):
    answers = {
        "t3_a1": result(categories=["cash_flow_forecasting", "financing"], chain=True, fit_score=5),
        "t1_c1": result(categories=["pricing", "cash_flow_forecasting"], chain=True, fit_score=2,
                        region="unknown", region_evidence="", trigger="", quote="our margins vanished"),
        "t3_p1": result(categories=["financing"], fit_score=4, region="unknown", poster_role="finance_staff"),
    }
    fake = SimpleNamespace(messages=SimpleNamespace(batches=FakeBatches(answers)))
    monkeypatch.setattr(classify.anthropic, "Anthropic", lambda: fake)
    monkeypatch.setattr(classify.time, "sleep", lambda s: None)

    cfg_path = str(workdir / "config.yaml")
    main(["--config", cfg_path, "run", "--from-file", str(workdir / "items.json")])

    # logo post was dropped by the keyword filter, never sent to Claude
    sent = {r["custom_id"] for r in fake.messages.batches.submitted}
    assert sent == {"t3_a1", "t1_c1", "t3_p1"}

    store = Store(workdir / "data/problem_finder.sqlite")
    assert store.counts() == {"classified": 3}
    # full text is deleted once classified
    assert store.db.execute("SELECT COUNT(*) FROM pending_text").fetchone()[0] == 0
    store.close()

    digest = next((workdir / "digests").glob("digest-*.md")).read_text()
    assert "## Chain problems" in digest
    assert "Fit 5/5" in digest
    assert "r/CFO" in digest.split("## Finance practitioners")[1]
    # finance practitioner post is not counted in owner volume
    assert "| Region not stated | 1 (+1) | 1 (+1) | 0 (+0) |" in digest

    # re-running does not resubmit anything
    fake.messages.batches.submitted = None
    main(["--config", cfg_path, "run", "--from-file", str(workdir / "items.json")])
    assert fake.messages.batches.submitted is None


def test_review_export_and_score(workdir, monkeypatch, capsys):
    store = Store(workdir / "data/problem_finder.sqlite")
    for it in make_items()[:2]:
        store.add_pending(it, "owners", {"financing": ["loan"]})
    store.save_result("t3_a1", "m", classify.normalize(result()), "classified")
    store.save_result("t3_a2", "m", classify.normalize(result(is_problem=False)), "classified")
    store.close()

    cfg_path = str(workdir / "config.yaml")
    out = workdir / "review.csv"
    main(["--config", cfg_path, "review-export", "--n", "10", "--out", str(out)])
    import csv
    rows = list(csv.DictReader(open(out, encoding="utf-8-sig")))
    assert "model_is_problem" not in rows[0]  # blind by default
    for r in rows:
        r["you_is_problem"] = "yes"
        r["you_fit"] = "3"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    main(["--config", cfg_path, "review-score", str(out)])
    text = capsys.readouterr().out
    assert "is_problem agreement: 1/2 (50%)" in text
    assert "recall (your 'yes' the model also found): 1/2" in text
    assert "Disagreements on is_problem" in text and "/a2" in text

    main(["--config", cfg_path, "review-export", "--n", "10", "--out", str(out), "--show-model"])
    assert "model_is_problem" in open(out, encoding="utf-8-sig").readline()


def test_purge(workdir):
    store = Store(workdir / "data/x.sqlite")
    store.add_pending(make_items()[0], "owners", {})
    store.purge_ids(["t3_a1"])
    assert store.known_ids() == set()


def test_digest_empty_week():
    md = build_digest([], [], NOW - 7 * 86400, NOW, 5, 2)
    assert "_None this week._" in md
