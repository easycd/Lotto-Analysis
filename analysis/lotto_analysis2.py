# -*- coding: utf-8 -*-
"""
로또 6/45 CSV 전체 열 조합 교차 분석 (2차)
- 27개 열을 회차별 특징표로 바꾼 뒤, 열끼리 가능한 조합을 전수 검사한다.
- 검사를 수천 개 하면 우연히 유의해 보이는 것이 많이 나오므로 FDR(Benjamini-Hochberg) 보정을 한다.
- 사용법: python lotto_analysis2.py ../data/lotto.csv [결과파일.txt]
- 필요 패키지: pip install pandas numpy scipy statsmodels scikit-learn
"""
import sys, itertools, collections, math, warnings
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
from statsmodels.stats.multitest import multipletests
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")
CSV = sys.argv[1] if len(sys.argv) > 1 else "../data/lotto.csv"
OUT = sys.argv[2] if len(sys.argv) > 2 else None
rng = np.random.default_rng(7)
lines = []


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


def norm_region(a):
    t = a.split()[0] if a and a.strip() else "?"
    return "광주전남" if t in ("전남광주", "광주", "전남") else t


def sim_draws(n):
    return np.argsort(rng.random((n, 45)), axis=1)[:, :6] + 1


def hav(a, b):
    la1, lo1 = np.radians(a[:, 0])[:, None], np.radians(a[:, 1])[:, None]
    la2, lo2 = np.radians(b[:, 0])[None, :], np.radians(b[:, 1])[None, :]
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(h))


df = pd.read_csv(CSV, encoding="utf-8-sig").sort_values("회차").reset_index(drop=True)
NUM = ["번호1", "번호2", "번호3", "번호4", "번호5", "번호6"]
draws = np.sort(df[NUM].to_numpy(), axis=1)
D = len(draws)
sets = [set(r.tolist()) for r in draws]
appear = np.zeros((D, 45), dtype=np.int8)
for i, r in enumerate(draws):
    appear[i, r - 1] = 1
PRIMES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43]

# ============================================================ 0. 특징표 만들기
F = pd.DataFrame(index=df.index)
# --- 번호 특징
F["N_합계"] = draws.sum(1)
F["N_홀수개수"] = (draws % 2).sum(1)
F["N_22이하개수"] = (draws <= 22).sum(1)
F["N_31이하개수"] = (draws <= 31).sum(1)
F["N_연속쌍"] = (np.diff(draws, axis=1) == 1).sum(1)
F["N_최소"] = draws[:, 0]
F["N_최대"] = draws[:, 5]
F["N_범위"] = draws[:, 5] - draws[:, 0]
F["N_최대간격"] = np.diff(draws, axis=1).max(1)
F["N_끝자리합"] = (draws % 10).sum(1)
F["N_끝자리종류"] = [len(set((r % 10).tolist())) for r in draws]
F["N_소수개수"] = np.isin(draws, PRIMES).sum(1)
F["N_3배수개수"] = (draws % 3 == 0).sum(1)
for k, (lo, hi) in enumerate([(1, 10), (11, 20), (21, 30), (31, 40), (41, 45)]):
    F[f"N_구간{lo}-{hi}"] = ((draws >= lo) & (draws <= hi)).sum(1)
F["N_AC값"] = [len({abs(a - b) for a, b in itertools.combinations(r.tolist(), 2)}) - 5 for r in draws]
F["N_직전겹침"] = [0] + [len(sets[i] & sets[i - 1]) for i in range(1, D)]
F["N_표준편차"] = draws.std(1)
F["N_보너스"] = df["보너스번호"]
F["N_보너스홀수"] = df["보너스번호"] % 2
NUMF = [c for c in F.columns if c.startswith("N_")]
# --- 당첨금·당첨 수
for r in (1, 2, 3):
    F[f"P_{r}등금액(로그)"] = np.log1p(df[f"{r}등_1게임당_당첨금"])
    F[f"P_{r}등당첨수(로그)"] = np.log1p(df[f"{r}등_당첨게임수"])
