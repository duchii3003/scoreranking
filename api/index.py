from __future__ import annotations

import math
import os
import sqlite3
from contextlib import closing
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

from flask import Flask, jsonify, request

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("SCORES_DB_PATH", BASE_DIR / "data" / "scores.db"))

ADMIN_UNITS: Dict[str, str] = {
    "01": "Thành phố Hà Nội",
    "04": "Tỉnh Cao Bằng",
    "08": "Tỉnh Tuyên Quang",
    "11": "Tỉnh Điện Biên",
    "12": "Tỉnh Lai Châu",
    "14": "Tỉnh Sơn La",
    "15": "Tỉnh Lào Cai",
    "19": "Tỉnh Thái Nguyên",
    "20": "Tỉnh Lạng Sơn",
    "22": "Tỉnh Quảng Ninh",
    "24": "Tỉnh Bắc Ninh",
    "25": "Tỉnh Phú Thọ",
    "31": "Thành phố Hải Phòng",
    "33": "Tỉnh Hưng Yên",
    "37": "Tỉnh Ninh Bình",
    "38": "Tỉnh Thanh Hóa",
    "40": "Tỉnh Nghệ An",
    "42": "Tỉnh Hà Tĩnh",
    "44": "Tỉnh Quảng Trị",
    "46": "Thành phố Huế",
    "48": "Thành phố Đà Nẵng",
    "51": "Tỉnh Quảng Ngãi",
    "52": "Tỉnh Gia Lai",
    "56": "Tỉnh Khánh Hòa",
    "66": "Tỉnh Đắk Lắk",
    "68": "Tỉnh Lâm Đồng",
    "75": "Tỉnh Đồng Nai",
    "79": "Thành phố Hồ Chí Minh",
    "80": "Tỉnh Tây Ninh",
    "82": "Tỉnh Đồng Tháp",
    "86": "Tỉnh Vĩnh Long",
    "91": "Tỉnh An Giang",
    "92": "Thành phố Cần Thơ",
    "96": "Tỉnh Cà Mau",
    "99": "Cục Quân huấn - Nhà trường, Bộ Quốc phòng",
}

SUBJECTS: Dict[str, str] = {
    "TOAN": "Toán",
    "VA": "Ngữ văn",
    "LI": "Vật lý",
    "HO": "Hóa học",
    "SI": "Sinh học",
    "SU": "Lịch sử",
    "DI": "Địa lý",
    "KTPL": "GDKTPL",
    "TI": "Tin học",
    "CNCN": "Công nghệ công nghiệp",
    "CNNN": "Công nghệ nông nghiệp",
    "NN": "Ngoại ngữ",
}

FOREIGN_LANGUAGE_OPTIONS: Dict[str, str] = {
    "N1": "Tiếng Anh",
    "N2": "Tiếng Nga",
    "N3": "Tiếng Pháp",
    "N4": "Tiếng Trung",
    "N5": "Tiếng Đức",
    "N6": "Tiếng Nhật",
    "N7": "Tiếng Hàn",
}

