#!/usr/bin/env python3
"""로또 데이터 분석 사전계산 스크립트 (v2)
app.py 의 핵심 수학(calculate_quality_score / calculate_risk_matrix /
compute_overdue_days / bootstrap_data_engine)을 그대로 이식해
45개 번호 전체의 건강도·패턴 지표와 최신 회차 정보를 lotto_data.json 으로 만든다.
"""
import csv
import io
import json
import os
import statistics
import sys
from collections import Counter
from datetime import datetime, date
from itertools import combinations

POPULAR_NUMBERS = [7, 10, 11, 17, 20, 21, 27, 30, 33, 40]
NUMBER_COLS = [1, 2, 3, 4, 5, 6]
CSV_PATH = "lotto_history.csv"
# 주간 자동 갱신 스크립트가 채워 두는 추첨일 캐시 (없으면 무시)
DATES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lotto_dates.json")
# 회차별 추첨일 (최근 회차만 알면 되므로 API 에서 받아 둔 값)
DRAW_DATES = {
    1244: "2026-10-03", 1245: "2026-10-10", 1246: "2026-10-17", 1247: "2026-10-24",
    1248: "2026-10-31", 1249: "2026-11-07", 1250: "2026-11-14", 1251: "2026-11-21",
    1252: "2026-11-28", 1253: "2026-12-05",
}


def load_draw_dates(path=DATES_PATH):
    """기본 추첨일 표에 lotto_dates.json 캐시를 덮어쓴 사전을 돌려준다."""
    dates = dict(DRAW_DATES)
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                cached = json.load(f)
            dates.update({int(k): v for k, v in cached.items() if v})
        except (OSError, ValueError, AttributeError):
            pass
    return dates


def load_draws(path=CSV_PATH):
    text = open(path, "rb").read().decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    header, body = rows[0], rows[1:]
    assert header[0].strip() == "회차", header
    draws = []
    for r in body:
        rnd = int(r[0])
        nums = [int(x) for x in r[1:7]]
        bonus = int(r[7])
        draws.append({"round": rnd, "numbers": sorted(nums), "bonus": bonus})
    draws.sort(key=lambda d: d["round"])
    return draws


# ---- app.py 이식 (수정 금지: 원본과 동일한 결과를 내야 함) ----
def calculate_quality_score(nums):
    score = 0
    nums = sorted(nums)
    total_sum = sum(nums)
    if 110 <= total_sum <= 180: score += 25
    elif 90 <= total_sum <= 200: score += 12

    odd_cnt = len([x for x in nums if x % 2 == 1])
    if odd_cnt in [2, 3, 4]: score += 20
    elif odd_cnt in [1, 5]: score += 8

    gaps = [nums[i + 1] - nums[i] for i in range(len(nums) - 1)]
    if min(gaps) > 1 and max(gaps) < 18: score += 20
    elif min(gaps) >= 1 and max(gaps) < 28: score += 10

    zones = [0] * 5
    for n in nums:
        if n <= 10: zones[0] += 1
        elif n <= 20: zones[1] += 1
        elif n <= 30: zones[2] += 1
        elif n <= 40: zones[3] += 1
        else: zones[4] += 1
    if max(zones) <= 3: score += 15
    elif max(zones) == 4: score += 5

    consec = sum(1 for i in range(len(nums) - 1) if nums[i + 1] == nums[i] + 1)
    if consec == 1: score += 10
    elif consec == 0: score += 7

    ends = set(x % 10 for x in nums)
    if len(ends) >= 5: score += 10
    elif len(ends) >= 4: score += 5
    return min(score, 100)


def calculate_risk_matrix(nums, popular_numbers):
    risk = 0
    reason_flags = []
    nums = sorted(nums)

    bday_nums = len([x for x in nums if x <= 31])
    if bday_nums >= 5:
        risk += 30
        reason_flags.append("⚠️ 생일 패턴(1~31) 과밀 집중 사용")
    elif bday_nums == 4:
        risk += 15

    pop_cnt = len([x for x in nums if x in popular_numbers])
    if pop_cnt >= 4:
        risk += 30
        reason_flags.append("⚠️ 대중 선호 군집인기수 다수 마킹")
    elif pop_cnt >= 2:
        risk += 15

    if len(nums) > 1:
        deviation = statistics.stdev(nums)
        if deviation < 8.5:
            risk += 20
            reason_flags.append("⚠️ 기하학적 번호 배치 조밀도(군집도) 임계치 초과")
        elif deviation < 11.5:
            risk += 10

    max_consec = 1
    curr_consec = 1
    for i in range(len(nums) - 1):
        if nums[i + 1] == nums[i] + 1:
            curr_consec += 1
            max_consec = max(max_consec, curr_consec)
        else:
            curr_consec = 1
    if max_consec >= 3:
        risk += 20
        reason_flags.append("⚠️ 3개 연번 이상 마킹 위험 수준 감지")
    elif max_consec == 2:
        risk += 5
    return min(risk, 100), reason_flags if reason_flags else ["✅ 표준 안정 범위 스크리닝 통과"]