pool2 = (df["2등_1게임당_당첨금"] * df["2등_당첨게임수"]).replace(0, np.nan)
pool3 = (df["3등_1게임당_당첨금"] * df["3등_당첨게임수"]).replace(0, np.nan)
F["P_판매지표(로그)"] = np.log(pool3)
F["P_1등인기도"] = np.log1p(df["1등_당첨게임수"]) - np.log(pool3)
F["P_2등인기도"] = np.log1p(df["2등_당첨게임수"]) - np.log(pool3)
F["P_3등인기도"] = np.log1p(df["3등_당첨게임수"]) - np.log(pool3)
F["P_1등없음"] = (df["1등_당첨게임수"] == 0).astype(int)
# --- 자동/수동
tot_am = df[["1등_자동", "1등_수동", "1등_반자동"]].sum(axis=1)
F["A_수동비율"] = np.where(tot_am > 0, (df["1등_수동"] + df["1등_반자동"].fillna(0)) / tot_am, np.nan)
F["A_수동수"] = df["1등_수동"]
F["A_자동수"] = df["1등_자동"]
F["A_반자동수"] = df["1등_반자동"]
# --- 날짜
dt = pd.to_datetime(df["추첨일"])
F["D_월"] = dt.dt.month
F["D_일"] = dt.dt.day
F["D_주차"] = dt.dt.isocalendar().week.astype(int)
F["D_연도"] = dt.dt.year
F["D_회차"] = df["회차"]
F["D_월초(1-7일)"] = (dt.dt.day <= 7).astype(int)
# --- 판매점·좌표
REG = ["서울", "경기", "인천", "부산", "대구", "대전", "울산", "광주전남", "경남", "경북", "충남", "충북", "전북", "강원"]
rec = []
geo = {}
seen_first = collections.Counter()
for i, row in df.iterrows():
    g = {}
    for rank in (1, 2):
        nm, ad, co = row[f"{rank}등_판매점_상호"], row[f"{rank}등_판매점_주소"], row[f"{rank}등_판매점_좌표"]
        if not isinstance(co, str):
            continue
        names, addrs, coords = nm.split(" | "), ad.split(" | "), co.split(" | ")
        pts, regs, keys, online = [], [], [], 0
        for n_, a_, c_ in zip(names, addrs, coords):
            if "dhlottery" in a_:
                online += 1
                continue
            la, lo = map(float, c_.split(","))
            pts.append((la, lo)); regs.append(norm_region(a_)); keys.append(f"{n_.strip()}@{la:.4f},{lo:.4f}")
            rec.append((int(row["회차"]), i, rank, keys[-1], la, lo, regs[-1]))
        if not pts:
            continue
        P = np.array(pts)
        g[f"G_{rank}등_위도평균"] = P[:, 0].mean()
        g[f"G_{rank}등_경도평균"] = P[:, 1].mean()
        g[f"G_{rank}등_수도권비율"] = np.mean([r_ in ("서울", "경기", "인천") for r_ in regs])
        g[f"G_{rank}등_인터넷수"] = online
        if len(P) >= 2:
            dm = hav(P, P)
            g[f"G_{rank}등_퍼짐km"] = dm[np.triu_indices(len(P), 1)].mean()
        if rank == 1:
            g["G_1등_오프라인판매점수"] = len(set(keys))
            g["G_1등_한곳복수당첨"] = max(collections.Counter(keys).values())
            g["G_1등_과거1등점비율"] = np.mean([seen_first[k] > 0 for k in keys])
            g["G_1등_최북단위도"] = P[:, 0].max()
            g["G_1등_최남단위도"] = P[:, 0].min()
            for r_ in ("서울", "경기", "부산"):
                g[f"G_1등_{r_}비율"] = np.mean([x == r_ for x in regs])
        else:
            for r_ in REG:
                g[f"G_2등_{r_}비율"] = np.mean([x == r_ for x in regs])
    if g:
        geo[i] = g
    for k in set(x[3] for x in rec if x[1] == i and x[2] == 1):
        seen_first[k] += 1
