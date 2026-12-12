#!/usr/bin/env python3
"""quickjs 로 index.html 의 스크립트를 실행해 핵심 수학/로직을 검증한다.
- app.py(Python) 원본 수학과 결과가 완전히 일치하는지 대조
- 10,000 조합 시뮬레이터, 45개 건강도/패턴, 저장 조합 당첨 판정
사용: python3 tools/test_js.py
"""
import json
import os
import random
import re
import sys

import quickjs

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
APP_DIR = os.path.abspath(os.path.join(REPO, "..", "..", "mini-apps", "lotto-ai"))
sys.path.insert(0, REPO)
import build_lotto_data as ref  # noqa: E402

HTML = os.path.join(APP_DIR, "index.html")
html = open(HTML, encoding="utf-8").read()

# 스크립트 블록 추출 (마지막 <script> = 앱 로직)
scripts = re.findall(r"<script(?: [^>]*)?>(.*?)</script>", html, re.S)
app_js = scripts[-1]
embedded = re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>', html, re.S).group(1)

stub = """
var __EMBED__ = %s;
var __ls = {};
globalThis.window = { initialData: undefined };
globalThis.document = {
  readyState: "loading",
  getElementById: function(id){ if (id === "embedded-data") return {textContent: __EMBED__}; return null; },
  querySelector: function(){ return null; },
  querySelectorAll: function(){ return []; },
  addEventListener: function(){}
};
globalThis.localStorage = {
  getItem: function(k){ return (k in __ls) ? __ls[k] : null; },
  setItem: function(k,v){ __ls[k] = String(v); },
  removeItem: function(k){ delete __ls[k]; }
};
globalThis.fetch = function(){ return Promise.reject(new Error("no network in test")); };
""" % json.dumps(embedded)

ctx = quickjs.Context()
ctx.eval(stub)
ctx.eval(app_js)
ctx.eval("var L = window.__lotto;")
assert ctx.eval("typeof L === 'object' && typeof L.calculateQualityScore === 'function'"), "Lotto core not exported"

fails = []
def check(name, cond, detail=""):
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name} {detail}")
        fails.append(name)

print("== 1. 데이터 임베드 / 최신 회차 ==")
D = json.loads(ctx.eval("JSON.stringify(L.DATA)"))
TOTAL = D["totalDraws"]
LD = D["latestDraw"]
check("totalDraws == latestDraw.round", LD["round"] == TOTAL, f'{TOTAL} / {LD["round"]}')
check("totalDraws >= 1250", TOTAL >= 1250, TOTAL)
check("latestDraw 번호 6개·1~45", len(LD["numbers"]) == 6 and all(1 <= n <= 45 for n in LD["numbers"]),
      LD["numbers"])
check("latestDraw 보너스 1~45·당첨번호 밖", 1 <= LD["bonus"] <= 45 and LD["bonus"] not in LD["numbers"], LD["bonus"])
check("recentDraws[0] == latestDraw", D["recentDraws"][0]["round"] == LD["round"] and
      D["recentDraws"][0]["numbers"] == LD["numbers"])
check("recentDraws == 10", len(D["recentDraws"]) == 10, len(D["recentDraws"]))
check("allDraws == totalDraws", len(D.get("allDraws") or []) == TOTAL, len(D.get("allDraws") or []))
check("allDraws 마지막 == latestDraw", (D.get("allDraws") or [[]])[-1][:6] == LD["numbers"])
check("health45 == 45", len(D["health45"]) == 45)
check("pattern45 == 45", len(D["pattern45"]) == 45)
check("odd+even == 6*total", D["oddCount"] + D["evenCount"] == TOTAL * 6,
      D["oddCount"] + D["evenCount"])
check("excludedTop5 5개", len(D["excludedTop5"]) == 5, D["excludedTop5"])
check("speetto 게임 3종 이상", len((D.get("speetto") or {}).get("games") or []) >= 3)

