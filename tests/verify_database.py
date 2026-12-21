"""Independent check of combo_stats/subject_stats: one Python pass over candidates, no SQL aggregation.

    python tests/verify_database.py [--legacy path/to/old_scores.db]

--legacy also compares the nationwide totals with the old `stats` table (region 'all').
"""
from __future__ import annotations

import argparse
import collections
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_stats import COMBOS, FOREIGN_LANGUAGE_OPTIONS, SUBJECTS  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("--db", type=Path, default=ROOT / "data" / "scores.db")
parser.add_argument("--legacy", type=Path)
args = parser.parse_args()

conn = sqlite3.connect(f"file:{args.db.resolve().as_posix()}?mode=ro", uri=True)
assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
manifest = json.loads((ROOT / "data" / "manifest_2026.json").read_text(encoding="utf-8"))
total = conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0]
assert total == int(manifest["candidate_count"])
assert dict(conn.execute("SELECT province_code, COUNT(*) FROM candidates GROUP BY 1")) == manifest["province_counts"]
assert dict(conn.execute("SELECT MON_NN, COUNT(*) FROM candidates WHERE MON_NN IS NOT NULL GROUP BY 1")) == manifest["foreign_counts"]

columns = list(SUBJECTS)
combo_hist: dict = collections.defaultdict(collections.Counter)
subject_hist: dict = collections.defaultdict(collections.Counter)
combo_defs = [(code, [columns.index(s) for s in d["subjects"]], d.get("foreign")) for code, d in COMBOS.items()]
for row in conn.execute(f"SELECT province_code, MON_NN, {', '.join(columns)} FROM candidates"):
    province, language, scores = row[0], row[1], row[2:]
    for index, column in enumerate(columns):
        if scores[index] is not None:
            subject_hist[column, province][round(scores[index] * 100)] += 1
    if scores[columns.index("NN")] is not None:
        subject_hist[language, province][round(scores[columns.index("NN")] * 100)] += 1
    for code, indexes, foreign in combo_defs:
        if foreign and language != foreign:
            continue
        values = [scores[i] for i in indexes]
        if None not in values:
            combo_hist[code, province][round(sum(values) * 100)] += 1


def stored(table: str, key: str) -> dict:
    out: dict = collections.defaultdict(collections.Counter)
    for code, province, cents, count in conn.execute(f"SELECT {key}, province, cents, count FROM {table}"):
        out[code, province][cents] = count
    return out


assert stored("combo_stats", "combo") == combo_hist, "combo_stats mismatch"
assert stored("subject_stats", "subject") == subject_hist, "subject_stats mismatch"
expected_subjects = set(SUBJECTS) | set(FOREIGN_LANGUAGE_OPTIONS)
assert {s for s, _ in subject_hist} <= expected_subjects

legacy_checked = 0
if args.legacy:
    old = sqlite3.connect(f"file:{args.legacy.resolve().as_posix()}?mode=ro", uri=True)
    for code in COMBOS:
        old_rows = {round(score * 100): count for score, count in old.execute("SELECT score, count FROM stats WHERE combo=? AND region='all'", (code,))}
        if not old_rows:
            continue
        nationwide = collections.Counter()
        for (combo, _), counter in combo_hist.items():
            if combo == code:
                nationwide.update(counter)
        assert dict(nationwide) == old_rows, code
        legacy_checked += 1

print(json.dumps({
    "candidate_count": total,
    "combo_province_histograms": len(combo_hist),
    "subject_province_histograms": len(subject_hist),
    "legacy_nationwide_combos_matched": legacy_checked,
    "integrity": "ok",
}, ensure_ascii=False))
