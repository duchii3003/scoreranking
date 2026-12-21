# ScoreRanking V5 — build verification

- DB: `scripts/build_stats.py` rebuilt per-province histograms from the validated `candidates` table (1,207,803 rows); SQLite integrity_check PASS; old region table `stats` dropped (DB 78.1 MB → 72.3 MB).
- Independent check (`tests/verify_database.py --legacy <V4 DB>`): one Python pass over all candidates equals `combo_stats` (1,986 combo×province histograms) and `subject_stats` (582 subject×province histograms); all 55 V4 combos equal the V4 nationwide `stats` table exactly.
- API tests: `python -m unittest discover -s tests -p 'test_*.py'` — 15 PASS (subject/combo counts vs raw SQL incl. =10, ≥8, <5; custom scope = sum of provinces; language combos; invalid input; ranking invariants; no-store on personal endpoints).
- Browser QA (Playwright Chromium, real Flask + Chart.js): default view, region comparison for D01, URL state and reload, filters (≥ 27 vs API, = max, range validation, Toán = 10 → 4,208, Toán ≤ 1 → 253), cumulative mode, 8-series limit, custom region dialog + persistence, zoom dialog + Esc, manual ranking + quick scope chips + jump to spectrum, mobile 390 px deep link without horizontal overflow, favicon served. No console errors.
- Cold timing (local): first subject spectrum 6.1 s (V4, full scan) → indexed per-province lookup, all API tests 2 s total.
- NOT VERIFIED: Vercel runtime until deployed; data usage rights and privacy of `/api/candidate` remain as stated in README.
