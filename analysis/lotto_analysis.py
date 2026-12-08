# -*- coding: utf-8 -*-
"""
로또 6/45 1~1252회 CSV 패턴 분석
- 각 패턴을 '완전 무작위 추첨' 시뮬레이션과 비교해서 우연 이상의 차이가 있는지 확인한다.
- 사용법: python lotto_analysis.py ../data/lotto.csv [결과파일.txt]
- 필요 패키지: pip install pandas numpy scipy statsmodels scikit-learn
"""
import sys, itertools, collections, math
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm

CSV = sys.argv[1] if len(sys.argv) > 1 else "../data/lotto.csv"
OUT = sys.argv[2] if len(sys.argv) > 2 else None
rng = np.random.default_rng(42)
lines = []


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    lines.append(s)


df = pd.read_csv(CSV, encoding="utf-8-sig").sort_values("회차").reset_index(drop=True)
NUM = ["번호1", "번호2", "번호3", "번호4", "번호5", "번호6"]
draws = df[NUM].to_numpy()
D = len(draws)
sets = [frozenset(r) for r in draws]


def norm_region(a):
    t = a.split()[0] if a and a.strip() else "?"
    return "광주·전남" if t in ("전남광주", "광주", "전남") else t


def sim_draws(n):
    """완전 무작위 추첨 n회 (각 회차 1~45 중 6개 비복원)"""
    return np.argsort(rng.random((n, 45)), axis=1)[:, :6] + 1


p(f"분석 회차: {df['회차'].min()}~{df['회차'].max()}회 ({D}회), 각 항목을 완전 무작위 추첨 시뮬레이션과 비교")
p("판정 기준: p값 < 0.05 이면 '우연으로 보기 어려움', 그 이상이면 '무작위와 구별 안 됨'")

# ---------------------------------------------------------------- 1. 번호별 출현 빈도
p("\n[1] 번호별 출현 빈도 (보너스 제외)")
cnt = np.bincount(draws.ravel(), minlength=46)[1:]
exp = D * 6 / 45
chi = stats.chisquare(cnt)
order = np.argsort(-cnt)
p(f"  기대 출현 수 {exp:.1f}회 / 최다 {order[0]+1}번 {cnt[order[0]]}회, 최소 {order[-1]+1}번 {cnt[order[-1]]}회")
p("  많이 나온 5개:", ", ".join(f"{i+1}번({cnt[i]})" for i in order[:5]))
p("  적게 나온 5개:", ", ".join(f"{i+1}번({cnt[i]})" for i in order[-5:]))
p(f"  카이제곱 균등성 검정 p={chi.pvalue:.3f} -> {'편향 있음' if chi.pvalue < 0.05 else '균등 분포와 구별 안 됨'}")

# ---------------------------------------------------------------- 2. 직전 회차 번호 반복
p("\n[2] 직전 회차 번호가 다음 회차에 다시 나오는 개수")
carry = np.array([len(sets[i] & sets[i - 1]) for i in range(1, D)])
exp_carry = 6 * 6 / 45
p(f"  평균 {carry.mean():.3f}개 (무작위 기대값 {exp_carry:.3f}개)")
dist = collections.Counter(carry)
hyper = stats.hypergeom(45, 6, 6)
p("  분포(관측/기대): " + ", ".join(f"{k}개 {dist.get(k,0)}/{hyper.pmf(k)*(D-1):.0f}" for k in range(0, 5)))
obs = [dist.get(k, 0) for k in range(0, 3)] + [sum(v for k, v in dist.items() if k >= 3)]
ex = [hyper.pmf(k) * (D - 1) for k in range(0, 3)] + [hyper.sf(2) * (D - 1)]
p(f"  적합도 검정 p={stats.chisquare(obs, ex).pvalue:.3f}")

# ---------------------------------------------------------------- 3. 번호쌍·3개 조합
p("\n[3] 같이 자주 나오는 번호 조합")
pair = collections.Counter(c for r in draws for c in itertools.combinations(sorted(r), 2))
trip = collections.Counter(c for r in draws for c in itertools.combinations(sorted(r), 3))
exp_pair = D * 15 / math.comb(45, 2)
exp_trip = D * 20 / math.comb(45, 3)
top_pair = pair.most_common(10)
top_trip = trip.most_common(5)
sim_max_pair, sim_max_trip = [], []
for _ in range(300):
    s = np.sort(sim_draws(D), axis=1)
    pc = collections.Counter(c for r in s for c in itertools.combinations(r, 2))
    tc = collections.Counter(c for r in s for c in itertools.combinations(r, 3))
    sim_max_pair.append(max(pc.values()))
    sim_max_trip.append(max(tc.values()))
sim_max_pair, sim_max_trip = np.array(sim_max_pair), np.array(sim_max_trip)
p(f"  번호쌍 기대 출현 {exp_pair:.1f}회, 최다 쌍 TOP10: " + ", ".join(f"{a}-{b}({n})" for (a, b), n in top_pair))
p(f"  무작위에서도 최다 쌍은 평균 {sim_max_pair.mean():.1f}회 (범위 {sim_max_pair.min()}~{sim_max_pair.max()}) "
  f"-> 실제 최다 {top_pair[0][1]}회, p={np.mean(sim_max_pair >= top_pair[0][1]):.3f}")