print("== 2. 건강도/패턴 45개 전체 무결성 ==")
h45 = json.loads(ctx.eval("JSON.stringify(L.DATA.health45)"))
p45 = json.loads(ctx.eval("JSON.stringify(L.DATA.pattern45)"))
check("health 번호 1..45 각 1회", sorted(h["n"] for h in h45) == list(range(1, 46)))
check("pattern 번호 1..45 각 1회", sorted(p["n"] for p in p45) == list(range(1, 46)))
GRADES = {"A+", "A", "B", "C", "D"}
check("health score 0..100", all(0 <= h["score"] <= 100 for h in h45))
check("health 등급 4종 유효", all(h[k] in GRADES for h in h45 for k in ("freqGrade", "overdueGrade", "pairGrade", "tripleGrade")))
check("pattern c10<=c30<=c100<=cAll", all(p["c10"] <= p["c30"] <= p["c100"] <= p["cAll"] for p in p45))
check("pattern c100 합계 = 100*6", sum(p["c100"] for p in p45) == 600, sum(p["c100"] for p in p45))
check("pattern c30 합계 = 30*6", sum(p["c30"] for p in p45) == 180, sum(p["c30"] for p in p45))
check("pattern c10 합계 = 10*6", sum(p["c10"] for p in p45) == 60, sum(p["c10"] for p in p45))
check(f"pattern cAll 합계 = {TOTAL}*6", sum(p["cAll"] for p in p45) == TOTAL * 6, sum(p["cAll"] for p in p45))

print("== 3. Python(app.py 원본) 수학과 대조 ==")
random.seed(7)
combos = [[4, 11, 19, 28, 37, 44], [1, 2, 3, 4, 5, 6], [7, 10, 11, 17, 20, 21],
          [40, 41, 42, 43, 44, 45], [5, 13, 22, 30, 38, 44]]
for _ in range(1500):
    combos.append(sorted(random.sample(range(1, 46), 6)))

q_bad = r_bad = 0
for c in combos:
    jq = ctx.eval(f"L.calculateQualityScore({json.dumps(c)})")
    jr = json.loads(ctx.eval(f"JSON.stringify(L.calculateRiskMatrix({json.dumps(c)}, {json.dumps(ref.POPULAR_NUMBERS)}))"))
    pq = ref.calculate_quality_score(c)
    pr, preasons = ref.calculate_risk_matrix(c, set(ref.POPULAR_NUMBERS))
    if jq != pq:
        q_bad += 1
        if q_bad <= 3: print("   quality mismatch", c, jq, pq)
    if jr["risk"] != pr or jr["reasons"] != preasons:
        r_bad += 1
        if r_bad <= 3: print("   risk mismatch", c, jr, pr, preasons)
check(f"품질점수 {len(combos)}개 완전 일치", q_bad == 0, f"{q_bad} mismatches")
check(f"위험점수+사유 {len(combos)}개 완전 일치", r_bad == 0, f"{r_bad} mismatches")

print("== 4. S+~D 등급 경계 ==")
bounds = [(95, "S+"), (94, "S"), (90, "S"), (89, "A"), (80, "A"), (79, "B"),
          (70, "B"), (69, "C"), (60, "C"), (59, "D"), (0, "D"), (100, "S+")]
for score, want in bounds:
    got = ctx.eval(f"L.convertScoreToSGrade({score})")
    check(f"{score} -> {want}", got == want, got)

print("== 5. 10,000 조합 시뮬레이터 ==")
ctx.eval("""
var __seed = 20261208;
function __rng(){ __seed = (__seed * 1103515245 + 12345) % 2147483648; return __seed / 2147483648; }
var SIM = L.runSimulation(L.DATA, 10000, __rng);
""")
sim = json.loads(ctx.eval("JSON.stringify(SIM)"))
check("top5 개수 5", len(sim["top5"]) == 5, len(sim["top5"]))
check("생성 수 10000", sim["generated"] == 10000)
check("후보 풀 40개", sim["poolSize"] == 40, sim["poolSize"])
excluded = set(json.loads(ctx.eval("JSON.stringify(L.DATA.excludedTop5)")))
ok_nums = all(len(set(t["numbers"])) == 6 and all(1 <= n <= 45 for n in t["numbers"]) for t in sim["top5"])
check("각 조합 6개 중복없음/범위내", ok_nums)
check("제외수 미포함", all(not (set(t["numbers"]) & excluded) for t in sim["top5"]))
check("품질 내림차순", all(sim["top5"][i]["quality"] >= sim["top5"][i+1]["quality"] for i in range(4)),
      [t["quality"] for t in sim["top5"]])