# Các tổ hợp dưới đây ưu tiên các tổ hợp có thể tính được bằng các cột điểm trong file CSV.
# Những tổ hợp có Tiếng Anh sẽ yêu cầu MON_NN = N1 để tránh dùng nhầm điểm ngoại ngữ khác.
COMBOS: Dict[str, Dict[str, Any]] = {
    "D01": {"label": "D01 - Toán, Ngữ văn, Tiếng Anh", "subjects": ["TOAN", "VA", "NN"], "foreign": "N1"},
    "A00": {"label": "A00 - Toán, Vật lý, Hóa học", "subjects": ["TOAN", "LI", "HO"]},
    "A01": {"label": "A01 - Toán, Vật lý, Tiếng Anh", "subjects": ["TOAN", "LI", "NN"], "foreign": "N1"},
    "D07": {"label": "D07 - Toán, Hóa học, Tiếng Anh", "subjects": ["TOAN", "HO", "NN"], "foreign": "N1"},
    "B00": {"label": "B00 - Toán, Hóa học, Sinh học", "subjects": ["TOAN", "HO", "SI"]},
    "C00": {"label": "C00 - Ngữ văn, Lịch sử, Địa lý", "subjects": ["VA", "SU", "DI"]},
    "C01": {"label": "C01 - Ngữ văn, Toán, Vật lý", "subjects": ["VA", "TOAN", "LI"]},
    "D14": {"label": "D14 - Ngữ văn, Lịch sử, Tiếng Anh", "subjects": ["VA", "SU", "NN"], "foreign": "N1"},
    "D15": {"label": "D15 - Ngữ văn, Địa lý, Tiếng Anh", "subjects": ["VA", "DI", "NN"], "foreign": "N1"},
    "A02": {"label": "A02 - Toán, Vật lý, Sinh học", "subjects": ["TOAN", "LI", "SI"]},
    "C04": {"label": "C04 - Ngữ văn, Toán, Địa lý", "subjects": ["VA", "TOAN", "DI"]},
    "D10": {"label": "D10 - Toán, Địa lý, Tiếng Anh", "subjects": ["TOAN", "DI", "NN"], "foreign": "N1"},
    "B08": {"label": "B08 - Toán, Sinh học, Tiếng Anh", "subjects": ["TOAN", "SI", "NN"], "foreign": "N1"},
    "D08": {"label": "D08 - Toán, Sinh học, Tiếng Anh", "subjects": ["TOAN", "SI", "NN"], "foreign": "N1"},
    "D09": {"label": "D09 - Toán, Lịch sử, Tiếng Anh", "subjects": ["TOAN", "SU", "NN"], "foreign": "N1"},
    "X70": {"label": "X70 - Ngữ văn, Lịch sử, GDKTPL", "subjects": ["VA", "SU", "KTPL"]},
    "X01": {"label": "X01 - Ngữ văn, Toán, GDKTPL", "subjects": ["VA", "TOAN", "KTPL"]},
    "X78": {"label": "X78 - Ngữ văn, GDKTPL, Tiếng Anh", "subjects": ["VA", "KTPL", "NN"], "foreign": "N1"},
    "C02": {"label": "C02 - Toán, Ngữ văn, Hóa học", "subjects": ["TOAN", "VA", "HO"]},
    "X21": {"label": "X21 - Toán, Địa lý, GDKTPL", "subjects": ["TOAN", "DI", "KTPL"]},
    "A07": {"label": "A07 - Toán, Lịch sử, Địa lý", "subjects": ["TOAN", "SU", "DI"]},
    "C03": {"label": "C03 - Ngữ văn, Toán, Lịch sử", "subjects": ["VA", "TOAN", "SU"]},
    "B03": {"label": "B03 - Toán, Ngữ văn, Sinh học", "subjects": ["TOAN", "VA", "SI"]},
    "X25": {"label": "X25 - Toán, Tiếng Anh, GDKTPL", "subjects": ["TOAN", "NN", "KTPL"], "foreign": "N1"},
    "A04": {"label": "A04 - Toán, Vật lý, Địa lý", "subjects": ["TOAN", "LI", "DI"]},
    "X13": {"label": "X13 - Toán, Sinh học, GDKTPL", "subjects": ["TOAN", "SI", "KTPL"]},
    "X05": {"label": "X05 - Toán, Vật lý, GDKTPL", "subjects": ["TOAN", "LI", "KTPL"]},
    "D11": {"label": "D11 - Ngữ văn, Vật lý, Tiếng Anh", "subjects": ["VA", "LI", "NN"], "foreign": "N1"},
    "D13": {"label": "D13 - Ngữ văn, Sinh học, Tiếng Anh", "subjects": ["VA", "SI", "NN"], "foreign": "N1"},
    "A05": {"label": "A05 - Toán, Hóa học, Lịch sử", "subjects": ["TOAN", "HO", "SU"]},
    "A06": {"label": "A06 - Toán, Hóa học, Địa lý", "subjects": ["TOAN", "HO", "DI"]},
    "X17": {"label": "X17 - Toán, Lịch sử, GDKTPL", "subjects": ["TOAN", "SU", "KTPL"]},
    "B02": {"label": "B02 - Toán, Sinh học, Địa lý", "subjects": ["TOAN", "SI", "DI"]},
    "X09": {"label": "X09 - Toán, Hóa học, GDKTPL", "subjects": ["TOAN", "HO", "KTPL"]},
    "C05": {"label": "C05 - Ngữ văn, Vật lý, Hóa học", "subjects": ["VA", "LI", "HO"]},
    "D12": {"label": "D12 - Ngữ văn, Hóa học, Tiếng Anh", "subjects": ["VA", "HO", "NN"], "foreign": "N1"},
    "A03": {"label": "A03 - Toán, Vật lý, Lịch sử", "subjects": ["TOAN", "LI", "SU"]},
    "B01": {"label": "B01 - Toán, Lịch sử, Sinh học", "subjects": ["TOAN", "SU", "SI"]},
    "C06": {"label": "C06 - Ngữ văn, Vật lý, Sinh học", "subjects": ["VA", "LI", "SI"]},
    "C07": {"label": "C07 - Ngữ văn, Lịch sử, Vật lý", "subjects": ["VA", "SU", "LI"]},
    "X23": {"label": "X23 - Toán, Địa lý, Công nghệ công nghiệp", "subjects": ["TOAN", "DI", "CNCN"]},
    "C09": {"label": "C09 - Ngữ văn, Địa lý, Vật lý", "subjects": ["VA", "DI", "LI"]},
    "X24": {"label": "X24 - Toán, Địa lý, Công nghệ nông nghiệp", "subjects": ["TOAN", "DI", "CNNN"]},
    "C10": {"label": "C10 - Ngữ văn, Lịch sử, Hóa học", "subjects": ["VA", "SU", "HO"]},
    "C11": {"label": "C11 - Ngữ văn, Địa lý, Hóa học", "subjects": ["VA", "DI", "HO"]},
    "C12": {"label": "C12 - Ngữ văn, Lịch sử, Sinh học", "subjects": ["VA", "SU", "SI"]},
    "X58": {"label": "X58 - Ngữ văn, Vật lý, GDKTPL", "subjects": ["VA", "LI", "KTPL"]},
    "X62": {"label": "X62 - Ngữ văn, Hóa học, GDKTPL", "subjects": ["VA", "HO", "KTPL"]},
    "C08": {"label": "C08 - Ngữ văn, Hóa học, Sinh học", "subjects": ["VA", "HO", "SI"]},
    "C13": {"label": "C13 - Ngữ văn, Sinh học, Địa lý", "subjects": ["VA", "SI", "DI"]},
    "X74": {"label": "X74 - Ngữ văn, Địa lý, GDKTPL", "subjects": ["VA", "DI", "KTPL"]},
    "X02": {"label": "X02 - Toán, Ngữ văn, Tin học", "subjects": ["TOAN", "VA", "TI"], "aliases": ["K21", "TH6", "DK", "F01", "TH3"]},
    "X06": {"label": "X06 - Toán, Vật lý, Tin học", "subjects": ["TOAN", "LI", "TI"], "aliases": ["A0T", "GT1", "TH1"]},
    "X26": {"label": "X26 - Toán, Tiếng Anh, Tin học", "subjects": ["TOAN", "NN", "TI"], "foreign": "N1", "aliases": ["K01"]},
    "X07": {"label": "X07 - Toán, Vật lý, Công nghệ công nghiệp", "subjects": ["TOAN", "LI", "CNCN"], "aliases": ["A0C", "TH4"]},
    "X08": {"label": "X08 - Toán, Vật lý, Công nghệ nông nghiệp", "subjects": ["TOAN", "LI", "CNNN"]},
}