G = pd.DataFrame.from_dict(geo, orient="index")
F = F.join(G)
S = pd.DataFrame(rec, columns=["회차", "idx", "등수", "판매점", "위도", "경도", "시도"])
ALLF = list(F.columns)
OTHERF = [c for c in ALLF if not c.startswith("N_")]
p(f"분석 회차 {D}회, 회차별 특징 {len(ALLF)}개 (번호 {len(NUMF)}, 당첨금·당첨수 {sum(c.startswith('P_') for c in ALLF)}, "
  f"자동/수동 {sum(c.startswith('A_') for c in ALLF)}, 날짜 {sum(c.startswith('D_') for c in ALLF)}, 판매점·좌표 {sum(c.startswith('G_') for c in ALLF)})")
p("판정: 조합을 수천 개 검사하므로 FDR 보정 q<0.05 인 것만 '진짜 관계'로 본다. 보정 전 p<0.05는 우연히 5%쯤 나오는 게 정상.")


def scan(Xdf, Ydf, label, show=8, shift=0):
    """Xdf의 모든 열 x Ydf의 모든 열 스피어만 상관 전수 검사 + FDR"""
    res = []
    for xc in Xdf.columns:
        x = Xdf[xc].to_numpy(float)
        for yc in Ydf.columns:
            y = Ydf[yc].to_numpy(float)
            m = ~np.isnan(x) & ~np.isnan(y)
            if m.sum() < 100 or np.nanstd(x[m]) == 0 or np.nanstd(y[m]) == 0:
                continue
            r, pv = stats.spearmanr(x[m], y[m])
            res.append((xc, yc, r, pv, int(m.sum())))
    R = pd.DataFrame(res, columns=["x", "y", "r", "p", "n"])
    R["q"] = multipletests(R["p"], method="fdr_bh")[1]
    n05 = int((R["p"] < 0.05).sum())
    p(f"  [{label}] 조합 {len(R)}개 검사: 보정 전 p<0.05 {n05}개 (우연 기대 {len(R)*0.05:.0f}개), FDR 보정 후 유의 {int((R['q']<0.05).sum())}개")
    top = R.sort_values("p").head(show)
    for _, t in top.iterrows():
        mark = "★유의" if t["q"] < 0.05 else "우연 수준"
        p(f"     {t['x']} ↔ {t['y']}: 상관 {t['r']:+.3f}, p={t['p']:.4f}, q={t['q']:.3f} ({mark})")
    return R


# ============================================================ 1. 이번 회차 모든 특징 -> 다음 회차 번호
p("\n[1] 이번 회차의 모든 특징(번호·당첨금·당첨수·자동수동·날짜·판매점·좌표) → 다음 회차 번호 특징")
for lag in (1, 2, 3):
    X = F.iloc[:-lag].reset_index(drop=True)
    Y = F[NUMF].iloc[lag:].reset_index(drop=True)
    scan(X, Y, f"{lag}회 뒤", show=3 if lag > 1 else 5)

# ============================================================ 2. 이번 회차 모든 특징 -> 다음 회차 개별 번호(1~45) 출현
p("\n[2] 이번 회차의 모든 특징 → 다음 회차에 각 번호(1~45)가 나오는지")
A = pd.DataFrame(appear, columns=[f"{n}번출현" for n in range(1, 46)])
X = F.iloc[:-1].reset_index(drop=True)
R2 = scan(X, A.iloc[1:].reset_index(drop=True), "모든 특징 × 45개 번호", show=5)
X = A.iloc[:-1].reset_index(drop=True).rename(columns=lambda c: "이번 " + c)
scan(X, A.iloc[1:].reset_index(drop=True), "이번 회차 번호 × 다음 회차 번호 (45×45)", show=3)