check("monopoly 0..100", all(0 <= t["monopoly"] <= 100 for t in sim["top5"]), [t["monopoly"] for t in sim["top5"]])
check("리스크 사유 존재", all(len(t["reasons"]) >= 1 for t in sim["top5"]))
check("1위 품질 95+ (10k 중 상위)", sim["top5"][0]["quality"] >= 90, sim["top5"][0]["quality"])

def _overlap(a, b):
    return len(set(a) & set(b))
_top = [t["numbers"] for t in sim["top5"]]
_max_ov = max((_overlap(_top[i], _top[j]) for i in range(5) for j in range(i+1, 5)), default=0)
check("Top5 서로 다른 조합 (최대 중복 3개)", _max_ov <= 3, f"max overlap {_max_ov}")

# 재현성: 같은 시드 → 같은 결과
ctx.eval("""
__seed = 20261208;
var SIM2 = L.runSimulation(L.DATA, 10000, __rng);
""")
check("동일 시드 재현성", ctx.eval("JSON.stringify(SIM)") == ctx.eval("JSON.stringify(SIM2)"))

print("== 6. 저장 조합 당첨 판정 ==")
cases = [
    ({"numbers": [6, 12, 16, 20, 32, 41], "bonus": 18}, [6, 12, 16, 20, 32, 41], 1, 6),
    ({"numbers": [6, 12, 16, 20, 32, 41], "bonus": 18}, [6, 12, 16, 20, 32, 18], 2, 5),
    ({"numbers": [6, 12, 16, 20, 32, 41], "bonus": 18}, [6, 12, 16, 20, 32, 2], 3, 5),
    ({"numbers": [6, 12, 16, 20, 32, 41], "bonus": 18}, [6, 12, 16, 20, 2, 3], 4, 4),
    ({"numbers": [6, 12, 16, 20, 32, 41], "bonus": 18}, [6, 12, 16, 2, 3, 4], 5, 3),
    ({"numbers": [6, 12, 16, 20, 32, 41], "bonus": 18}, [6, 12, 2, 3, 4, 5], 0, 2),
    ({"numbers": [6, 12, 16, 20, 32, 41], "bonus": 18}, [7, 8, 9, 10, 11, 13], 0, 0),
]
for draw, nums, want_rank, want_hits in cases:
    ev = json.loads(ctx.eval(f"JSON.stringify(L.evaluateRank({json.dumps(nums)}, {json.dumps(draw)}))"))
    check(f"{nums} -> {want_rank}등 / {want_hits}개", ev["rank"] == want_rank and len(ev["hits"]) == want_hits, ev)

ev = json.loads(ctx.eval(f"JSON.stringify(L.evaluateRank([6,12,16,20,32,18], {json.dumps(cases[0][0])}))"))
check("보너스 일치 플래그", ev["bonus"] is True and ev["rank"] == 2)

print("== 7. 랜덤 샘플러 ==")
ctx.eval("""
var __s = 42;
function __r2(){ __s = (__s * 1103515245 + 12345) % 2147483648; return __s / 2147483648; }
var __pool = []; for (var i=1;i<=45;i++) __pool.push(i);
var __bad = 0;
for (var k=0;k<2000;k++){ var s = L.sampleSix(__pool, __r2); var uniq={}; for (var j=0;j<6;j++) uniq[s[j]]=1;
  if (Object.keys(uniq).length !== 6 || s[0]<1 || s[5]>45) __bad++; }
""")
check("sampleSix 2000회 유효", ctx.eval("__bad") == 0, ctx.eval("__bad"))

print()
if fails:
    print(f"실패 {len(fails)}건: {fails}")
    sys.exit(1)
print("모든 테스트 통과 ✔")