PROVINCE_CODES_ONLY = [code for code in ADMIN_UNITS.keys() if code != "99"]
REGIONS: Dict[str, Dict[str, Any]] = {
    "all": {"label": "Toàn quốc - 34 tỉnh/thành", "codes": ["01", "04", "08", "11", "12", "14", "15", "19", "20", "22", "24", "25", "31", "33", "37", "38", "40", "42", "44", "46", "48", "51", "52", "56", "66", "68", "75", "79", "80", "82", "86", "91", "92", "96"]},
    "all_with_99": {"label": "Toàn bộ dữ liệu - gồm mã 99 nếu có", "codes": ["01", "04", "08", "11", "12", "14", "15", "19", "20", "22", "24", "25", "31", "33", "37", "38", "40", "42", "44", "46", "48", "51", "52", "56", "66", "68", "75", "79", "80", "82", "86", "91", "92", "96", "99"]},
    "south_from_danang": {
        "label": "Từ Đà Nẵng trở vào",
        "codes": ["48", "51", "52", "56", "66", "68", "75", "79", "80", "82", "86", "91", "92", "96"],
    },
    "south": {
        "label": "Miền Nam",
        "codes": ["75", "79", "80", "82", "86", "91", "92", "96"],
    },
    "east_south": {"label": "Đông Nam Bộ mới", "codes": ["75", "79", "80"]},
    "dong_nai": {"label": "Đồng Nai", "codes": ["75"]},
    "hcm": {"label": "TP.HCM", "codes": ["79"]},
    "tay_ninh": {"label": "Tây Ninh", "codes": ["80"]},
}