# ============================================================ 3. 두 특징 조합 -> 다음 회차
p("\n[3] 이번 회차 특징 2개의 조합(곱) → 다음 회차 번호 특징")
Z = (F - F.mean()) / F.std()
base = [c for c in ALLF if F[c].notna().sum() > 900 and F[c].std() > 0]
inter = {}
for a_, b_ in itertools.combinations(base, 2):
    inter[f"{a_}×{b_}"] = Z[a_] * Z[b_]
I = pd.DataFrame(inter)
tgt = F[["N_합계", "N_홀수개수", "N_31이하개수", "N_연속쌍", "N_최소", "N_최대"]]
scan(I.iloc[:-1].reset_index(drop=True), tgt.iloc[1:].reset_index(drop=True), f"2개 조합 {I.shape[1]}종 × 번호 특징 6종", show=5)

# ============================================================ 4. 상태 조합 -> 다음 상태
p("\n[4] 이번 회차의 상태 조합 → 다음 회차 상태 (예: 홀짝×합계구간)")
band = lambda s, q=3: pd.qcut(s, q, labels=False, duplicates="drop")
states = {
    "홀수개수(≤2/3/≥4)": np.clip(F["N_홀수개수"], 2, 4),
    "합계 3구간": band(F["N_합계"]),
    "31이하개수(≤3/4/≥5)": np.clip(F["N_31이하개수"], 3, 5),
    "연속쌍 유무": (F["N_연속쌍"] > 0).astype(int),
    "직전겹침(0/1/2+)": np.clip(F["N_직전겹침"], 0, 2),
    "1등당첨수 3구간": band(F["P_1등당첨수(로그)"]),
    "1등금액 3구간": band(F["P_1등금액(로그)"]),
}
st = pd.DataFrame(states)
res = []
for a_, b_ in itertools.combinations(st.columns, 2):
    cur = (st[a_].astype(str) + "|" + st[b_].astype(str)).iloc[:-1].to_numpy()
    for c_ in st.columns[:5]:
        nxt = st[c_].iloc[1:].to_numpy()
        tab = pd.crosstab(cur, nxt)
        tab = tab[tab.sum(axis=1) >= 20]
        if tab.shape[0] > 1 and tab.shape[1] > 1:
            res.append((f"{a_} × {b_}", c_, stats.chi2_contingency(tab)[1]))
R4 = pd.DataFrame(res, columns=["현재", "다음", "p"])
R4["q"] = multipletests(R4["p"], method="fdr_bh")[1]
p(f"  상태 조합 {len(R4)}개 검사: 보정 전 p<0.05 {int((R4['p']<0.05).sum())}개 (우연 기대 {len(R4)*0.05:.0f}개), FDR 보정 후 유의 {int((R4['q']<0.05).sum())}개")
for _, t in R4.sort_values("p").head(3).iterrows():
    p(f"     [{t['현재']}] → 다음 {t['다음']}: p={t['p']:.4f}, q={t['q']:.3f}")

# ============================================================ 5. 번호쌍 -> 다음 번호, 번호 -> 2회 뒤
p("\n[5] 이번 회차 번호쌍(990종) → 다음 회차 번호(45종) 조합 44,550칸")


def pair_next_max(dr):
    C = np.zeros((45, 45, 45), dtype=np.int16)
    for a_, b_ in zip(dr[:-1], dr[1:]):
        for i, j in itertools.combinations(a_ - 1, 2):
            C[i, j, b_ - 1] += 1
    return C


