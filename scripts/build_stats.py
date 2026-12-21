"""Build per-province score histograms from the validated `candidates` table.

Every region (preset or user-defined) is a set of provinces, so the API only needs
histograms per province and adds them up on request. Scores are stored as integer
hundredths (`cents`) so totals stay exact.

Rebuild an existing database without the raw CSV:
    python scripts/build_stats.py --db data/scores.db
"""
from __future__ import annotations

import argparse
import ast
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def constants() -> dict:
    """Read the literal catalog from api/index.py without importing Flask."""
    tree = ast.parse((ROOT / "api" / "index.py").read_text(encoding="utf-8"))
    wanted = {"SUBJECTS", "COMBOS", "ADMIN_UNITS", "FOREIGN_LANGUAGE_OPTIONS"}
    return {
        node.target.id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in wanted
    }


C = constants()
SUBJECTS: dict = C["SUBJECTS"]
COMBOS: dict = C["COMBOS"]
ADMIN_UNITS: dict = C["ADMIN_UNITS"]
FOREIGN_LANGUAGE_OPTIONS: dict = C["FOREIGN_LANGUAGE_OPTIONS"]

SCHEMA = """
DROP TABLE IF EXISTS stats;
DROP TABLE IF EXISTS combo_stats;
DROP TABLE IF EXISTS subject_stats;
CREATE TABLE combo_stats(combo TEXT NOT NULL, province TEXT NOT NULL, cents INTEGER NOT NULL,
  count INTEGER NOT NULL CHECK(count > 0), PRIMARY KEY(combo, province, cents)) WITHOUT ROWID;
CREATE TABLE subject_stats(subject TEXT NOT NULL, province TEXT NOT NULL, cents INTEGER NOT NULL,
  count INTEGER NOT NULL CHECK(count > 0), PRIMARY KEY(subject, province, cents)) WITHOUT ROWID;
"""


def cents(column: str) -> str:
    # Each score is a multiple of 0.01, so adding rounded hundredths is exact.
    return f"CAST(ROUND({column} * 100) AS INTEGER)"


def build_stats(conn: sqlite3.Connection, log=print) -> None:
    conn.executescript(SCHEMA)
    for combo, definition in COMBOS.items():
        columns = definition["subjects"]
        where = " AND ".join(f"{column} IS NOT NULL" for column in columns)
        params: list = [combo]
        if definition.get("foreign"):
            where += " AND MON_NN = ?"
            params.append(definition["foreign"])
        conn.execute(
            f"""INSERT INTO combo_stats
                SELECT ?, province_code, {' + '.join(cents(c) for c in columns)} AS total, COUNT(*)
                FROM candidates WHERE {where} GROUP BY province_code, total""",
            params,
        )
        log(f"combo {combo} done")
    for subject in [*SUBJECTS, *FOREIGN_LANGUAGE_OPTIONS]:
        foreign = subject in FOREIGN_LANGUAGE_OPTIONS
        column = "NN" if foreign else subject
        conn.execute(
            f"""INSERT INTO subject_stats
                SELECT ?, province_code, {cents(column)} AS score, COUNT(*)
                FROM candidates WHERE {column} IS NOT NULL {'AND MON_NN = ?' if foreign else ''}
                GROUP BY province_code, score""",
            [subject, subject] if foreign else [subject],
        )
        log(f"subject {subject} done")
    conn.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "scores.db")
    args = parser.parse_args()
    tmp = args.db.with_suffix(".building.db")
    tmp.unlink(missing_ok=True)
    source = sqlite3.connect(f"file:{args.db.resolve().as_posix()}?mode=ro", uri=True)
    conn = sqlite3.connect(tmp)
    try:
        source.backup(conn)
        source.close()
        conn.execute("PRAGMA journal_mode=OFF")
        build_stats(conn)
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        conn.execute("VACUUM")
        conn.close()
        os.replace(tmp, args.db)
        print(f"Rebuilt {args.db} ({args.db.stat().st_size:,} bytes)")
    except Exception:
        conn.close()
        tmp.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    main()