p(f"  3개 조합 기대 출현 {exp_trip:.2f}회, 최다 TOP5: " + ", ".join(f"{'-'.join(map(str,k))}({n})" for k, n in top_trip))
p(f"  무작위에서도 최다 3개 조합은 평균 {sim_max_trip.mean():.1f}회 -> 실제 {top_trip[0][1]}회, "
  f"p={np.mean(sim_max_trip >= top_trip[0][1]):.3f}")

# ---------------------------------------------------------------- 4. 과거와 겹치는 조합
p("\n[4] 과거 회차와 번호가 많이 겹친 경우")
M = np.zeros((D, 46), dtype=np.int8)
for i, r in enumerate(draws):
    M[i, r] = 1
ov = M @ M.T
iu = np.triu_indices(D, 1)
ovv = ov[iu]
total_pairs = len(ovv)
for k in (6, 5, 4):
    obs_k = int(np.sum(ovv == k))
    exp_k = total_pairs * hyper.pmf(k)
    p(f"  두 회차가 {k}개 일치: 관측 {obs_k}쌍 / 무작위 기대 {exp_k:.1f}쌍")
five = [(int(df['회차'][a]), int(df['회차'][b])) for a, b in zip(*iu) if ov[a, b] == 5][:10]
if five:
    p("  5개 일치 예시: " + ", ".join(f"{a}회-{b}회" for a, b in five))

# ---------------------------------------------------------------- 5. 합계·홀짝·연속·구간
p("\n[5] 조합 모양 (합계, 홀짝, 연속번호, 구간)")
sim = sim_draws(200000)


def shape(arr):
    s = np.sort(arr, axis=1)
    return {
        "합계": s.sum(1),
        "홀수개수": (s % 2).sum(1),
        "연속쌍": (np.diff(s, axis=1) == 1).sum(1),
        "31이하개수": (s <= 31).sum(1),
        "끝수중복": 6 - np.array([len(set(x % 10)) for x in s]),
    }


so, ss = shape(draws), shape(sim)
p(f"  합계 평균 {so['합계'].mean():.1f} (무작위 {ss['합계'].mean():.1f}), "
  f"KS검정 p={stats.ks_2samp(so['합계'], ss['합계']).pvalue:.3f}")
for key in ("홀수개수", "연속쌍", "31이하개수", "끝수중복"):
    vals = sorted(set(ss[key]))
    o = np.array([np.sum(so[key] == v) for v in vals], float)
    e = np.array([np.mean(ss[key] == v) * D for v in vals])
    keep = e >= 5
    o2 = np.append(o[keep], o[~keep].sum()) if (~keep).any() else o[keep]
    e2 = np.append(e[keep], e[~keep].sum()) if (~keep).any() else e[keep]
    e2 = e2 * o2.sum() / e2.sum()
    pv = stats.chisquare(o2, e2).pvalue
    p(f"  {key}: " + ", ".join(f"{v}={int(a)}/{b:.0f}" for v, a, b in zip(vals, o, e) if b >= 1)
      + f"  (관측/기대, p={pv:.3f})")
p(f"  연속번호가 하나라도 있는 회차: {np.mean(so['연속쌍']>0)*100:.1f}% (무작위 {np.mean(ss['연속쌍']>0)*100:.1f}%)")

# ---------------------------------------------------------------- 6. 핫/콜드 번호 전략 백테스트
p("\n[6] '최근 많이 나온 번호' / '오래 안 나온 번호' 전략 백테스트")
p("  (각 회차마다 직전 N회만 보고 6개를 고른 뒤, 실제 당첨번호와 몇 개 맞았는지)")
START = 100
res = collections.defaultdict(list)
last_seen = {}
for t in range(D):
    if t >= START:
        actual = sets[t]
        for win in (10, 50, 100):
            c = np.bincount(draws[t - win:t].ravel(), minlength=46)[1:]
            hot = set((np.argsort(-c, kind="stable")[:6] + 1).tolist())
            cold = set((np.argsort(c, kind="stable")[:6] + 1).tolist())
            res[f"최근{win}회 많이나온6개"].append(len(hot & actual))
            res[f"최근{win}회 적게나온6개"].append(len(cold & actual))
        due = sorted(range(1, 46), key=lambda n: last_seen.get(n, -1))[:6]
        res["가장 오래 안 나온 6개"].append(len(set(due) & actual))
        res["무작위 6개"].append(len(set(rng.choice(45, 6, replace=False) + 1) & actual))
    for n in draws[t]:
        last_seen[n] = t
for k, v in res.items():
    v = np.array(v)
    tt = stats.ttest_1samp(v, exp_carry)
    p(f"  {k:<16} 평균 {v.mean():.3f}개 맞춤, 3개 이상 {np.mean(v>=3)*100:.2f}% (무작위 기대 0.800개, p={tt.pvalue:.3f})")

# ---------------------------------------------------------------- 7. 보너스 번호
p("\n[7] 보너스 번호")
bc = np.bincount(df["보너스번호"], minlength=46)[1:]
p(f"  카이제곱 균등성 검정 p={stats.chisquare(bc).pvalue:.3f}, 최다 {np.argmax(bc)+1}번({bc.max()}회), 최소 {np.argmin(bc)+1}번({bc.min()}회)")