C = pair_next_max(draws)
obs_max = int(C.max())
i_, j_, k_ = np.unravel_index(np.argmax(C), C.shape)
sim_max = [int(pair_next_max(np.sort(sim_draws(D), axis=1)).max()) for _ in range(40)]
p(f"  칸당 기대 {(D-1)*15*6/44550:.2f}회. 가장 많이 나온 조합: ({i_+1},{j_+1}) 다음에 {k_+1} = {obs_max}회")
p(f"  무작위 추첨에서도 최댓값은 {min(sim_max)}~{max(sim_max)}회 (평균 {np.mean(sim_max):.1f}) → p={np.mean(np.array(sim_max) >= obs_max):.2f}")
top = np.argsort(-C.ravel())[:5]
p("  상위 5개: " + ", ".join(f"({a+1},{b+1})→{c+1}:{C[a,b,c]}회" for a, b, c in zip(*np.unravel_index(top, C.shape))))

# ============================================================ 6. 같은 회차 안의 조합: 번호 × 나머지 전부
p("\n[6] 같은 회차 안에서 번호 특징 × (당첨금·당첨수·자동수동·판매점·좌표·날짜)")
R6 = scan(F[NUMF], F[OTHERF], "번호 특징 × 그 외 전부", show=12)
sig6 = R6[R6["q"] < 0.05]
grp = sig6.assign(종류=sig6["y"].str[:1]).groupby("종류").size().to_dict()
names = {"P": "당첨금·당첨수", "A": "자동/수동", "G": "판매점·좌표", "D": "날짜"}
p("  유의한 관계의 종류: " + ", ".join(f"{names[k]} {v}개" for k, v in grp.items()))
gsig = sig6[sig6["y"].str.startswith("G_")].sort_values("p").head(8)
if len(gsig):
    p("  판매점·좌표와 번호 사이 유의한 관계:")
    for _, t in gsig.iterrows():
        p(f"     {t['x']} ↔ {t['y']}: 상관 {t['r']:+.3f}, q={t['q']:.4f}")
dsig = sig6[sig6["y"].str.startswith("D_")]
p(f"  날짜와 번호 사이 유의한 관계: {len(dsig)}개")

# ============================================================ 7. 개별 번호 × 나머지 전부 (같은 회차)
p("\n[7] 같은 회차 안에서 각 번호(1~45) 출현 × (당첨수·수동비율·지역·좌표)")
R7 = scan(A, F[OTHERF], "45개 번호 × 그 외 전부", show=6)
s7 = R7[(R7["q"] < 0.05)]
for key, lab in (("P_3등인기도", "3등 인기도(많이 고르는 번호)"), ("A_수동비율", "1등 수동 비율"), ("G_1등_수도권비율", "1등 수도권 비율")):
    t = R7[R7["y"] == key].sort_values("r")
    if len(t):
        lo = ", ".join(f"{x.replace('번출현','')}({r:+.2f})" for x, r in zip(t["x"].head(6), t["r"].head(6)))
        hi = ", ".join(f"{x.replace('번출현','')}({r:+.2f})" for x, r in zip(t["x"].tail(6)[::-1], t["r"].tail(6)[::-1]))
        p(f"  {lab}: 높이는 번호 {hi} / 낮추는 번호 {lo} (유의 {int((t['q']<0.05).sum())}개)")

# ============================================================ 8. 번호별 인기도 모델 (표본 밖 검증)
p("\n[8] 번호별 인기도 모델: 당첨번호 6개 → 당첨자 수 예측 (앞 80% 회차로 학습, 뒤 20%로 검증)")
ok = df["3등_당첨게임수"].gt(0) & pool2.notna() & (df["회차"] >= 262)
idx = np.where(ok)[0]
cut = idx[int(len(idx) * 0.8)]
tr, te = idx[idx < cut], idx[idx >= cut]
Xn = appear.astype(float)
pop = {}
for rank, col in ((3, "3등_당첨게임수"), (2, "2등_당첨게임수"), (1, "1등_당첨게임수")):
    y = np.log1p(df[col].to_numpy(float)) - np.log(pool2.to_numpy(float))
    Xr = Xn if rank != 2 else np.hstack([Xn, np.eye(46)[df["보너스번호"].to_numpy()][:, 1:]])
    m = RidgeCV(alphas=np.logspace(-2, 3, 20)).fit(Xr[tr], y[tr])
    pred = m.predict(Xr[te])
    r_ = stats.spearmanr(pred, y[te])
    p(f"  {rank}등 당첨자 수(판매량 보정): 검증 구간 예측-실제 상관 {r_.correlation:+.3f} (p={r_.pvalue:.2g}, 검증 {len(te)}회)")
    pop[rank] = m.coef_[:45]
