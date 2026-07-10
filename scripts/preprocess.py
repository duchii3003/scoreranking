from __future__ import annotations

import argparse
import ast
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd


def load_runtime_constants() -> Tuple[Dict[str, str], Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Read SUBJECTS / COMBOS / REGIONS from api/index.py so preprocess and API never drift."""
    api_path = Path(__file__).resolve().parents[1] / "api" / "index.py"
    tree = ast.parse(api_path.read_text(encoding="utf-8"))
    constants: Dict[str, Any] = {}
    wanted = {"SUBJECTS", "COMBOS", "REGIONS"}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in wanted:
            constants[node.target.id] = ast.literal_eval(node.value)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in wanted:
                    constants[target.id] = ast.literal_eval(node.value)
    missing = wanted - set(constants.keys())
    if missing:
        raise RuntimeError(f"Cannot load constants from api/index.py: {missing}")
    return constants["SUBJECTS"], constants["COMBOS"], constants["REGIONS"]


SUBJECTS, COMBOS, REGIONS = load_runtime_constants()
SCORE_COLUMNS = list(SUBJECTS.keys())
CANDIDATE_COLUMNS = ["sbd", "province_code", *SCORE_COLUMNS, "MON_NN"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build SQLite lookup database from exam-score CSV.")
    parser.add_argument("--csv", required=True, help="Path to source CSV, e.g. raw/diem_thi_tuoitre.csv")
    parser.add_argument("--out", default="data/scores.db", help="Output SQLite path")
    parser.add_argument("--chunksize", type=int, default=150_000, help="Pandas chunk size")
    parser.add_argument("--limit", type=int, default=0, help="Optional row limit for a small demo DB")
    return parser.parse_args()


def init_db(db_path: Path) -> sqlite3.Connection:
    if db_path.exists():
        db_path.unlink()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode = OFF")
    conn.execute("PRAGMA synchronous = OFF")
    conn.execute("PRAGMA temp_store = MEMORY")
    score_defs = ",\n".join([f"{col} REAL" for col in SCORE_COLUMNS])
    conn.executescript(
        f"""
        CREATE TABLE candidates (
            sbd TEXT PRIMARY KEY,
            province_code TEXT NOT NULL,
            {score_defs},
            MON_NN TEXT
        );

        CREATE TABLE stats (
            combo TEXT NOT NULL,
            region TEXT NOT NULL,
            score REAL NOT NULL,
            count INTEGER NOT NULL,
            PRIMARY KEY (combo, region, score)
        );

        CREATE INDEX idx_candidates_province ON candidates(province_code);
        CREATE INDEX idx_stats_combo_region_score ON stats(combo, region, score);
        """
    )
    return conn


def normalize_chunk(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [str(c).strip().replace("\ufeff", "") for c in df.columns]
    if "SOBAODANH" not in df.columns:
        raise ValueError("CSV must contain SOBAODANH column")
    df["sbd"] = df["SOBAODANH"].astype(str).str.replace(r"\D", "", regex=True).str.zfill(8)
    df["province_code"] = df["sbd"].str.slice(0, 2)
    for col in SCORE_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        else:
            df[col] = pd.NA
    if "MON_NN" not in df.columns:
        df["MON_NN"] = pd.NA
    else:
        df["MON_NN"] = df["MON_NN"].astype(str).str.strip().replace({"nan": pd.NA, "None": pd.NA, "": pd.NA})
    return df[CANDIDATE_COLUMNS]


def insert_candidates(conn: sqlite3.Connection, df: pd.DataFrame) -> None:
    clean = df.where(pd.notnull(df), None)
    rows = list(clean.itertuples(index=False, name=None))
    placeholders = ",".join(["?"] * len(CANDIDATE_COLUMNS))
    conn.executemany(
        f"INSERT OR REPLACE INTO candidates ({','.join(CANDIDATE_COLUMNS)}) VALUES ({placeholders})",
        rows,
    )


def update_stats(df: pd.DataFrame, counters: Dict[Tuple[str, str], Counter]) -> None:
    for combo, combo_def in COMBOS.items():
        subjects = combo_def["subjects"]
        valid = df.dropna(subset=subjects)
        if valid.empty:
            continue
        required_foreign = combo_def.get("foreign")
        if required_foreign:
            valid = valid.loc[valid["MON_NN"] == required_foreign]
            if valid.empty:
                continue
        combo_scores = valid[subjects].sum(axis=1).round(2)
        tmp = valid[["province_code"]].copy()
        tmp["combo_score"] = combo_scores
        for region, region_def in REGIONS.items():
            codes = region_def["codes"]
            region_scores = tmp.loc[tmp["province_code"].isin(codes), "combo_score"]
            if region_scores.empty:
                continue
            vc = region_scores.value_counts()
            counter = counters[(combo, region)]
            for score, count in vc.items():
                counter[float(score)] += int(count)


def insert_stats(conn: sqlite3.Connection, counters: Dict[Tuple[str, str], Counter]) -> None:
    rows = []
    for (combo, region), counter in counters.items():
        for score, count in sorted(counter.items()):
            rows.append((combo, region, float(score), int(count)))
    conn.executemany("INSERT INTO stats (combo, region, score, count) VALUES (?, ?, ?, ?)", rows)


def main() -> None:
    args = parse_args()
    csv_path = Path(args.csv)
    db_path = Path(args.out)
    if not csv_path.exists():
        raise FileNotFoundError(csv_path)
    conn = init_db(db_path)
    counters: Dict[Tuple[str, str], Counter] = defaultdict(Counter)
    print(f"Loaded {len(COMBOS)} combos from api/index.py")
    print(f"Reading {csv_path} ...")
    total = 0
    reader = pd.read_csv(csv_path, encoding="utf-8-sig", chunksize=args.chunksize, dtype={"SOBAODANH": str})
    for chunk_no, raw in enumerate(reader, start=1):
        if args.limit and total >= args.limit:
            break
        if args.limit and total + len(raw) > args.limit:
            raw = raw.iloc[: args.limit - total].copy()
        df = normalize_chunk(raw)
        insert_candidates(conn, df)
        update_stats(df, counters)
        total += len(df)
        conn.commit()
        print(f"  chunk {chunk_no}: {total:,} rows")
    print("Writing stats ...")
    insert_stats(conn, counters)
    conn.commit()
    conn.execute("VACUUM")
    conn.close()
    print(f"Done. Built {db_path} from {total:,} rows.")


if __name__ == "__main__":
    main()
