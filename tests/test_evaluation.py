"""Değerlendirme protokolü: seçim yalnızca dev, önceden hesaplanmış vektörlerde metin kontrolü."""
import json
from pathlib import Path

import numpy as np
import pytest

from gip.engine import load_emails
from gip.matchers import BilgeUnavailable, PrecomputedBilge, text_sha
from scripts.evaluate import gold_pairs, prf, select_threshold

ROOT = Path(__file__).resolve().parents[1]
_, EMAILS = load_emails()


class Recorder:
    key = "bilge"

    def __init__(self):
        self.seen = set()

    def prepare(self, emails):
        self.seen |= {e["id"] for e in emails}

    def sim(self, a, b):
        self.seen |= {a, b}
        return 0.5


def test_selection_only_touches_dev_emails():
    gold = json.loads((ROOT / "data/labels/gold_groups.json").read_text(encoding="utf-8"))
    by_id = {e["id"]: e for e in EMAILS}
    dev = [by_id[i] for g in gold["dev"].values() for i in g]
    m = Recorder()
    select_threshold(dev, m, gold_pairs(gold["dev"]), "single")
    assert m.seen == {e["id"] for e in dev}


def test_precomputed_vectors_refuse_changed_text(tmp_path):
    e = EMAILS[0]
    path = tmp_path / "v.npz"
    np.savez(path, ids=np.array([e["id"]]), masked__sha=np.array([text_sha(e)]),
             masked__clustering=np.ones((1, 4), dtype="float32"))
    m = PrecomputedBilge("clustering", path=path)
    m.prepare([e])
    with pytest.raises(BilgeUnavailable):
        m.prepare([dict(e, body=e["body"] + " değişti")])


def test_accuracy_baseline_reported():
    r = prf(set(), {("a", "b")}, n_pairs=10)
    assert r["accuracy_all_separate"] == 0.9 and r["f1"] == 0.0