REGIONS.update({f"province_{code}": {"label": name, "codes": [code]} for code, name in ADMIN_UNITS.items() if code not in {"99", "75", "79", "80"}})
SCORE_COLUMNS = list(SUBJECTS.keys())
SUBJECT_DISTRIBUTION_OPTIONS = {**SUBJECTS, **FOREIGN_LANGUAGE_OPTIONS}
MAX_SUBJECT_REGIONS = 6


@lru_cache(maxsize=len(SUBJECT_DISTRIBUTION_OPTIONS))
def subject_counts_by_province(subject: str) -> dict[str, dict[int, int]]:
    foreign = subject in FOREIGN_LANGUAGE_OPTIONS
    column = "NN" if foreign else subject
    # The endpoint validates subject against the known score columns and language codes.
    language_filter = "AND MON_NN = ?" if foreign else ""
    with closing(get_conn()) as conn:
        rows = conn.execute(
            f"""SELECT province_code, CAST(ROUND({column} * 100) AS INTEGER) AS bucket, COUNT(*)
                FROM candidates
                WHERE {column} IS NOT NULL {language_filter}
                GROUP BY province_code, bucket""",
            (subject,) if foreign else (),
        ).fetchall()
    counts: dict[str, dict[int, int]] = {}
    for province, bucket, count in rows:
        counts.setdefault(province, {})[bucket] = count
    return counts


def get_conn() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found at {DB_PATH}. Run scripts/preprocess.py first.")
    conn = sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def error(message: str, status: int = 400):
    response = jsonify({"ok": False, "error": message})
    response.status_code = status
    return response


def normalize_sbd(value: Any) -> str:
    return str(value or "").strip() if str(value or "").strip().isascii() and str(value or "").strip().isdigit() else ""


def validate_combo_region(combo: str, region: str):
    combo = (combo or "").upper().strip()
    region = (region or "").strip()
    if combo not in COMBOS:
        return None, None, f"Tổ hợp không hợp lệ: {combo}"
    if region not in REGIONS:
        return None, None, f"Khu vực không hợp lệ: {region}"
    return combo, region, None


def row_to_candidate(row: sqlite3.Row | None) -> Dict[str, Any] | None:
    if row is None:
        return None
    scores = {col: row[col] for col in SCORE_COLUMNS if row[col] is not None}
    province_code = row["province_code"]
    mon_nn = row["MON_NN"]
    return {
        "sbd": row["sbd"],
        "provinceCode": province_code,
        "provinceName": ADMIN_UNITS.get(province_code, "Không xác định"),
        "scores": scores,
        "foreignLanguageCode": mon_nn,
        "foreignLanguageName": FOREIGN_LANGUAGE_OPTIONS.get(mon_nn or "", mon_nn),
    }


def get_candidate(sbd: str) -> Dict[str, Any] | None:
    with closing(get_conn()) as conn:
        row = conn.execute("SELECT * FROM candidates WHERE sbd = ?", (sbd,)).fetchone()
    return row_to_candidate(row)


def combo_subject_labels(combo: str) -> List[str]:
    return [FOREIGN_LANGUAGE_OPTIONS.get(COMBOS[combo].get("foreign"), SUBJECTS[subject]) if subject == "NN" else SUBJECTS[subject] for subject in COMBOS[combo]["subjects"]]


