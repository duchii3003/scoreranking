# ScoreRanking V4 — build verification

- Source CSV: `ketqua_diemthi.csv`; SHA-256 recorded in `data/manifest_2026.json`.
- Source app: extracted from user-provided `scoreranking.rar`; source structure retained.
- Import: PASS, 1,207,803 unique rows, 34 provinces, N1–N7, valid score ranges and decimal precision, valid SBD prefixes, no mismatched foreign code/score. Council 99: no records.
- SQLite integrity_check: PASS.
- Independent SQL distributions: PASS 2,184/2,184 combination/scope pairs, 359,964 non-empty histogram rows.
- Ranking and chart-bin sum checks: PASS 2,184/2,184 pairs at score 24.10; invalid values and English-only filter: PASS using Flask import shim, real SQLite.
- Python compile and Node JavaScript syntax: PASS.
- Chromium DOM smoke: PASS using actual backend functions/SQLite through an in-process bridge, mocked Chart.js; default compare tab, three default combos, 39 scopes, filtered checkbox persistence, province change, modal open/close, manual ranking, snapshot consistency, fixed best combo, clear selection, mobile width.
- NOT VERIFIED: Flask HTTP runtime and real Chart.js rendering (dependencies unavailable offline); Vercel preview/production deploy not performed. `tests/test_api.py` included for real Flask runtime testing.
- Dataset coverage is relative to supplied CSV, not a claim of official complete data; no verified post-review scores, no council 99. GDCD interpreted as KTPL based on source schema. Confirm data usage rights and privacy protections before publishing.
