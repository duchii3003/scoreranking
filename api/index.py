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

# The literal dictionaries below (annotated assignments) are also read by
# scripts/build_stats.py through `ast`, so keep them as plain literals.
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
    "NN": "Ngoại ngữ (mọi thứ tiếng)",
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

# A combo containing NN only counts candidates whose MON_NN equals "foreign".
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
    "D08": {"label": "D08 - Toán, Sinh học, Tiếng Anh", "subjects": ["TOAN", "SI", "NN"], "foreign": "N1", "aliases": ["B08"]},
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
    "D02": {"label": "D02 - Toán, Ngữ văn, Tiếng Nga", "subjects": ["TOAN", "VA", "NN"], "foreign": "N2"},
    "D03": {"label": "D03 - Toán, Ngữ văn, Tiếng Pháp", "subjects": ["TOAN", "VA", "NN"], "foreign": "N3"},
    "D04": {"label": "D04 - Toán, Ngữ văn, Tiếng Trung", "subjects": ["TOAN", "VA", "NN"], "foreign": "N4"},
    "D05": {"label": "D05 - Toán, Ngữ văn, Tiếng Đức", "subjects": ["TOAN", "VA", "NN"], "foreign": "N5"},
    "D06": {"label": "D06 - Toán, Ngữ văn, Tiếng Nhật", "subjects": ["TOAN", "VA", "NN"], "foreign": "N6"},
    "DD2": {"label": "DD2 - Toán, Ngữ văn, Tiếng Hàn", "subjects": ["TOAN", "VA", "NN"], "foreign": "N7"},
}

PROVINCES: List[str] = [code for code in ADMIN_UNITS if code != "99"]

# Six socio-economic regions after the 2025 merge (34 provinces), plus macro groups.
_TDMNPB = ["04", "08", "11", "12", "14", "15", "19", "20", "25"]
_DBSH = ["01", "22", "24", "31", "33", "37"]
_BTB_DHMT = ["38", "40", "42", "44", "46", "48", "51", "56"]
_TAY_NGUYEN = ["52", "66", "68"]
_DONG_NAM_BO = ["75", "79", "80"]
_DBSCL = ["82", "86", "91", "92", "96"]

PRESET_REGIONS: Dict[str, Dict[str, Any]] = {
    "all": {"label": "Toàn quốc", "group": "Toàn quốc", "codes": PROVINCES},
    "mien_bac": {"label": "Miền Bắc", "group": "Miền", "codes": _TDMNPB + _DBSH},
    "mien_trung": {"label": "Miền Trung & Tây Nguyên", "group": "Miền", "codes": _BTB_DHMT + _TAY_NGUYEN},
    "mien_nam": {"label": "Miền Nam", "group": "Miền", "codes": _DONG_NAM_BO + _DBSCL},
    "tu_da_nang": {"label": "Từ Đà Nẵng trở vào", "group": "Miền", "codes": ["48", "51", "56"] + _TAY_NGUYEN + _DONG_NAM_BO + _DBSCL},
    "tdmnpb": {"label": "Trung du & miền núi phía Bắc", "group": "Vùng", "codes": _TDMNPB},
    "dbsh": {"label": "Đồng bằng sông Hồng", "group": "Vùng", "codes": _DBSH},
    "btb_dhmt": {"label": "Bắc Trung Bộ & DH miền Trung", "group": "Vùng", "codes": _BTB_DHMT},
    "tay_nguyen": {"label": "Tây Nguyên", "group": "Vùng", "codes": _TAY_NGUYEN},
    "dong_nam_bo": {"label": "Đông Nam Bộ", "group": "Vùng", "codes": _DONG_NAM_BO},
    "dbscl": {"label": "Đồng bằng sông Cửu Long", "group": "Vùng", "codes": _DBSCL},
}

SCORE_COLUMNS = list(SUBJECTS.keys())
SPECTRUM_SUBJECTS = {**SUBJECTS, **FOREIGN_LANGUAGE_OPTIONS}
MAX_SERIES = 8
TOP_PERCENTS = (1, 5, 10, 25, 50)


def short_name(code: str) -> str:
    if code == "79":
        return "TP.HCM"
    name = ADMIN_UNITS[code]
    for prefix in ("Thành phố ", "Tỉnh "):
        if name.startswith(prefix):
            return name[len(prefix):]
    return name