def combo_score(candidate_scores: Dict[str, Any], combo: str, foreign_code: str | None = None) -> Tuple[float | None, List[str], Dict[str, float], str | None]:
    combo_def = COMBOS[combo]
    required_foreign = combo_def.get("foreign")
    if required_foreign and foreign_code and foreign_code != required_foreign:
        required_name = FOREIGN_LANGUAGE_OPTIONS.get(required_foreign, required_foreign)
        actual_name = FOREIGN_LANGUAGE_OPTIONS.get(foreign_code, foreign_code)
        return None, [], {}, f"Tổ hợp {combo} yêu cầu {required_name}, thí sinh đăng ký {actual_name}."
    if required_foreign and not foreign_code:
        return None, [], {}, f"Tổ hợp {combo} yêu cầu ngoại ngữ {FOREIGN_LANGUAGE_OPTIONS.get(required_foreign, required_foreign)}."

    missing: List[str] = []
    used: Dict[str, float] = {}
    total = 0.0
    for subject in combo_def["subjects"]:
        value = candidate_scores.get(subject)
        if value is None or value == "":
            missing.append(subject)
        else:
            num = float(value)
            used[subject] = num
            total += num
    if missing:
        return None, missing, used, None
    return round(total + 1e-9, 2), [], used, None


def validated_score(value: Any, maximum: int) -> float:
    if isinstance(value, bool):
        raise ValueError("invalid score")
    try:
        number = Decimal(str(value))
        if not number.is_finite() or not 0 <= number <= maximum or number != number.quantize(Decimal("0.01")):
            raise ValueError("invalid score")
        return float(number)
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("invalid score") from None


def compute_rank(combo: str, region: str, score: float) -> Dict[str, Any]:
    score = validated_score(score, 30)
    with closing(get_conn()) as conn:
        total, higher, equal, lower = conn.execute(
            """SELECT COALESCE(SUM(count),0),
                      COALESCE(SUM(CASE WHEN score > ? THEN count ELSE 0 END),0),
                      COALESCE(SUM(CASE WHEN score = ? THEN count ELSE 0 END),0),
                      COALESCE(SUM(CASE WHEN score < ? THEN count ELSE 0 END),0)
               FROM stats WHERE combo = ? AND region = ?""",
            (score, score, score, combo, region),
        ).fetchone()

    if total == 0:
        return {
            "total": 0,
            "higher": 0,
            "equal": 0,
            "lower": 0,
            "rankBest": None,
            "rankWorst": None,
            "topBestPercent": None,
            "topWorstPercent": None,
            "betterThanPercent": None,
            "isInsertion": False,
            "topBestRaw": None,
        }

    rank_best = higher + 1
    rank_worst = higher + max(equal, 1)
    denominator = total if equal else total + 1
    return {
        "total": total,
        "higher": higher,
        "equal": equal,
        "lower": lower,
        "rankBest": rank_best,
        "rankWorst": rank_worst,
        "topBestPercent": round(rank_best / denominator * 100, 4),
        "topWorstPercent": round(rank_worst / denominator * 100, 4),
        "betterThanPercent": round(lower / total * 100, 4),
        "isInsertion": equal == 0,
        "topBestRaw": rank_best / denominator * 100,
        "rankDenominator": denominator,
    }


@lru_cache(maxsize=512)
def combo_frequencies(combo: str, region: str):
    with closing(get_conn()) as conn:
        rows = conn.execute(
            "SELECT score, count FROM stats WHERE combo = ? AND region = ? ORDER BY score",
            (combo, region),
        ).fetchall()

    return [(row["score"], row["count"]) for row in rows]


@lru_cache(maxsize=512)
def get_chart_bins(combo: str, region: str, bucket_size: float = 0.25) -> List[Dict[str, Any]]:
    bucket: Dict[float, int] = {}
    for score, count in combo_frequencies(combo, region):
        bucketed = round(math.floor((score + 1e-9) / bucket_size) * bucket_size, 2)
        bucket[bucketed] = bucket.get(bucketed, 0) + count

    bins = []
    steps = int(round(30 / bucket_size))
    for i in range(steps + 1):
        score = round(i * bucket_size, 2)
        bins.append({"score": score, "count": bucket.get(score, 0)})
    return bins