# ---------------------------------------------------------------- 8. 1등 당첨자 수 (인기 조합 추정)
p("\n[8] 1등 당첨자 수에 영향을 주는 조합 특징 (포아송 회귀)")
p("  판매량 보정: 2등 총당첨금(=2등 1게임당 x 2등 수)은 판매액의 일정 비율이라 판매량 대용으로 사용")
d2 = df[(df["2등_당첨게임수"] > 0) & (df["회차"] >= 88)].copy()
s2 = shape(d2[NUM].to_numpy())
prev_overlap = [len(set(r) & sets[i - 1]) for i, r in zip(d2.index, d2[NUM].to_numpy())]
X = pd.DataFrame({
    "31이하개수": s2["31이하개수"],
    "연속쌍": s2["연속쌍"],
    "합계/10": s2["합계"] / 10,
    "직전회차와겹침": prev_overlap,
}, index=d2.index)
off = np.log(d2["2등_1게임당_당첨금"] * d2["2등_당첨게임수"])
p("  (특징끼리 서로 얽혀 있어서 하나씩 따로 넣은 결과)")
for name in X.columns:
    m_ = sm.GLM(d2["1등_당첨게임수"], sm.add_constant(X[[name]]), family=sm.families.Poisson(), offset=off).fit()
    disp = m_.pearson_chi2 / m_.df_resid
    m_ = sm.GLM(d2["1등_당첨게임수"], sm.add_constant(X[[name]]), family=sm.families.NegativeBinomial(alpha=max(disp - 1, 0.05)), offset=off).fit()
    p(f"  {name:<10} 1 증가당 1등 당첨자 수 x{math.exp(m_.params[name]):.2f} (p={m_.pvalues[name]:.4f})")
p("  -> x1보다 크고 p<0.05면 사람들이 많이 고르는 특징 = 1등 되면 나눠 가질 사람이 많아짐")

# ---------------------------------------------------------------- 9. 판매점
p("\n[9] 1등 판매점 (262회부터)")
shops = collections.Counter()
regions = collections.Counter()
for names, addrs in zip(df["1등_판매점_상호"].dropna(), df["1등_판매점_주소"].dropna()):
    for n, a in zip(names.split(" | "), addrs.split(" | ")):
        key = (n.strip(), a.strip())
        shops[key] += 1
        if "dhlottery" not in a:
            regions[norm_region(a)] += 1
p("  1등 최다 판매점 TOP10:")
for (n, a), c in shops.most_common(10):
    p(f"    {c}회  {n}  ({a})")
p("  지역별 1등 수: " + ", ".join(f"{k} {v}" for k, v in regions.most_common(18)))
p("  주의: 판매점별 판매량 자료가 없어서 '명당'이 운 때문인지 많이 팔아서인지는 구분할 수 없음")

# ---------------------------------------------------------------- 10. 자동/수동
p("\n[10] 1등 자동/수동/반자동 비율 (262회부터)")
d3 = df[df["회차"] >= 262]
tot = d3[["1등_자동", "1등_수동", "1등_반자동"]].sum()
p("  " + ", ".join(f"{k.replace('1등_','')} {v:.0f}명({v/tot.sum()*100:.1f}%)" for k, v in tot.items()))