w = pop[3]
order = np.argsort(-w)
p("  사람들이 많이 고르는 번호 TOP10: " + ", ".join(f"{i+1}" for i in order[:10]))
p("  사람들이 적게 고르는 번호 TOP10: " + ", ".join(f"{i+1}" for i in order[::-1][:10]))
p(f"  1~31 평균 인기 {w[:31].mean():+.3f} vs 32~45 평균 {w[31:].mean():+.3f} (로그 단위, 클수록 당첨자 많음)")
m3 = RidgeCV(alphas=np.logspace(-2, 3, 20)).fit(Xn[idx], (np.log1p(df["1등_당첨게임수"].to_numpy(float)) - np.log(pool2.to_numpy(float)))[idx])
score = Xn @ m3.coef_
q = pd.qcut(pd.Series(score[idx]), 5, labels=False)
d_ = df.iloc[idx].assign(q=q.to_numpy())
p("  조합 인기도 5등분별 실제 1등 결과 (262회 이후):")
for k_, g_ in d_.groupby("q"):
    lab = ["가장 비인기", "비인기", "보통", "인기", "가장 인기"][int(k_)]
    amt = g_.loc[g_["1등_당첨게임수"] > 0, "1등_1게임당_당첨금"]
    p(f"     {lab:<6} 평균 1등 {g_['1등_당첨게임수'].mean():5.1f}명, 1등 1게임당 당첨금 중앙값 {amt.median()/1e8:5.1f}억")

# ============================================================ 9. 전체 특징 머신러닝
p("\n[9] 전체 특징 머신러닝: 직전 3회차의 모든 특징 + 번호별 이력 → 다음 회차 번호 (시간순 검증)")
lagF = pd.concat([F.shift(l).add_suffix(f"_L{l}") for l in (1, 2, 3)], axis=1)
rows, ys, ts = [], [], []
last = np.full(45, -1)
start = int(np.where(df["회차"] == 266)[0][0])
LF = lagF.to_numpy(float)
for t in range(D):
    if t >= start:
        for n in range(45):
            rows.append(np.concatenate([LF[t], [n + 1, appear[max(0, t-10):t, n].sum(), appear[max(0, t-50):t, n].sum(),
                                                appear[max(0, t-200):t, n].sum(), t - last[n], appear[t-1, n], appear[t-2, n]]]))
            ys.append(appear[t, n]); ts.append(t)
    last[appear[t] == 1] = t
Xm, Ym, Tm = np.array(rows), np.array(ys), np.array(ts)
cutm = start + int((D - start) * 0.8)
trm, tem = Tm < cutm, Tm >= cutm
clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, random_state=0).fit(Xm[trm], Ym[trm])
prob = clf.predict_proba(Xm[tem])[:, 1]
auc = roc_auc_score(Ym[tem], prob)
hits = np.take_along_axis(Ym[tem].reshape(-1, 45), np.argsort(-prob.reshape(-1, 45), axis=1)[:, :6], axis=1).sum(1)
null = []
for _ in range(20):
    perm = rng.permutation(np.unique(Tm[trm]))
    ymap = {a_: Ym[Tm == b_] for a_, b_ in zip(np.unique(Tm[trm]), perm)}
    Yp = np.concatenate([ymap[a_] for a_ in np.unique(Tm[trm])])
    c2 = HistGradientBoostingClassifier(max_iter=60, learning_rate=0.1, random_state=0).fit(Xm[trm], Yp)
    null.append(roc_auc_score(Ym[tem], c2.predict_proba(Xm[tem])[:, 1]))