def all_possible_results(scores: Dict[str, Any], foreign_code: str | None, region: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for combo_code, combo_def in COMBOS.items():
        score, missing, used_scores, reason = combo_score(scores, combo_code, foreign_code)
        if reason or missing or score is None:
            continue
        rank = compute_rank(combo_code, region, score)
        results.append(
            {
                "combo": {"code": combo_code, **combo_def, "subjectLabels": combo_subject_labels(combo_code)},
                "usedScores": used_scores,
                "score": score,
                "rank": rank,
            }
        )
    results.sort(key=lambda item: (item["rank"].get("topBestPercent") is None, item["rank"]["topBestRaw"] if item["rank"]["topBestRaw"] is not None else float("inf"), -item["score"], item["combo"]["code"]))
    return results


@app.get("/api/health")
def health():
    return jsonify({"ok": DB_PATH.exists(), "dbExists": DB_PATH.exists()}), (200 if DB_PATH.exists() else 503)


@lru_cache(maxsize=1)
def dataset_metadata():
    with closing(get_conn()) as conn:
        return dict(conn.execute("SELECT key,value FROM metadata").fetchall())


@app.get("/api/meta")
def meta():
    return jsonify(
        {
            "ok": True,
            "adminUnits": ADMIN_UNITS,
            "subjects": SUBJECTS,
            "foreignLanguageOptions": FOREIGN_LANGUAGE_OPTIONS,
            "combos": COMBOS,
            "regions": REGIONS,
            "dataset": dataset_metadata(),
        }
    )


@app.get("/api/candidate")
def candidate_endpoint():
    sbd = normalize_sbd(request.args.get("sbd", ""))
    if len(sbd) != 8:
        return error("Vui lòng nhập số báo danh gồm 8 chữ số.")
    candidate = get_candidate(sbd)
    if not candidate:
        return error("Không tìm thấy số báo danh trong dữ liệu.", 404)
    return jsonify({"ok": True, "candidate": candidate})


@app.get("/api/distribution")
def distribution_endpoint():
    combo, region, validation_error = validate_combo_region(request.args.get("combo", ""), request.args.get("region", ""))
    if validation_error:
        return error(validation_error)
    chart_bins = get_chart_bins(combo, region)
    total = sum(int(item["count"]) for item in chart_bins)
    return jsonify({
        "ok": True,
        "combo": {"code": combo, **COMBOS[combo], "subjectLabels": combo_subject_labels(combo)},
        "region": {"code": region, **REGIONS[region]},
        "total": total,
        "frequencies": combo_frequencies(combo, region),
        "chartBins": chart_bins,
    })


@app.get("/api/subject-distribution")
def subject_distribution_endpoint():
    subject = request.args.get("subject", "").strip().upper()
    regions = request.args.getlist("region") or ["all"]
    if subject not in SUBJECT_DISTRIBUTION_OPTIONS:
        return error("Môn thi không hợp lệ.")
    if len(regions) > MAX_SUBJECT_REGIONS or len(set(regions)) != len(regions):
        return error(f"Chọn tối đa {MAX_SUBJECT_REGIONS} phạm vi khác nhau.")
    if any(region not in REGIONS for region in regions):
        return error("Phạm vi phổ điểm không hợp lệ.")

    counts = subject_counts_by_province(subject)
    distributions = []
    for region in regions:
        exact = {}
        totals = [0] * 41
        for province in REGIONS[region]["codes"]:
            for cents, count in counts.get(province, {}).items():
                totals[cents // 25] += count
                exact[cents] = exact.get(cents, 0) + count
        distributions.append({
            "region": {"code": region, **REGIONS[region]},
            "total": sum(totals),
            "frequencies": [(cents / 100, count) for cents, count in sorted(exact.items())],
            "chartBins": [{"score": index / 4, "count": count} for index, count in enumerate(totals)],
        })
    return jsonify({
        "ok": True,
        "subject": {"code": subject, "label": SUBJECT_DISTRIBUTION_OPTIONS[subject]},
        "distributions": distributions,
    })


@app.get("/api/rank")
def rank_endpoint():
    combo, region, validation_error = validate_combo_region(request.args.get("combo", ""), request.args.get("region", ""))
    if validation_error:
        return error(validation_error)
    try:
        score = validated_score(request.args.get("score", ""), 30)
    except ValueError:
        return error("Điểm tổ hợp không hợp lệ.")
    rank = compute_rank(combo, region, score)
    chart_bins = get_chart_bins(combo, region)
    return jsonify({"ok": True, "combo": combo, "region": region, "score": score, "rank": rank, "chartBins": chart_bins})


@app.get("/api/analyze")
def analyze_endpoint():
    combo, region, validation_error = validate_combo_region(request.args.get("combo", ""), request.args.get("region", ""))
    if validation_error:
        return error(validation_error)
    sbd = normalize_sbd(request.args.get("sbd", ""))
    if len(sbd) != 8:
        return error("Vui lòng nhập số báo danh gồm 8 chữ số.")
    candidate = get_candidate(sbd)
    if not candidate:
        return error("Không tìm thấy số báo danh trong dữ liệu.", 404)
    score, missing, used_scores, reason = combo_score(candidate["scores"], combo, candidate.get("foreignLanguageCode"))
    if reason:
        return error(reason)
    if missing:
        labels = [SUBJECTS.get(subject, subject) for subject in missing]
        return error(f"Thí sinh thiếu điểm môn: {', '.join(labels)}. Không thể tính tổ hợp {combo}.")
    rank = compute_rank(combo, region, score)
    chart_bins = get_chart_bins(combo, region)
    return jsonify(
        {
            "ok": True,
            "candidate": candidate,
            "combo": {"code": combo, **COMBOS[combo], "subjectLabels": combo_subject_labels(combo)},
            "region": {"code": region, **REGIONS[region]},
            "usedScores": used_scores,
            "score": score,
            "rank": rank,
            "chartBins": chart_bins,
        }
    )


@app.get("/api/analyze-all")
def analyze_all_endpoint():
    region = (request.args.get("region", "") or "east_south").strip()
    if region not in REGIONS:
        return error(f"Khu vực không hợp lệ: {region}")
    sbd = normalize_sbd(request.args.get("sbd", ""))
    if len(sbd) != 8:
        return error("Vui lòng nhập số báo danh gồm 8 chữ số.")
    candidate = get_candidate(sbd)
    if not candidate:
        return error("Không tìm thấy số báo danh trong dữ liệu.", 404)
    results = all_possible_results(candidate["scores"], candidate.get("foreignLanguageCode"), region)
    selected_combo = (request.args.get("selectedCombo") or "").upper().strip()
    selected = None
    if selected_combo:
        selected = next((item for item in results if item["combo"]["code"] == selected_combo), None)
    if selected is None and results:
        selected = results[0]
    chart_bins = get_chart_bins(selected["combo"]["code"], region) if selected else []
    return jsonify(
        {
            "ok": True,
            "candidate": candidate,
            "region": {"code": region, **REGIONS[region]},
            "results": results,
            "selected": selected,
            "chartBins": chart_bins,
        }
    )


@app.post("/api/manual-all")
def manual_all_endpoint():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error("Dữ liệu nhập không hợp lệ.")
    region = payload.get("region") or "east_south"
    if not isinstance(region, str):
        return error("Khu vực không hợp lệ.")
    region = region.strip()
    if region not in REGIONS:
        return error(f"Khu vực không hợp lệ: {region}")
    raw_scores = payload.get("scores") or {}
    if not isinstance(raw_scores, dict) or set(raw_scores) - set(SCORE_COLUMNS):
        return error("Danh sách môn không hợp lệ.")
    scores: Dict[str, float] = {}
    for subject in SCORE_COLUMNS:
        value = raw_scores.get(subject)
        if value is None or value == "":
            continue
        try:
            scores[subject] = validated_score(value, 10)
        except (TypeError, ValueError):
            return error(f"Điểm môn {SUBJECTS.get(subject, subject)} không hợp lệ.")
    foreign_code = payload.get("foreignLanguageCode") or None
    if foreign_code is not None and (not isinstance(foreign_code, str) or foreign_code not in FOREIGN_LANGUAGE_OPTIONS):
        return error("Mã ngoại ngữ không hợp lệ.")
    if "NN" in scores and not foreign_code:
        return error("Vui lòng chọn ngoại ngữ đã thi.")
    results = all_possible_results(scores, foreign_code, region)
    selected_combo = payload.get("selectedCombo") or ""
    if not isinstance(selected_combo, str):
        return error("Tổ hợp không hợp lệ.")
    selected_combo = selected_combo.upper().strip()
    selected = None
    if selected_combo:
        selected = next((item for item in results if item["combo"]["code"] == selected_combo), None)
    if selected is None and results:
        selected = results[0]
    chart_bins = get_chart_bins(selected["combo"]["code"], region) if selected else []
    return jsonify({"ok": True, "region": {"code": region, **REGIONS[region]}, "results": results, "selected": selected, "chartBins": chart_bins, "scores": scores, "foreignLanguageCode": foreign_code})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=True)