def convert_score_to_s_grade(score):
    if score >= 95: return "S+"
    elif score >= 90: return "S"
    elif score >= 80: return "A"
    elif score >= 70: return "B"
    elif score >= 60: return "C"
    else: return "D"


def bootstrap_data_engine(draws):
    matrix = [d["numbers"] for d in draws]
    counter = Counter(n for row in matrix for n in row)
    pair_list, triple_list = [], []
    for row in matrix:
        sorted_row = sorted(row)
        pair_list.extend(combinations(sorted_row, 2))
        triple_list.extend(combinations(sorted_row, 3))
    return counter, dict(Counter(pair_list)), dict(Counter(triple_list))


def compute_overdue_days(draws):
    latest = len(draws)
    overdue = {num: latest for num in range(1, 46)}
    for idx in reversed(range(latest)):
        for num in draws[idx]["numbers"]:
            if overdue[num] == latest:
                overdue[num] = latest - (idx + 1)
    return overdue


def letter_grade(val, base=25):
    ratio = val / base
    if ratio >= 0.85: return "A+"
    elif ratio >= 0.70: return "A"
    elif ratio >= 0.55: return "B"
    elif ratio >= 0.40: return "C"
    else: return "D"


def build(csv_path=CSV_PATH, dates=None):
    dates = load_draw_dates() if dates is None else dict(dates)
    draws = load_draws(csv_path)
    total = len(draws)
    latest = draws[-1]
    counter, pair_dict, triple_dict = bootstrap_data_engine(draws)
    overdue = compute_overdue_days(draws)

    max_f = max(counter.values())
    max_o = max(overdue.values())
    p_strength = {i: 0 for i in range(1, 46)}
    for p, c in pair_dict.items():
        p_strength[p[0]] += c
        p_strength[p[1]] += c
    t_strength = {i: 0 for i in range(1, 46)}
    for t, c in triple_dict.items():
        t_strength[t[0]] += c
        t_strength[t[1]] += c
        t_strength[t[2]] += c
    max_p = max(p_strength.values())
    max_t = max(t_strength.values())

    # 최근 10 / 30 / 100 회차 출현 횟수
    tail10 = draws[-10:]
    tail30 = draws[-30:]
    tail100 = draws[-100:]
    c10 = Counter(n for d in tail10 for n in d["numbers"])
    c30 = Counter(n for d in tail30 for n in d["numbers"])
    c100 = Counter(n for d in tail100 for n in d["numbers"])

    # 최근 30회 다출현 상위 5개 (AI 시뮬레이션 제외수)
    excluded_top5 = [x[0] for x in c30.most_common(5)]

    health45, pattern45 = [], []
    for n in range(1, 46):
        f_part = (counter[n] / max_f) * 25
        o_part = ((max_o - overdue[n]) / max_o) * 25
        p_part = (p_strength[n] / max_p) * 25
        t_part = (t_strength[n] / max_t) * 25
        total_h = min(100, int(f_part + o_part + p_part + t_part))
        health45.append({
            "n": n,
            "score": total_h,
            "freqGrade": letter_grade(f_part),
            "overdueGrade": letter_grade(o_part),
            "pairGrade": letter_grade(p_part),
            "tripleGrade": letter_grade(t_part),
            "freq": counter[n],
            "overdue": overdue[n],
            "pairStrength": p_strength[n],
            "tripleStrength": t_strength[n],
        })
        pattern45.append({
            "n": n,
            "c10": c10[n], "c30": c30[n], "c100": c100[n],
            "cAll": counter[n],
        })

    odd_all = sum(1 for d in draws for x in d["numbers"] if x % 2 == 1)
    even_all = total * 6 - odd_all

    def pack(d):
        return {
            "round": d["round"],
            "date": dates.get(d["round"]),
            "numbers": d["numbers"],
            "bonus": d["bonus"],
        }

    # 역대 전체 회차 압축 배열: 1회~최신회차 [n1,n2,n3,n4,n5,n6,bonus]
    # 페이지 용량(api/load 64KB 한도)을 지키려고 회차·날짜 없이 번호만 담는다. 회차 = allDrawsFrom + index
    all_draws = [[*d["numbers"], d["bonus"]] for d in draws]

    data = {
        "generatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "totalDraws": total,
        "latestDraw": pack(latest),
        "recentDraws": [pack(d) for d in reversed(draws[-10:])],
        "oddCount": odd_all,
        "evenCount": even_all,
        "popularNumbers": POPULAR_NUMBERS,
        "excludedTop5": sorted(excluded_top5),
        "excludedTop5Raw": excluded_top5,
        "recent30": [pack(d) for d in reversed(tail30)],
        "health45": health45,
        "pattern45": pattern45,
        "allDraws": all_draws,
        "allDrawsFrom": draws[0]["round"] if draws else 1,
    }
    return data


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "lotto_data.json"
    data = build()
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {out}: draws={data['totalDraws']} latest={data['latestDraw']} excluded={data['excludedTop5']}")
    print("top5 health:", sorted([(h['score'], h['n']) for h in data['health45']], reverse=True)[:5])
    print("bottom5 health:", sorted([(h['score'], h['n']) for h in data['health45']])[:5])
    print("odd/even:", data['oddCount'], data['evenCount'])