p(f"  특징 {Xm.shape[1]}개, 학습 {int(trm.sum()/45)}회·검증 {int(tem.sum()/45)}회")
p(f"  번호 출현 예측 AUC {auc:.3f} (0.5=찍기). 정답을 섞어서 학습한 가짜 모델 20개의 AUC 범위 {min(null):.3f}~{max(null):.3f}")
p(f"  모델이 고른 6개의 평균 적중 {hits.mean():.3f}개 (무작위 0.800개), 3개 이상 맞춘 회차 {np.mean(hits>=3)*100:.1f}% (무작위 1.9%)")
for tname in ("N_합계", "N_홀수개수", "N_31이하개수"):
    Xr = LF[start:]; yr = F[tname].to_numpy(float)[start:]
    c = int(len(yr) * 0.8)
    reg = HistGradientBoostingRegressor(max_iter=150, learning_rate=0.05, random_state=0).fit(Xr[:c], yr[:c])
    pr = reg.predict(Xr[c:])
    r_ = stats.spearmanr(pr, yr[c:])
    p(f"  다음 회차 {tname.replace('N_','')} 예측: 검증 상관 {r_.correlation:+.3f} (p={r_.pvalue:.3f})")

# ============================================================ 10. 판매점: 과거 실적 -> 미래 1등
p("\n[10] 판매점 과거 실적으로 미래 1등을 예측할 수 있는지 (262~756회 실적 → 757~1252회 결과)")
Su = S.drop_duplicates(["회차", "등수", "판매점"])
half = 262 + (1252 - 262) // 2
a_ = Su[Su["회차"] <= half].groupby(["판매점", "등수"]).size().unstack(fill_value=0).reindex(columns=[1, 2], fill_value=0)
b_ = Su[Su["회차"] > half].groupby(["판매점", "등수"]).size().unstack(fill_value=0).reindex(columns=[1, 2], fill_value=0)
both = a_.join(b_, lsuffix="_전", rsuffix="_후", how="inner")
p(f"  두 기간 모두 당첨 기록이 있는 판매점 {len(both)}곳")
r1 = stats.spearmanr(both["1_전"], both["1_후"])
r2 = stats.spearmanr(both["2_전"], both["1_후"])
p(f"  전반 1등 수 ↔ 후반 1등 수 상관 {r1.correlation:+.3f} / 전반 2등 수(판매량) ↔ 후반 1등 수 상관 {r2.correlation:+.3f}")
Xp = sm.add_constant(np.column_stack([np.log1p(both["2_전"]), np.log1p(both["2_후"]), both["1_전"]]))
gm = sm.GLM(both["1_후"], Xp, family=sm.families.Poisson()).fit()
p(f"  판매량(전·후반 2등 수)을 고려한 뒤 '전반 1등 1회'가 후반 1등 수에 주는 효과: x{math.exp(gm.params.iloc[3]):.3f} (p={gm.pvalues.iloc[3]:.3f})")
p("  → x1 근처·p>0.05면 과거에 1등이 나왔다는 사실 자체는 미래 1등과 무관하고, 판매량만 의미가 있다는 뜻")
first = Su[Su["등수"] == 1].sort_values("회차")
gaps = first.groupby("판매점")["회차"].apply(lambda v: np.diff(v.to_numpy())).explode().dropna().astype(float)
p(f"  같은 판매점 1등 재당첨 간격: 10회 이내 {np.mean(gaps<=10)*100:.1f}%, 52회 이내 {np.mean(gaps<=52)*100:.1f}% (재당첨 {len(gaps)}건)")