def get_conn() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found at {DB_PATH}. Run scripts/preprocess.py first.")
    conn = sqlite3.connect(DB_PATH.resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


class BadRequest(ValueError):
    pass


@app.errorhandler(BadRequest)
def bad_request(exc: BadRequest):
    response = jsonify({"ok": False, "error": str(exc)})
    response.status_code = 400
    return response


def error(message: str, status: int = 400):
    response = jsonify({"ok": False, "error": message})
    response.status_code = status
    return response


def public_cache(response, seconds: int = 3600):
    """Aggregates are static per dataset: let the CDN keep them."""
    response.headers["Cache-Control"] = f"public, max-age={seconds}, s-maxage=86400"
    return response


def private(response):
    response.headers["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------- scopes

def resolve_scope(token: Any) -> Dict[str, Any]:
    """`all`/`mien_bac`/... presets, `p01` single province, or `c:01,79` custom set."""
    if not isinstance(token, str) or not token.strip():
        raise BadRequest("Thiếu phạm vi so sánh.")
    token = token.strip()
    if token in PRESET_REGIONS:
        preset = PRESET_REGIONS[token]
        return {"key": token, "label": preset["label"], "codes": list(preset["codes"])}
    if token.startswith("p") and token[1:] in PROVINCES:
        return {"key": token, "label": short_name(token[1:]), "codes": [token[1:]]}
    if token.startswith("c:"):
        codes = [code.strip() for code in token[2:].split(",") if code.strip()]
        if not codes or len(set(codes)) != len(codes) or any(code not in PROVINCES for code in codes):
            raise BadRequest("Khu vực tùy chọn không hợp lệ.")
        codes = sorted(codes)
        names = [short_name(code) for code in codes]
        label = ", ".join(names) if len(names) <= 3 else f"{', '.join(names[:2])} +{len(names) - 2} tỉnh"
        return {"key": "c:" + ",".join(codes), "label": label, "codes": codes}
    raise BadRequest(f"Phạm vi không hợp lệ: {token}")


# ---------------------------------------------------------------- histograms

@lru_cache(maxsize=2048)
def histogram(kind: str, code: str, codes: Tuple[str, ...]) -> Tuple[Tuple[int, int], ...]:
    """Exact (cents, count) pairs, ascending, summed over the given provinces."""
    table, column = ("combo_stats", "combo") if kind == "combo" else ("subject_stats", "subject")
    placeholders = ",".join("?" for _ in codes)
    with closing(get_conn()) as conn:
        rows = conn.execute(
            f"""SELECT cents, SUM(count) FROM {table}
                WHERE {column} = ? AND province IN ({placeholders})
                GROUP BY cents ORDER BY cents""",
            (code, *codes),
        ).fetchall()
    return tuple((int(cents), int(count)) for cents, count in rows)


def chart_bins(freq: Tuple[Tuple[int, int], ...], max_points: int) -> List[int]:
    """Counts per 0.25-point bin; bin i covers [i/4, (i+1)/4), the last bin is the maximum."""
    bins = [0] * (max_points * 4 + 1)
    for cents, count in freq:
        bins[cents // 25] += count
    return bins


def weighted_median(pairs: List[Tuple[float, int]], total: int) -> float:
    targets = ((total - 1) // 2, total // 2)
    seen, acc = 0, 0.0
    for value, count in pairs:
        for target in targets:
            if seen <= target < seen + count:
                acc += value
        seen += count
    return acc / 2


def summarize(freq: Tuple[Tuple[int, int], ...]) -> Dict[str, Any] | None:
    total = sum(count for _, count in freq)
    if not total:
        return None
    mean = sum(cents * count for cents, count in freq) / total / 100
    variance = sum(count * (cents / 100 - mean) ** 2 for cents, count in freq) / total
    peak = max(count for _, count in freq)
    tops: Dict[str, float] = {}
    for percent in TOP_PERCENTS:
        target, seen = math.ceil(total * percent / 100), 0
        for cents, count in reversed(freq):
            seen += count
            if seen >= target:
                tops[str(percent)] = cents / 100
                break
    return {
        "mean": round(mean, 4),
        "median": weighted_median([(cents / 100, count) for cents, count in freq], total),
        "std": round(math.sqrt(variance), 4),
        "min": freq[0][0] / 100,
        "max": freq[-1][0] / 100,
        "modes": [cents / 100 for cents, count in freq if count == peak][:3],
        "tops": tops,
    }


def item_info(kind: str, code: str) -> Dict[str, Any]:
    if kind == "combo":
        return {"code": code, "label": COMBOS[code]["label"], "short": code, "subjects": combo_subject_labels(code)}
    return {"code": code, "label": SPECTRUM_SUBJECTS[code], "short": SPECTRUM_SUBJECTS[code]}


def series_payload(kind: str, code: str, scope: Dict[str, Any]) -> Dict[str, Any]:
    freq = histogram(kind, code, tuple(scope["codes"]))
    max_points = 30 if kind == "combo" else 10
    return {
        "item": item_info(kind, code),
        "scope": scope,
        "total": sum(count for _, count in freq),
        "frequencies": [[cents / 100, count] for cents, count in freq],
        "bins": chart_bins(freq, max_points),
        "summary": summarize(freq),
    }


# ---------------------------------------------------------------- ranking

def combo_subject_labels(combo: str) -> List[str]:
    definition = COMBOS[combo]
    return [FOREIGN_LANGUAGE_OPTIONS[definition["foreign"]] if subject == "NN" and definition.get("foreign") else SUBJECTS[subject] for subject in definition["subjects"]]


def combo_score(candidate_scores: Dict[str, Any], combo: str, foreign_code: str | None = None) -> Tuple[float | None, List[str], Dict[str, float], str | None]:
    definition = COMBOS[combo]
    required_foreign = definition.get("foreign")
    if required_foreign and foreign_code != required_foreign:
        required_name = FOREIGN_LANGUAGE_OPTIONS[required_foreign]
        if not foreign_code:
            return None, [], {}, f"Tổ hợp {combo} yêu cầu {required_name}."
        actual = FOREIGN_LANGUAGE_OPTIONS.get(foreign_code, foreign_code)
        return None, [], {}, f"Tổ hợp {combo} yêu cầu {required_name}, thí sinh thi {actual}."
    missing: List[str] = []
    used: Dict[str, float] = {}
    total_cents = 0
    for subject in definition["subjects"]:
        value = candidate_scores.get(subject)
        if value is None or value == "":
            missing.append(subject)
        else:
            used[subject] = float(value)
            total_cents += round(float(value) * 100)
    if missing:
        return None, missing, used, None
    return total_cents / 100, [], used, None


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


def compute_rank(combo: str, codes: Tuple[str, ...], score: float) -> Dict[str, Any]:
    target = round(validated_score(score, 30) * 100)
    higher = equal = lower = 0
    for cents, count in histogram("combo", combo, tuple(codes)):
        if cents > target:
            higher += count
        elif cents == target:
            equal += count
        else:
            lower += count
    total = higher + equal + lower
    if total == 0:
        return {"total": 0, "higher": 0, "equal": 0, "lower": 0, "rankBest": None, "rankWorst": None,
                "rankDenominator": 0, "topBestPercent": None, "topWorstPercent": None,
                "betterThanPercent": None, "isInsertion": False}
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
        "rankDenominator": denominator,
        "topBestPercent": rank_best / denominator * 100,
        "topWorstPercent": rank_worst / denominator * 100,
        "betterThanPercent": lower / total * 100,
        "isInsertion": equal == 0,
    }


def all_possible_results(scores: Dict[str, Any], foreign_code: str | None, scope: Dict[str, Any]) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    codes = tuple(scope["codes"])
    for combo in COMBOS:
        score, missing, used_scores, reason = combo_score(scores, combo, foreign_code)
        if reason or missing or score is None:
            continue
        results.append({
            "combo": {"code": combo, "label": COMBOS[combo]["label"], "aliases": COMBOS[combo].get("aliases", []), "subjectLabels": combo_subject_labels(combo)},
            "usedScores": used_scores,
            "score": score,
            "rank": compute_rank(combo, codes, score),
        })
    results.sort(key=lambda item: (
        item["rank"]["topBestPercent"] is None,
        item["rank"]["topBestPercent"] if item["rank"]["topBestPercent"] is not None else 0,
        -item["score"],
        item["combo"]["code"],
    ))
    return results


def normalize_sbd(value: Any) -> str:
    text = str(value or "").strip()
    return text if text.isascii() and text.isdigit() else ""


def row_to_candidate(row: sqlite3.Row | None) -> Dict[str, Any] | None:
    if row is None:
        return None
    mon_nn = row["MON_NN"]
    return {
        "sbd": row["sbd"],
        "provinceCode": row["province_code"],
        "provinceName": ADMIN_UNITS.get(row["province_code"], "Không xác định"),
        "scores": {col: row[col] for col in SCORE_COLUMNS if row[col] is not None},
        "foreignLanguageCode": mon_nn,
        "foreignLanguageName": FOREIGN_LANGUAGE_OPTIONS.get(mon_nn or "", mon_nn),
    }


def get_candidate(sbd: str) -> Dict[str, Any] | None:
    with closing(get_conn()) as conn:
        row = conn.execute("SELECT * FROM candidates WHERE sbd = ?", (sbd,)).fetchone()
    return row_to_candidate(row)


# ---------------------------------------------------------------- endpoints

@app.get("/api/health")
def health():
    return jsonify({"ok": DB_PATH.exists(), "dbExists": DB_PATH.exists()}), (200 if DB_PATH.exists() else 503)


@lru_cache(maxsize=1)
def dataset_metadata():
    with closing(get_conn()) as conn:
        return dict(conn.execute("SELECT key,value FROM metadata").fetchall())


@app.get("/api/meta")
def meta():
    return public_cache(jsonify({
        "ok": True,
        "subjects": SUBJECTS,
        "foreignLanguageOptions": FOREIGN_LANGUAGE_OPTIONS,
        "spectrumSubjects": SPECTRUM_SUBJECTS,
        "combos": {code: {**definition, "subjectLabels": combo_subject_labels(code)} for code, definition in COMBOS.items()},
        "presets": PRESET_REGIONS,
        "provinces": [{"code": code, "name": ADMIN_UNITS[code], "short": short_name(code)} for code in PROVINCES],
        "maxSeries": MAX_SERIES,
        "topPercents": TOP_PERCENTS,
        "dataset": dataset_metadata(),
    }))


@app.get("/api/spectrum")
def spectrum_endpoint():
    kind = request.args.get("kind", "subject")
    if kind not in ("subject", "combo"):
        raise BadRequest("Loại phổ điểm không hợp lệ.")
    catalog = COMBOS if kind == "combo" else SPECTRUM_SUBJECTS
    items = [item.strip().upper() for item in request.args.getlist("item") if item.strip()]
    tokens = request.args.getlist("scope") or ["all"]
    if not items:
        raise BadRequest("Chọn ít nhất một " + ("tổ hợp." if kind == "combo" else "môn thi."))
    if any(item not in catalog for item in items):
        raise BadRequest("Có " + ("tổ hợp" if kind == "combo" else "môn thi") + " không hợp lệ.")
    scopes = [resolve_scope(token) for token in tokens]
    if len(set(items)) != len(items) or len({scope["key"] for scope in scopes}) != len(scopes):
        raise BadRequest("Có lựa chọn bị trùng.")
    if len(items) * len(scopes) > MAX_SERIES:
        raise BadRequest(f"Tối đa {MAX_SERIES} đường so sánh (số mục × số khu vực).")
    return public_cache(jsonify({
        "ok": True,
        "kind": kind,
        "maxScore": 30 if kind == "combo" else 10,
        "series": [series_payload(kind, item, scope) for item in items for scope in scopes],
    }))


@app.get("/api/candidate")
def candidate_endpoint():
    sbd = normalize_sbd(request.args.get("sbd", ""))
    if len(sbd) != 8:
        return error("Vui lòng nhập số báo danh gồm 8 chữ số.")
    candidate = get_candidate(sbd)
    if not candidate:
        return error("Không tìm thấy số báo danh trong dữ liệu.", 404)
    return private(jsonify({"ok": True, "candidate": candidate}))


@app.get("/api/analyze-all")
def analyze_all_endpoint():
    scope = resolve_scope(request.args.get("scope") or "all")
    sbd = normalize_sbd(request.args.get("sbd", ""))
    if len(sbd) != 8:
        return error("Vui lòng nhập số báo danh gồm 8 chữ số.")
    candidate = get_candidate(sbd)
    if not candidate:
        return error("Không tìm thấy số báo danh trong dữ liệu.", 404)
    results = all_possible_results(candidate["scores"], candidate.get("foreignLanguageCode"), scope)
    return private(jsonify({"ok": True, "candidate": candidate, "scope": scope, "results": results}))


@app.post("/api/manual-all")
def manual_all_endpoint():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return error("Dữ liệu nhập không hợp lệ.")
    scope = resolve_scope(payload.get("scope") or "all")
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
            return error(f"Điểm môn {SUBJECTS[subject]} không hợp lệ.")
    foreign_code = payload.get("foreignLanguageCode") or None
    if foreign_code is not None and (not isinstance(foreign_code, str) or foreign_code not in FOREIGN_LANGUAGE_OPTIONS):
        return error("Mã ngoại ngữ không hợp lệ.")
    if "NN" in scores and not foreign_code:
        return error("Vui lòng chọn ngoại ngữ đã thi.")
    if not scores:
        return error("Nhập điểm ít nhất một môn.")
    results = all_possible_results(scores, foreign_code, scope)
    return private(jsonify({"ok": True, "scope": scope, "results": results, "scores": scores, "foreignLanguageCode": foreign_code}))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=True)