# ---------------------------------------------------------------- 11. 추첨일
p("\n[11] 추첨일(월·계절·연도)과 번호의 관계")
df["월"] = pd.to_datetime(df["추첨일"]).dt.month
df["연도"] = pd.to_datetime(df["추첨일"]).dt.year
season = df["월"].map(lambda m: "봄" if m in (3, 4, 5) else "여름" if m in (6, 7, 8) else "가을" if m in (9, 10, 11) else "겨울")
tab = np.zeros((4, 9))  # 계절 x 번호구간(1-5,6-10,...,41-45)
for sname, r in zip(season, draws):
    si = ["봄", "여름", "가을", "겨울"].index(sname)
    for n in r:
        tab[si, (n - 1) // 5] += 1
p(f"  계절 x 번호구간(5개 단위) 독립성 검정 p={stats.chi2_contingency(tab)[1]:.3f}")
tabm = np.zeros((12, 9))
for m, r in zip(df["월"], draws):
    for n in r:
        tabm[m - 1, (n - 1) // 5] += 1
p(f"  월 x 번호구간 독립성 검정 p={stats.chi2_contingency(tabm)[1]:.3f}")
half = D // 2
c1 = np.bincount(draws[:half].ravel(), minlength=46)[1:]
c2 = np.bincount(draws[half:].ravel(), minlength=46)[1:]
p(f"  전반부(1~{half}회) vs 후반부 번호 분포 차이 검정 p={stats.chi2_contingency(np.vstack([c1, c2]))[1]:.3f}")
yr_sum = df.assign(합계=draws.sum(1)).groupby("연도")["합계"].mean()
rho = stats.spearmanr(yr_sum.index, yr_sum.values)
p(f"  연도별 번호 합계 평균 추세: 상관 {rho.correlation:+.2f} (p={rho.pvalue:.3f})")

# ---------------------------------------------------------------- 12. 당첨금·당첨 수와 다음 회차
p("\n[12] 당첨금·당첨 수가 다음 회차 번호에 영향을 주는지")
nxt_sum = draws[1:].sum(1)
cur_jack = df["1등_1게임당_당첨금"].to_numpy()[:-1]
cur_w1 = df["1등_당첨게임수"].to_numpy()[:-1]
r1 = stats.spearmanr(cur_jack, nxt_sum)
r2 = stats.spearmanr(cur_w1, nxt_sum)
p(f"  이번 회차 1등 1게임당 당첨금 vs 다음 회차 번호 합계: 상관 {r1.correlation:+.3f} (p={r1.pvalue:.3f})")
p(f"  이번 회차 1등 당첨자 수 vs 다음 회차 번호 합계: 상관 {r2.correlation:+.3f} (p={r2.pvalue:.3f})")
roll = df["1등_당첨게임수"].to_numpy()[:-1] == 0
carry_after_roll = carry[roll]
carry_after_win = carry[~roll]
p(f"  1등 없음(이월) 다음 회차의 직전번호 반복 {carry_after_roll.mean():.3f}개 vs 1등 있음 다음 회차 {carry_after_win.mean():.3f}개 "
  f"(p={stats.mannwhitneyu(carry_after_roll, carry_after_win).pvalue:.3f}, 이월 {roll.sum()}회)")
w1 = df["1등_당첨게임수"].to_numpy()
w1_sorted = np.sort(w1)[::-1]
p(f"  1등 당첨자 최다 회차: " + ", ".join(f"{int(df['회차'][i])}회 {w1[i]}명 {sorted(draws[i].tolist())}" for i in np.argsort(-w1)[:5]))

# ---------------------------------------------------------------- 13. 자동/수동과 번호
p("\n[13] 1등 중 수동(직접 고른 번호) 비율에 영향을 주는 조합 특징")
d4 = df[(df["회차"] >= 262) & (df["1등_당첨게임수"] > 0)].copy()
s4 = shape(d4[NUM].to_numpy())
manual = d4["1등_수동"] + d4["1등_반자동"]
total = d4["1등_자동"] + manual
X4 = pd.DataFrame({"31이하개수": s4["31이하개수"], "연속쌍": s4["연속쌍"], "합계/10": s4["합계"] / 10}, index=d4.index)
p(f"  전체 1등 중 수동+반자동 비율 {manual.sum()/total.sum()*100:.1f}%")
for name in X4.columns:
    m4 = sm.GLM(np.column_stack([manual, total - manual]), sm.add_constant(X4[[name]]), family=sm.families.Binomial()).fit()
    p(f"  {name:<10} 1 증가당 수동 당첨 오즈 x{math.exp(m4.params[name]):.2f} (p={m4.pvalues[name]:.4f})")
p("  -> 자동은 기계가 무작위로 뽑으니 번호 모양과 무관. 수동 비율이 특정 모양에서 높으면 그 모양이 '사람들이 고르는 패턴'")

# ---------------------------------------------------------------- 14. 판매점·좌표
p("\n[14] 판매점 위치(좌표) 분석 (262회부터, 인터넷 판매 제외)")
ONLINE = "dhlottery"
rec = []  # (회차, 등수, 상호, 주소, 위도, 경도, 시도)
for _, row in df[df["회차"] >= 262].iterrows():
    for rank in (1, 2):
        names = str(row[f"{rank}등_판매점_상호"]).split(" | ")
        addrs = str(row[f"{rank}등_판매점_주소"]).split(" | ")
        coords = str(row[f"{rank}등_판매점_좌표"]).split(" | ")
        if len(names) != len(coords) or coords == ["nan"]:
            continue
        for n, a, c in zip(names, addrs, coords):
            if ONLINE in a or not c:
                continue
            lat, lng = map(float, c.split(","))
            rec.append((int(row["회차"]), rank, n.strip(), a.strip(), lat, lng, norm_region(a)))
S = pd.DataFrame(rec, columns=["회차", "등수", "상호", "주소", "위도", "경도", "시도"])
S["판매점"] = S["상호"] + "@" + S["위도"].round(4).astype(str) + "," + S["경도"].round(4).astype(str)
online1 = sum(str(x).count(ONLINE) for x in df["1등_판매점_주소"])
p(f"  오프라인 1등 {int((S['등수']==1).sum())}건, 2등 {int((S['등수']==2).sum())}건 / 인터넷 1등 {online1}건")
dup = S.groupby(["회차", "등수", "판매점"]).size()
d1 = dup.xs(1, level="등수")
p(f"  같은 회차·같은 판매점에서 1등이 2건 이상: {int((d1>=2).sum())}번 (1등 {int(d1[d1>=2].sum())}건). "
  f"한 사람이 같은 번호를 여러 장 산 경우로 보여서, 명당 분석은 '판매점별 당첨 회차 수'로 셈")
p("  가장 많이 겹친 경우: " + ", ".join(f"{e}회 {k.split('@')[0]} {v}건" for (e, k), v in d1.sort_values(ascending=False).head(5).items()))
S_all = S
S = S.drop_duplicates(["회차", "등수", "판매점"]).copy()

# 14-1 지역: 2등 수(판매량 대용) 대비 1등이 많이 나온 지역이 있는지
reg = S.groupby(["시도", "등수"]).size().unstack(fill_value=0)
reg = reg[(reg[2] >= 30)]
ratio1 = reg[1].sum() / reg[2].sum()
reg["1등기대"] = reg[2] * ratio1
reg["비율"] = reg[1] / reg["1등기대"]
chi_reg = stats.chisquare(reg[1], reg["1등기대"] * reg[1].sum() / reg["1등기대"].sum())
p(f"  시도별 1등 수 / (2등 수로 본 기대 1등 수): " + ", ".join(f"{k} {v:.2f}" for k, v in reg["비율"].sort_values(ascending=False).items()))
p(f"  지역 쏠림 검정 p={chi_reg.pvalue:.3f} -> {'판매량 대비 1등이 특정 지역에 몰림' if chi_reg.pvalue < 0.05 else '판매량 대비 지역 차이 없음'}")

# 14-2 명당 검증: 판매점별 2등 수로 기대 1등 수를 계산해 포아송 검정
sh = S.groupby(["판매점", "등수"]).size().unstack(fill_value=0)
sh["기대1등"] = sh[2] * ratio1
q1 = ratio1 / (1 + ratio1)  # 한 판매점의 (1등+2등) 중 1등이 차지할 기대 비율
sh["p값"] = [stats.binom.sf(o - 1, o + t2, q1) if o > 0 else 1.0 for o, t2 in zip(sh[1], sh[2])]
n_test = int((sh[1] > 0).sum())
sig = sh[(sh["p값"] < 0.05 / max(n_test, 1))]
top = sh.sort_values(1, ascending=False).head(10)
p(f"  1등 많이 나온 판매점 TOP10 (1등 회차 수 / 2등 회차 수 / 2등으로 본 기대 1등 / p값=1등+2등 중 1등 비율 검정):")
for k, r in top.iterrows():
    p(f"    {k.split('@')[0]:<20} 1등 {int(r[1])} / 2등 {int(r[2])} / 기대 {r['기대1등']:.1f} / p={r['p값']:.4f}")
p(f"  판매량(2등 수) 대비 1등이 통계적으로 과하게 많은 판매점 (다중검정 보정 후): {len(sig)}곳")
p(f"  1등-2등 수 상관(판매점별): {stats.spearmanr(sh[1], sh[2]).correlation:+.2f} -> 많이 파는 곳이 1등도 많이 나옴")

# 14-3 같은 판매점 1등 재발생 간격
first = S[S["등수"] == 1]
rep = first.groupby("판매점")["회차"].apply(sorted)
gaps = [b - a for v in rep for a, b in zip(v, v[1:])]
p(f"  1등을 2번 이상 낸 판매점 {int((rep.str.len()>=2).sum())}곳, 같은 곳 재당첨 간격 중앙값 {np.median(gaps):.0f}회")

# 14-4 직전 회차 1등 위치와 가까운지 (순열 검정)
def hav(a, b):
    la1, lo1, la2, lo2 = map(np.radians, (a[:, 0][:, None], a[:, 1][:, None], b[:, 0][None, :], b[:, 1][None, :]))
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(h))
by = {e: g[["위도", "경도"]].to_numpy() for e, g in first.groupby("회차")}
eps = sorted(by)
def mean_nn(order):
    ds = []
    for e1, e2 in zip(order, order[1:]):
        ds.append(hav(by[e2], by[e1]).min(axis=1).mean())
    return np.mean(ds)
obs_nn = mean_nn(eps)
perm = [mean_nn(list(rng.permutation(eps))) for _ in range(300)]
p(f"  1등 판매점과 직전 회차 가장 가까운 1등 판매점 거리 평균 {obs_nn:.1f}km "
  f"(회차 순서를 섞었을 때 {np.mean(perm):.1f}km, p={np.mean(np.array(perm) <= obs_nn):.3f})")

# 14-5 위치와 번호의 관계
pos = first.groupby("회차")[["위도", "경도"]].mean()
nums = pd.DataFrame(draws, index=df["회차"])
pos["합계"] = nums.loc[pos.index].sum(axis=1).to_numpy()
pos["홀수"] = (nums.loc[pos.index] % 2).sum(axis=1).to_numpy()
for col in ("합계", "홀수"):
    r_lat = stats.spearmanr(pos["위도"], pos[col])
    r_lng = stats.spearmanr(pos["경도"], pos[col])
    p(f"  1등 판매점 위도 vs 번호 {col}: 상관 {r_lat.correlation:+.3f} (p={r_lat.pvalue:.3f}), "
      f"경도 vs {col}: {r_lng.correlation:+.3f} (p={r_lng.pvalue:.3f})")
capital = first["시도"].isin(["서울", "경기", "인천"])
tabc = np.zeros((2, 9))
for e, cap in zip(first["회차"], capital):
    for n in nums.loc[e]:
        tabc[int(cap), (n - 1) // 5] += 1
p(f"  1등 판매점 수도권/비수도권 x 번호구간 독립성 검정 p={stats.chi2_contingency(tabc)[1]:.3f}")

# 14-5b 같은 회차 1등 판매점끼리 가까운지 (같은 회차 2등 위치에서 무작위로 뽑은 것과 비교)
pairs_obs, pairs_rand = [], []
sec_by = {e: g[["위도", "경도"]].to_numpy() for e, g in S[S["등수"] == 2].groupby("회차")}
for e, pts in by.items():
    if len(pts) >= 2 and e in sec_by and len(sec_by[e]) >= len(pts):
        dm = hav(pts, pts)
        pairs_obs.append(dm[np.triu_indices(len(pts), 1)].mean())
        rp = sec_by[e][rng.choice(len(sec_by[e]), len(pts), replace=False)]
        dr = hav(rp, rp)
        pairs_rand.append(dr[np.triu_indices(len(rp), 1)].mean())
p(f"  같은 회차 1등 판매점끼리 평균 거리 {np.mean(pairs_obs):.1f}km vs 같은 회차 2등 위치에서 무작위로 뽑으면 {np.mean(pairs_rand):.1f}km "
  f"(p={stats.mannwhitneyu(pairs_obs, pairs_rand).pvalue:.3f})")

# 14-6 1등 판매점 밀집 지역 (격자 0.05도, 약 5km)
first_g = first.assign(격자=(first["위도"] // 0.05).astype(int).astype(str) + "_" + (first["경도"] // 0.05).astype(int).astype(str))
sec_g = S[S["등수"] == 2].assign(격자=(S["위도"] // 0.05).astype(int).astype(str) + "_" + (S["경도"] // 0.05).astype(int).astype(str))
g = pd.DataFrame({"1등": first_g.groupby("격자").size(), "2등": sec_g.groupby("격자").size()}).fillna(0)
g["기대"] = g["2등"] * ratio1
g["p"] = [stats.binom.sf(int(o) - 1, int(o + t2), q1) if o > 0 else 1 for o, t2 in zip(g["1등"], g["2등"])]
sample_addr = first_g.groupby("격자")["주소"].first()
p("  1등이 가장 많이 나온 약 5km 구역 TOP5 (1등 / 2등으로 본 기대):")
for k, r in g.sort_values("1등", ascending=False).head(5).iterrows():
    p(f"    {' '.join(sample_addr[k].split()[:3])} 일대: 1등 {int(r['1등'])} / 기대 {r['기대']:.1f} (p={r['p']:.3f})")
p(f"  판매량 대비 1등이 유의하게 많은 구역 (다중검정 보정 후): {int((g['p'] < 0.05/len(g)).sum())}곳")

# ---------------------------------------------------------------- 15. 번호 간격·최소·최대
p("\n[15] 번호 사이 간격, 최솟값·최댓값")
srt = np.sort(draws, axis=1)
ssrt = np.sort(sim[:200000], axis=1)
gap_o, gap_s = np.diff(srt, axis=1).ravel(), np.diff(ssrt, axis=1).ravel()
p(f"  인접 번호 간격 평균 {gap_o.mean():.2f} (무작위 {gap_s.mean():.2f}), KS p={stats.ks_2samp(gap_o, gap_s).pvalue:.3f}")
p(f"  최대 간격 평균 {np.diff(srt,axis=1).max(1).mean():.2f} (무작위 {np.diff(ssrt,axis=1).max(1).mean():.2f}), "
  f"KS p={stats.ks_2samp(np.diff(srt,axis=1).max(1), np.diff(ssrt,axis=1).max(1)).pvalue:.3f}")
p(f"  가장 작은 번호 평균 {srt[:,0].mean():.2f} (무작위 {ssrt[:,0].mean():.2f}, p={stats.ks_2samp(srt[:,0], ssrt[:,0]).pvalue:.3f}), "
  f"가장 큰 번호 평균 {srt[:,5].mean():.2f} (무작위 {ssrt[:,5].mean():.2f}, p={stats.ks_2samp(srt[:,5], ssrt[:,5]).pvalue:.3f})")

# ---------------------------------------------------------------- 16. 숫자 성질
p("\n[16] 소수, 3의 배수, 공 색깔 구간, 끝자리 합")
PRIMES = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43}
def prop_test(fo, fs, label):
    vals = sorted(set(fs))
    o = np.array([np.sum(fo == v) for v in vals], float)
    e = np.array([np.mean(fs == v) * len(fo) for v in vals])
    keep = e >= 5
    o2 = np.append(o[keep], o[~keep].sum()); e2 = np.append(e[keep], e[~keep].sum())
    if e2[-1] == 0: o2, e2 = o2[:-1], e2[:-1]
    p(f"  {label}: 평균 {fo.mean():.2f} (무작위 {fs.mean():.2f}), 분포 검정 p={stats.chisquare(o2, e2*o2.sum()/e2.sum()).pvalue:.3f}")
prop_test(np.isin(srt, list(PRIMES)).sum(1), np.isin(ssrt, list(PRIMES)).sum(1), "소수 개수")
prop_test((srt % 3 == 0).sum(1), (ssrt % 3 == 0).sum(1), "3의 배수 개수")
prop_test((srt % 5 == 0).sum(1), (ssrt % 5 == 0).sum(1), "5의 배수 개수")
col = lambda a: np.minimum((a - 1) // 10, 4)  # 노랑1-10 파랑11-20 빨강21-30 회색31-40 초록41-45
prop_test(np.array([len(set(x)) for x in col(srt)]), np.array([len(set(x)) for x in col(ssrt)]), "색깔 구간 종류 수(5색 중)")
prop_test((srt % 10).sum(1), (ssrt % 10).sum(1), "끝자리 합")
prop_test(np.abs(np.diff(srt[:, [0, 5]], axis=1)).ravel(), np.abs(np.diff(ssrt[:, [0, 5]], axis=1)).ravel(), "최대-최소 범위")

# ---------------------------------------------------------------- 17. 시계열 자기상관
p("\n[17] 회차 흐름(시계열)에 규칙이 있는지")
from statsmodels.stats.diagnostic import acorr_ljungbox
for name, series in (("번호 합계", srt.sum(1)), ("홀수 개수", (srt % 2).sum(1)), ("가장 작은 번호", srt[:, 0]),
                     ("1등 당첨자 수(로그)", np.log1p(df["1등_당첨게임수"].to_numpy()))):
    lb = acorr_ljungbox(series, lags=[1, 5, 10, 52], return_df=True)
    p(f"  {name}: 자기상관 검정 p(1회 뒤)={lb['lb_pvalue'].iloc[0]:.3f}, p(5회)={lb['lb_pvalue'].iloc[1]:.3f}, "
      f"p(10회)={lb['lb_pvalue'].iloc[2]:.3f}, p(52회=1년)={lb['lb_pvalue'].iloc[3]:.3f}")
p("  (1등 당첨자 수는 판매량 추세 때문에 자기상관이 있는 게 정상. 번호 쪽이 중요)")

# ---------------------------------------------------------------- 18. 번호별 재출현 간격
p("\n[18] 각 번호가 다시 나오기까지 걸린 회차 (기하분포와 비교)")
gaps_all = []
for n in range(1, 46):
    idx = np.where((draws == n).any(1))[0]
    gaps_all += np.diff(idx).tolist()
gaps_all = np.array(gaps_all)
pg = 6 / 45
bins = list(range(1, 31)) + [10**6]
o_g = np.array([np.sum((gaps_all >= a) & (gaps_all < b)) for a, b in zip(bins[:-1], bins[1:])], float)
e_g = np.array([stats.geom(pg).cdf(b - 1) - stats.geom(pg).cdf(a - 1) for a, b in zip(bins[:-1], bins[1:])]) * len(gaps_all)
p(f"  평균 간격 {gaps_all.mean():.2f}회 (이론 {1/pg:.2f}회), 최장 {gaps_all.max()}회, "
  f"기하분포 적합 검정 p={stats.chisquare(o_g, e_g*o_g.sum()/e_g.sum()).pvalue:.3f}")
p(f"  간격 20회 이상 비율 {np.mean(gaps_all>=20)*100:.2f}% vs 이론 {(1-pg)**19*100:.2f}% (회차 수가 한정돼 긴 간격은 일부 잘림)")
cur_gap = {n: D - 1 - np.where((draws == n).any(1))[0].max() for n in range(1, 46)}
p("  현재 가장 오래 안 나온 번호: " + ", ".join(f"{n}번({g}회째)" for n, g in sorted(cur_gap.items(), key=lambda x: -x[1])[:6]))

# ---------------------------------------------------------------- 19. 마르코프 전이
p("\n[19] 번호 i가 나온 다음 회차에 번호 j가 나오는 경향 (45x45 전이표)")
T = np.zeros((45, 45))
for a_, b_ in zip(draws[:-1], draws[1:]):
    for i in a_:
        T[i - 1, b_ - 1] += 1
chi_t = stats.chi2_contingency(T)
p(f"  전이표 독립성 검정 p={chi_t[1]:.3f}")
expT = chi_t[3]
z = (T - expT) / np.sqrt(expT)
top_idx = np.dstack(np.unravel_index(np.argsort(-z.ravel())[:5], z.shape))[0]
p("  가장 강해 보이는 전이 TOP5: " + ", ".join(f"{i+1}->{j+1}({int(T[i,j])}회/기대{expT[i,j]:.1f})" for i, j in top_idx))
p(f"  (2,025칸을 보면 우연히 z>3인 칸이 {2025*stats.norm.sf(3):.1f}개쯤 나옴 / 실제 {int((z>3).sum())}개)")

# ---------------------------------------------------------------- 20. 보너스 -> 다음 회차
p("\n[20] 보너스 번호가 다음 회차 당첨번호로 나오는지")
bon = df["보너스번호"].to_numpy()
hit = np.array([bon[i - 1] in sets[i] for i in range(1, D)])
bt = stats.binomtest(int(hit.sum()), len(hit), 6 / 45)
p(f"  {hit.mean()*100:.2f}% (무작위 {6/45*100:.2f}%), p={bt.pvalue:.3f}")
hitb = np.array([bon[i] == bon[i - 1] for i in range(1, D)])
p(f"  보너스가 연속 2회 같은 번호: {hitb.sum()}회 (기대 {(D-1)/45:.1f}회)")

# ---------------------------------------------------------------- 21. 머신러닝 검증
p("\n[21] 머신러닝으로 '다음 회차에 이 번호가 나올까'를 예측해 보기 (시간순 분할)")
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
appear = np.zeros((D, 45), dtype=np.int8)
for i, r in enumerate(draws):
    appear[i, r - 1] = 1
feats, ys, ts = [], [], []
last = np.full(45, -1)
for t in range(D):
    if t >= 100:
        for n in range(45):
            feats.append([appear[t-10:t, n].sum(), appear[t-50:t, n].sum(), appear[t-100:t, n].sum(),
                          t - last[n], appear[t-1, n], n + 1, int(bon[t-1] == n + 1)])
            ys.append(appear[t, n]); ts.append(t)
    last[appear[t] == 1] = t
F, Y, TT = np.array(feats, float), np.array(ys), np.array(ts)
cut = int(D * 0.8)
tr, te = TT < cut, TT >= cut
for name, mdl in (("로지스틱 회귀", LogisticRegression(max_iter=1000)),
                  ("랜덤포레스트", RandomForestClassifier(n_estimators=300, min_samples_leaf=50, random_state=0, n_jobs=-1)),
                  ("그래디언트부스팅", GradientBoostingClassifier(random_state=0))):
    mdl.fit(F[tr], Y[tr])
    prob = mdl.predict_proba(F[te])[:, 1]
    auc = roc_auc_score(Y[te], prob)
    pred = prob.reshape(-1, 45)
    actual = Y[te].reshape(-1, 45)
    top6 = np.argsort(-pred, axis=1)[:, :6]
    hits = np.take_along_axis(actual, top6, axis=1).sum(1)
    p(f"  {name:<8} AUC {auc:.3f} (0.5=찍기), 상위 6개 골랐을 때 평균 {hits.mean():.3f}개 맞춤 (무작위 0.800), 검증 {len(hits)}회")
p("  -> AUC가 0.5 근처면 모델이 번호 출현을 전혀 구분하지 못한다는 뜻")

# ---------------------------------------------------------------- 22. 2등 당첨자 수
p("\n[22] 2등 당첨자 수에 영향을 주는 특징 (보너스 번호 포함 인기도)")
d5 = d2.copy()
s5 = shape(d5[NUM].to_numpy())
X5 = pd.DataFrame({"31이하개수": s5["31이하개수"], "합계/10": s5["합계"] / 10, "보너스31이하": (d5["보너스번호"] <= 31).astype(int)}, index=d5.index)
off5 = np.log(d5["3등_1게임당_당첨금"] * d5["3등_당첨게임수"])
for name in X5.columns:
    m5 = sm.GLM(d5["2등_당첨게임수"], sm.add_constant(X5[[name]]), family=sm.families.NegativeBinomial(alpha=0.05), offset=off5).fit()
    p(f"  {name:<10} 1 증가당 2등 당첨자 수 x{math.exp(m5.params[name]):.2f} (p={m5.pvalues[name]:.4f})")

# ---------------------------------------------------------------- 23. 당첨금 흐름
p("\n[23] 당첨금·판매 규모 흐름")
d6 = df[df["회차"] >= 262].copy()
d6["2등풀"] = d6["2등_1게임당_당첨금"] * d6["2등_당첨게임수"]
yr = d6.groupby(pd.to_datetime(d6["추첨일"]).dt.year).agg(회차수=("회차", "size"), 판매대용=("2등풀", "mean"),
                                                         일등수=("1등_당첨게임수", "mean"), 일등금=("1등_1게임당_당첨금", "median"))
for y, r in yr.iloc[::3].iterrows():
    p(f"  {y}년: 2등 총당첨금 평균 {r['판매대용']/1e8:.1f}억(판매량 지표), 1등 평균 {r['일등수']:.1f}명, 1등 1게임당 중앙값 {r['일등금']/1e8:.1f}억")
rho2 = stats.spearmanr(d6["2등풀"], d6["1등_당첨게임수"])
p(f"  판매량 지표 vs 1등 당첨자 수 상관 {rho2.correlation:+.2f} -> 많이 팔린 회차에 1등도 많음(당연한 결과)")

# ---------------------------------------------------------------- 요약
import re as _re
NUM_SEC = {"1", "2", "3", "4", "5", "6", "7", "11", "12", "15", "16", "17", "18", "19", "20"}
pv_all, sec = [], None
for ln in lines:
    m_ = _re.match(r"\s*\[(\d+)\]", ln)
    if m_:
        sec = m_.group(1)
        continue
    if sec in NUM_SEC and "1등 당첨자 수" not in ln and "1등 없음" not in ln:
        pv_all += [float(x) for x in _re.findall(r"p(?:\([^)]*\))?=([0-9.]+)", ln)]
p("\n[요약]")
p(f"  당첨번호 자체에 대한 검정 p값 {len(pv_all)}개 중 0.05 미만 {sum(v<0.05 for v in pv_all)}개 "
  f"(아무 패턴이 없어도 우연히 약 {len(pv_all)*0.05:.1f}개는 0.05 미만이 나옴), "
  f"전체 검정 수로 보정한 기준(0.05/{len(pv_all)}={0.05/len(pv_all):.4f}) 미만은 {sum(v<0.05/len(pv_all) for v in pv_all)}개")
p("  -> 당첨번호 자체(빈도, 반복, 쌍, 모양, 간격, 전이, 핫/콜드, 날짜, 당첨금, 위치)는 무작위와 구별되지 않는다.")
p("     머신러닝[21]도 AUC 0.5 근처라 번호를 예측할 수 있는 신호가 없다.")
p("  -> 판매점은 많이 파는 곳에서 1등도 많이 나올 뿐, 판매량(2등 수) 대비 1등이 과하게 많은 '명당'은 보정 후 없다.")
p("  -> 유의미한 패턴은 [8][13][22]: 31 이하·합계가 작은 조합을 사람들이 많이 골라서, 그 번호가 나오면 당첨자가 많아 1인당 당첨금이 줄어든다.")
p("  [8][13][22]는 번호가 아니라 '사람들이 고르는 번호'에 대한 패턴이라, 맞힐 확률이 아니라 1등 시 나눠 갖는 인원에 영향을 준다.")

if OUT:
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