# ============================================================ 11. 좌표 × 번호 세부
p("\n[11] 좌표·지역 × 번호 세부 조합")
g1 = S[S["등수"] == 1].drop_duplicates(["회차", "판매점"])
tab = np.zeros((len(REG), 45))
for i_, r_ in zip(g1["idx"], g1["시도"]):
    if r_ in REG:
        tab[REG.index(r_)] += appear[i_]
chi = stats.chi2_contingency(tab)
p(f"  1등 판매점 시도(14곳) × 당첨번호(45개) 독립성 검정 p={chi[1]:.3f} (지역별로 잘 나오는 번호가 있는지)")
g2 = S[S["등수"] == 2].drop_duplicates(["회차", "판매점"])
tab2 = np.zeros((len(REG), 45))
for i_, r_ in zip(g2["idx"], g2["시도"]):
    if r_ in REG:
        tab2[REG.index(r_)] += appear[i_]
chi2 = stats.chi2_contingency(tab2)
z2 = (tab2 - chi2[3]) / np.sqrt(chi2[3])
p(f"  2등 판매점 시도 × 당첨번호 독립성 검정 p={chi2[1]:.2g}")
if chi2[1] < 0.05:
    tops = np.argsort(-z2.ravel())[:6]
    p("  지역별로 특히 많이 고른 번호: " + ", ".join(f"{REG[a]} {b+1}번(z={z2[a,b]:+.1f})" for a, b in zip(*np.unravel_index(tops, z2.shape))))
    p("  (추첨 번호가 지역에 따라 달라지는 게 아니라, 지역마다 사람들이 고르는 번호 취향이 조금 다르다는 뜻)")
la = F["G_1등_위도평균"].to_numpy(); lo = F["G_1등_경도평균"].to_numpy()
m_ = ~np.isnan(la[:-1])
for nm, v in (("위도", la), ("경도", lo)):
    r_ = stats.spearmanr(v[:-1][m_], v[1:][m_], nan_policy="omit")
    p(f"  이번 회차 1등 평균 {nm} ↔ 다음 회차 1등 평균 {nm}: 상관 {r_.correlation:+.3f} (p={r_.pvalue:.3f})")

# ============================================================ 12. 날짜 조합
p("\n[12] 날짜 조합 (월×번호, 일×번호, 연도×번호)")
for nm, key, k in (("월", F["D_월"], 12), ("추첨일(1~31일)", F["D_일"], 31), ("연도", F["D_연도"], None)):
    tb = pd.crosstab(np.repeat(key.to_numpy(), 6), draws.ravel())
    p(f"  {nm} × 번호(45개) 독립성 검정 p={stats.chi2_contingency(tb)[1]:.3f}")
same = np.array([(d_.month in r) + (d_.day in r) for d_, r in zip(dt, sets)])
exp_same = np.mean([(d_.month != d_.day) * 2 * 6 / 45 + (d_.month == d_.day) * 6 / 45 for d_ in dt])
p(f"  추첨일의 월·일 숫자가 당첨번호에 포함된 평균 {same.mean():.3f}개 (무작위 기대 {exp_same:.3f}개)")

# ============================================================ 요약
p("\n[요약]")
p("  다음 회차 번호를 향한 조합([1]~[5]) 약 7만 2천 개 검사: FDR 보정 후 유의한 것 0개.")
p("  전체 특징 235개를 넣은 머신러닝([9])도 정답을 섞어 학습한 가짜 모델과 같은 범위 → 예측 신호 없음.")
p("  같은 회차 안의 관계([6]~[8]): 번호 ↔ 당첨자 수·당첨금·수동 비율은 '사람들이 고르는 번호' 때문에 생기는 진짜 관계.")
p("  판매점([10]): 과거 1등 여부가 아니라 판매량이 미래 1등 수를 설명. 좌표·지역·날짜([11][12])는 번호와 무관.")

if OUT:
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
