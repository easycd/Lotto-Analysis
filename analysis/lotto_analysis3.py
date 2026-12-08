# -*- coding: utf-8 -*-
"""
로또 6/45 규칙 전수 탐색 (3차)
 1) CSV의 모든 열을 연결해 '번호별 신호'를 만들고, 그 신호로 번호 6개를 고르는 규칙 2만여 개를 자동 생성
 2) 탐색 구간(A)에서 가장 잘 맞는 규칙을 찾고, 확인 구간(B)과 최종 구간(C)에서 다시 검증
 3) 공·추첨기 편향 지속성, 여러 장 구매 시 당첨 확률, 비인기 조합의 기대 수령액 계산
사용법: python lotto_analysis3.py ../data/lotto.csv [결과파일.txt]
필요 패키지: pip install pandas numpy scipy scikit-learn
"""
import sys, itertools, math, warnings
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import RidgeCV, LogisticRegression
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")
CSV = sys.argv[1] if len(sys.argv) > 1 else "../data/lotto.csv"
OUT = sys.argv[2] if len(sys.argv) > 2 else None
rng = np.random.default_rng(2026)
lines = []


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    lines.append(s)


df = pd.read_csv(CSV, encoding="utf-8-sig").sort_values("회차").reset_index(drop=True)
NUM = ["번호1", "번호2", "번호3", "번호4", "번호5", "번호6"]
draws = np.sort(df[NUM].to_numpy(), axis=1)
D = len(draws)
appear = np.zeros((D, 45))
for i, r in enumerate(draws):
    appear[i, r - 1] = 1
bonus = df["보너스번호"].to_numpy()
dt = pd.to_datetime(df["추첨일"])
month, day = dt.dt.month.to_numpy(), dt.dt.day.to_numpy()
week = dt.dt.isocalendar().week.to_numpy().astype(int)
epi = df["회차"].to_numpy()
nums = np.arange(1, 46)
pos = (nums - 23) / 13.0
par = np.where(nums % 2 == 1, 1.0, -1.0)
COMB = math.comb(45, 6)

# ------------------------------------------------------------------ 판매점·좌표 회차별 요약
lat1, lng1, cap1 = np.full(D, np.nan), np.full(D, np.nan), np.full(D, np.nan)
for i, (ad, co) in enumerate(zip(df["1등_판매점_주소"], df["1등_판매점_좌표"])):
    if not isinstance(co, str):
        continue
    pts, caps = [], []
    for a_, c_ in zip(ad.split(" | "), co.split(" | ")):
        if "dhlottery" in a_ or not c_:
            continue
        la, lo = map(float, c_.split(","))
        pts.append((la, lo)); caps.append(a_.split()[0] in ("서울", "경기", "인천"))
    if pts:
        P = np.array(pts)
        lat1[i], lng1[i], cap1[i] = P[:, 0].mean(), P[:, 1].mean(), np.mean(caps)

pool2 = (df["2등_1게임당_당첨금"] * df["2등_당첨게임수"]).replace(0, np.nan)
pool3 = (df["3등_1게임당_당첨금"] * df["3등_당첨게임수"]).replace(0, np.nan)
tot_am = df[["1등_자동", "1등_수동", "1등_반자동"]].sum(axis=1)
manual = pd.Series(np.where(tot_am > 0, (df["1등_수동"].fillna(0) + df["1등_반자동"].fillna(0)) / tot_am, np.nan))


def prevz(v):
    """직전 회차 값을 '그 이전까지의 평균·표준편차'로 표준화 (미래 정보 사용 안 함)"""
    s = pd.Series(np.asarray(v, float))
    sh = s.shift(1)
    z = (sh - sh.expanding(20).mean().shift(1)) / sh.expanding(20).std().shift(1)
    return z.fillna(0).to_numpy()


# ================================================================== 1. 번호별 신호 만들기
names, X = [], []


def add(name, arr):
    names.append(name)
    X.append(np.asarray(arr, float))


cs = np.vstack([np.zeros((1, 45)), np.cumsum(appear, axis=0)])
for w in (3, 5, 10, 20, 30, 50, 100, 200):
    add(f"최근{w}회 출현수", np.array([cs[t] - cs[max(0, t - w)] for t in range(D)]))
add("전체 누적 출현수", cs[:-1])
for k in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 13, 26, 52):
    a = np.zeros((D, 45)); a[k:] = appear[:-k]
    add(f"{k}회 전 출현", a)
a = np.zeros((D, 45)); a[2:] = appear[1:-1] * appear[:-2]
add("최근 2회 연속 출현", a)
prev = np.zeros((D, 45)); prev[1:] = appear[:-1]
nb = np.zeros((D, 45)); nb[:, 1:] += prev[:, :-1]; nb[:, :-1] += prev[:, 1:]
add("직전 번호의 이웃(±1)", nb)
nb2 = np.zeros((D, 45)); nb2[:, 2:] += prev[:, :-2]; nb2[:, :-2] += prev[:, 2:]
add("직전 번호의 ±2", nb2)
Dg = (nums[:, None] % 10 == nums[None, :] % 10).astype(float); np.fill_diagonal(Dg, 0)
add("직전 번호와 같은 끝자리", prev @ Dg)
Rw = ((nums[:, None] - 1) // 7 == (nums[None, :] - 1) // 7).astype(float); np.fill_diagonal(Rw, 0)
add("직전 번호와 같은 용지 줄", prev @ Rw)
add("직전 번호의 거울수(46-n)", prev[:, ::-1])
bl = np.zeros((D, 45)); bl[np.arange(1, D), bonus[:-1] - 1] = 1
add("직전 보너스 번호", bl)
bn = np.zeros((D, 45)); bn[:, 1:] += bl[:, :-1]; bn[:, :-1] += bl[:, 1:]
add("직전 보너스의 이웃", bn)

gap, co, tr, seas, tr2 = (np.zeros((D, 45)) for _ in range(5))
last = np.full(45, -50.0); C2 = np.zeros((45, 45)); T2 = np.zeros((45, 45)); T3 = np.zeros((45, 45))
mc = np.zeros((13, 45)); mn = np.zeros(13)
for t in range(D):
    gap[t] = t - last
    if t >= 1:
        co[t] = appear[t - 1] @ C2
        tr[t] = appear[t - 1] @ T2
    if t >= 2:
        tr2[t] = appear[t - 2] @ T3
    seas[t] = mc[month[t]] / max(mn[month[t]], 1)
    last[appear[t] == 1] = t
    o = np.outer(appear[t], appear[t]); np.fill_diagonal(o, 0); C2 += o
    if t >= 1:
        T2 += np.outer(appear[t - 1], appear[t])
    if t >= 2:
        T3 += np.outer(appear[t - 2], appear[t])
    mc[month[t]] += appear[t]; mn[month[t]] += 1
add("안 나온 기간(간격)", gap)
add("직전 번호들과 과거 동반출현", co)
add("직전 번호 다음에 나온 이력(전이)", tr)
add("2회 전 번호 다음다음에 나온 이력", tr2)
add("같은 달 과거 출현율", seas)
add("추첨 월과 같은 번호", (nums[None, :] == month[:, None]))
add("추첨 일과 같은 번호", (nums[None, :] == day[:, None]))
add("추첨 주차와 같은 번호", (nums[None, :] == week[:, None]))
add("회차를 45로 나눈 나머지 번호", (nums[None, :] == (epi % 45 + 1)[:, None]))
sc = {
    "직전 합계": draws.sum(1), "직전 1등 당첨자 수": np.log1p(df["1등_당첨게임수"]),
    "직전 1등 당첨금": np.log1p(df["1등_1게임당_당첨금"]), "직전 2등 당첨자 수": np.log1p(df["2등_당첨게임수"]),
    "직전 3등 당첨자 수": np.log1p(df["3등_당첨게임수"]), "직전 판매 규모": np.log(pool3.fillna(pool3.median())),
    "직전 1등 수동 비율": manual, "직전 1등 판매점 평균 위도": lat1, "직전 1등 판매점 평균 경도": lng1,
    "직전 1등 수도권 비율": cap1,
}
for k, v in sc.items():
    add(f"{k}×번호 크기", prevz(v)[:, None] * pos[None, :])
add("직전 홀수 개수×홀짝", prevz((draws % 2).sum(1))[:, None] * par[None, :])
add("직전 1등 당첨자 수×홀짝", prevz(np.log1p(df["1등_당첨게임수"]))[:, None] * par[None, :])
add("직전 1등 판매점 위도×홀짝", prevz(lat1)[:, None] * par[None, :])

Phi = np.stack(X, axis=2)                       # (회차, 번호, 신호)
mu = Phi.mean(axis=1, keepdims=True); sd = Phi.std(axis=1, keepdims=True)
Phi = np.where(sd > 0, (Phi - mu) / np.where(sd > 0, sd, 1), 0.0)   # 회차 안에서 번호끼리 표준화
Fn = Phi.shape[2]
START = 200
A = np.arange(START, 800); B = np.arange(800, 1026); C = np.arange(1026, D)
ev = np.arange(START, D); T = len(ev)
Pe, Ye = Phi[ev], appear[ev]
ia, ib, ic = A - START, B - START, C - START
VAR = 6 * (6 / 45) * (39 / 45) * (39 / 44)     # 고른 6개 중 맞는 개수의 분산(무작위)
z_of = lambda m, n: (m - 0.8) / math.sqrt(VAR / n)
p_of = lambda m, n: stats.norm.sf(z_of(m, n))
p(f"회차 {D}회, 번호별 신호 {Fn}종 (빈도·간격·전이·동반출현·보너스·날짜·당첨금·당첨자 수·수동 비율·판매점 좌표 연결)")
p(f"구간: 탐색 A={epi[A[0]]}~{epi[A[-1]]}회({len(A)}회), 확인 B={epi[B[0]]}~{epi[B[-1]]}회({len(B)}회), 최종 C={epi[C[0]]}~{epi[C[-1]]}회({len(C)}회)")
p("규칙 = '신호 점수가 높은 번호 6개를 산다'. 무작위로 6개를 사면 회차당 평균 0.800개 맞음.")

# ================================================================== 2. 규칙 생성
W, labels = [], []
for f in range(Fn):
    for s in (1, -1):
        w = np.zeros(Fn); w[f] = s; W.append(w); labels.append(f"{names[f]} {'높은' if s > 0 else '낮은'} 번호")
n_single = len(W)
for f, g in itertools.combinations(range(Fn), 2):
    for s1, s2 in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
        w = np.zeros(Fn); w[f] = s1; w[g] = s2; W.append(w)
        labels.append(f"[{names[f]} {'↑' if s1 > 0 else '↓'}] + [{names[g]} {'↑' if s2 > 0 else '↓'}]")
n_pair = len(W) - n_single
N_RAND = 20000
for _ in range(N_RAND):
    k = rng.integers(3, 7); idx = rng.choice(Fn, k, replace=False)
    w = np.zeros(Fn); w[idx] = rng.normal(size=k); W.append(w)
    labels.append("복합: " + ", ".join(f"{names[i]}({w[i]:+.1f})" for i in idx))
W = np.array(W).T
K = W.shape[1]
jit = 1e-6 * rng.random((T, 45, 1))
picks = np.zeros((T, 6, K), dtype=np.int8)
hits = np.zeros((T, K), dtype=np.int8)
BATCH = 400
for s in range(0, K, BATCH):
    S = Pe @ W[:, s:s + BATCH] + jit
    idx = np.argpartition(-S, 5, axis=1)[:, :6, :]
    picks[:, :, s:s + BATCH] = idx
    hits[:, s:s + BATCH] = np.take_along_axis(np.broadcast_to(Ye[:, :, None], S.shape), idx, axis=1).sum(1)
mA, mB, mC = hits[ia].mean(0), hits[ib].mean(0), hits[ic].mean(0)
p(f"\n[1] 규칙 {K:,}개 생성: 단일 신호 {n_single}개, 신호 2개 조합 {n_pair:,}개, 신호 3~6개 복합 {N_RAND:,}개")

# ---- 2-1 탐색 구간에서 제일 잘 맞는 규칙
best = np.argsort(-mA)[:10]
p("\n[2] 탐색 구간(A)에서 가장 잘 맞은 규칙 TOP10과, 안 본 구간에서의 성적 (회차당 맞은 개수)")
for b in best:
    p(f"   A {mA[b]:.3f} → B {mB[b]:.3f} → C {mC[b]:.3f} | {labels[b][:90]}")
p(f"   TOP10 평균: A {mA[best].mean():.3f} → B {mB[best].mean():.3f} → C {mC[best].mean():.3f} (무작위 0.800)")
top100 = np.argsort(-mA)[:100]
p(f"   TOP100 평균: A {mA[top100].mean():.3f} → B {mB[top100].mean():.3f} → C {mC[top100].mean():.3f}")
rAB = stats.spearmanr(mA, mB); rAC = stats.spearmanr(mA, mC)
p(f"   전체 규칙에서 A 성적과 B 성적의 상관 {rAB.correlation:+.3f}, A와 C의 상관 {rAC.correlation:+.3f} (규칙이 진짜면 뚜렷한 양수여야 함)")

# ---- 2-2 무작위 추첨이었어도 '최고 규칙'이 이 정도 나오는지 (순열 검정)
null_max = []
tA = np.arange(len(ia))
for _ in range(30):
    perm = rng.permutation(len(ia))
    Yp = Ye[ia][perm]
    mx = 0
    for s in range(0, K, 2000):
        h = np.take_along_axis(np.broadcast_to(Yp[:, :, None], (len(ia), 45, min(2000, K - s))),
                               picks[ia][:, :, s:s + 2000].astype(np.int64), axis=1).sum(1).mean(0)
        mx = max(mx, h.max())
    null_max.append(mx)
p(f"   A에서 최고 규칙 {mA.max():.3f}개. 당첨번호 순서를 섞어 규칙과 무관하게 만든 가짜 데이터 30개에서도 최고 규칙은 "
  f"{min(null_max):.3f}~{max(null_max):.3f}개 (평균 {np.mean(null_max):.3f}) → p={np.mean(np.array(null_max) >= mA.max()):.2f}")

# ---- 2-3 '유의미한 결과가 나올 때까지 반복'
p("\n[3] 유의미한 결과가 나올 때까지 반복: 규칙 1,000개씩 새로 뽑아 A에서 최고를 고르고 B에서 확인하는 것을 반복")
order = rng.permutation(K)
rounds = [order[i:i + 1000] for i in range(0, K - 999, 1000)]
found = []
for r_i, grp in enumerate(rounds, 1):
    b = grp[np.argmax(mA[grp])]
    pb = p_of(mB[b], len(ib))
    if pb < 0.05:
        found.append((r_i, b, pb))
p(f"   {len(rounds)}번 반복 중 B에서도 p<0.05로 '유의미해 보인' 경우 {len(found)}번 (우연 기대 {len(rounds)*0.05:.1f}번)")
for r_i, b, pb in found:
    p(f"   {r_i}번째 반복에서 발견: A {mA[b]:.3f} / B {mB[b]:.3f}(p={pb:.3f}) → 최종 C {mC[b]:.3f}(p={p_of(mC[b], len(ic)):.3f}) | {labels[b][:70]}")
dbl = np.where((mA > 0.8 + 2 * math.sqrt(VAR / len(ia))) & (mB > 0.8 + 2 * math.sqrt(VAR / len(ib))))[0]
p(f"   A와 B 양쪽에서 모두 강하게 통과(각각 z>2)한 규칙 {len(dbl)}개 (우연 기대 {K*stats.norm.sf(2)**2:.0f}개)")
if len(dbl):
    p(f"   → 이 규칙들의 최종 C 성적 평균 {mC[dbl].mean():.3f}개, C에서도 p<0.05인 것 {int((p_of(mC[dbl], len(ic)) < 0.05).sum())}개 "
      f"(우연 기대 {len(dbl)*0.05:.1f}개)")
ab = (hits[ia].sum(0) + hits[ib].sum(0)) / (len(ia) + len(ib))
bb = int(np.argmax(ab))
p(f"   A+B 전체에서 1위 규칙: A+B {ab[bb]:.3f}개 → 최종 C {mC[bb]:.3f}개 (p={p_of(mC[bb], len(ic)):.3f}) | {labels[bb][:70]}")
bc = int(np.argmax(mC))
p(f"   참고: C만 보고 고르면 최고 {mC[bc]:.3f}개짜리 규칙이 나오지만, 그 규칙의 A 성적은 {mA[bc]:.3f}, B는 {mB[bc]:.3f}")
h3 = (hits >= 3)
p(f"   3개 이상 맞춘(5등 이상) 회차 비율: A 1위 규칙 → C에서 {h3[ic][:, best[0]].mean()*100:.1f}% (무작위 2.4%), 전체 규칙 평균 {h3[ic].mean()*100:.2f}%")

# ---- 2-4 신호 전부를 한 번에 학습
Xtr = Phi[np.concatenate([A, B])].reshape(-1, Fn); ytr = appear[np.concatenate([A, B])].ravel()
lr = LogisticRegression(C=0.05, max_iter=2000).fit(Xtr, ytr)
pr = lr.predict_proba(Phi[C].reshape(-1, Fn))[:, 1].reshape(len(C), 45)
hl = np.take_along_axis(appear[C], np.argsort(-pr, axis=1)[:, :6], axis=1).sum(1)
p(f"\n[4] 신호 {Fn}종을 한꺼번에 학습한 모델(A+B 학습 → C 검증): AUC {roc_auc_score(appear[C].ravel(), pr.ravel()):.3f} (0.5=찍기), "
  f"고른 6개 평균 {hl.mean():.3f}개 맞음 (p={p_of(hl.mean(), len(C)):.3f})")

# ================================================================== 3. 공·추첨기 편향 지속성
p("\n[5] 특정 번호가 실제로 잘 나오는 편향이 있다면 계속 유지돼야 함")
h = D // 2
f1, f2 = appear[:h].sum(0), appear[h:].sum(0)
r = stats.spearmanr(f1, f2)
p(f"   전반부({epi[0]}~{epi[h-1]}회) 번호별 출현수와 후반부 출현수의 상관 {r.correlation:+.3f} (p={r.pvalue:.3f})")
blk = [appear[i:i + 250].sum(0) for i in range(0, 1250, 250)]
rr = [stats.spearmanr(blk[i], blk[i + 1]).correlation for i in range(4)]
p("   250회 단위로 끊어 앞 구간과 다음 구간의 상관: " + ", ".join(f"{x:+.2f}" for x in rr))
top6 = np.argsort(-appear[:1000].sum(0))[:6]
late = appear[1000:][:, top6].sum(1).mean()
p(f"   1~1000회 최다 출현 6개({', '.join(str(x+1) for x in sorted(top6))})를 1001회부터 계속 샀다면 회차당 {late:.3f}개 맞음 (무작위 0.800)")

# ================================================================== 4. 여러 장 살 때 당첨 확률
p("\n[6] 여러 게임을 살 때 '한 번이라도 당첨(5등 이상)'될 확률 — 번호가 겹치지 않게 구성하면 실제로 오름")
p1 = (math.comb(6, 3) * math.comb(39, 3) + math.comb(6, 4) * math.comb(39, 2) + 6 * 39 + 1) / COMB
NS = 400000
sim = np.argsort(rng.random((NS, 45)), axis=1)[:, :6]
drawhit = np.zeros((NS, 45), dtype=np.int8); np.put_along_axis(drawhit, sim, 1, axis=1)


def any_win(tickets):
    w = np.zeros(NS, dtype=bool); cnt = np.zeros(NS)
    for tk in tickets:
        m = drawhit[:, tk].sum(1) >= 3
        w |= m; cnt += m
    return w.mean(), cnt.mean()


for kq in (5, 7):
    rnd = []
    for _ in range(30):
        tks = [rng.choice(45, 6, replace=False) for _ in range(kq)]
        rnd.append(any_win(tks)[0])
    perm = rng.permutation(45)
    dis = [perm[i * 6:(i + 1) * 6] for i in range(kq)]
    pd_, cnt_ = any_win(dis)
    p(f"   {kq}게임: 자동(무작위) {np.mean(rnd)*100:.2f}% → 번호가 하나도 안 겹치게 {pd_*100:.2f}% "
      f"(상대적으로 +{(pd_/np.mean(rnd)-1)*100:.1f}%), 같은 번호만 {kq}게임 {p1*100:.2f}%")
p(f"   1게임 당첨 확률 {p1*100:.3f}%. 주의: 평균 당첨 횟수와 기대 금액은 그대로이고, '한 번도 안 맞는 주'가 줄어드는 효과")
p("   1등 확률은 서로 다른 조합 k게임이면 k/8,145,060로 구성과 무관 (같은 조합을 중복 구매하지만 않으면 됨)")

# ================================================================== 5. 비인기 조합의 기대 수령액
p("\n[7] 사람들이 덜 고르는 번호 조합의 기대 수령액 (탐색 구간으로 학습, 최종 구간으로 검증)")
ok = (df["회차"] >= 262) & pool2.notna() & (df["3등_당첨게임수"] > 0)
idx_all = np.where(ok)[0]
trn = idx_all[idx_all < C[0]]; tst = idx_all[idx_all >= C[0]]
y3 = np.log(df["3등_당첨게임수"].to_numpy(float).clip(1)) - np.log(pool2.to_numpy(float))
m = RidgeCV(alphas=np.logspace(-2, 3, 20)).fit(appear[trn], y3[trn])
score = appear @ m.coef_
pool1 = df["1등_총당첨금"].fillna(0).to_numpy(float)
pool1 = np.where(pool1 > 0, pool1, df["1등_1게임당_당첨금"].to_numpy(float) * df["1등_당첨게임수"].to_numpy(float))
w1, w2, w3 = (df[f"{r}등_당첨게임수"].to_numpy(float) for r in (1, 2, 3))
x1 = pool1 / (w1 + 1)                          # 내가 한 장 더 맞혔을 때 받는 금액
x2 = pool2.to_numpy(float) / (w2 + 1)
x3 = pool3.to_numpy(float) / (w3 + 1)
for nm, w_ in (("1등", w1), ("2등", w2), ("3등", w3)):
    rr_ = stats.spearmanr(score[tst], np.log1p(w_[tst]) - np.log(pool2.to_numpy(float)[tst]))
    p(f"   인기도 점수 ↔ {nm} 당첨자 수(판매량 보정), 최종 구간 {len(tst)}회: 상관 {rr_.correlation:+.3f} (p={rr_.pvalue:.2g})")
PR = {1: 1 / COMB, 2: 6 / COMB, 3: 228 / COMB, 4: 11115 / COMB, 5: 182780 / COMB}


def ev_of(ix):
    return PR[1] * x1[ix].mean() + PR[2] * x2[ix].mean() + PR[3] * x3[ix].mean() + PR[4] * 50000 + PR[5] * 5000


q = np.quantile(score[tst], [1 / 3, 2 / 3])
lo, mid, hi = tst[score[tst] <= q[0]], tst[(score[tst] > q[0]) & (score[tst] <= q[1])], tst[score[tst] > q[1]]
p(f"   최종 구간을 당첨번호 인기도로 3등분했을 때, 그 번호를 1게임 샀다면 받았을 금액(세전):")
for nm, ix in (("비인기 1/3", lo), ("중간 1/3", mid), ("인기 1/3", hi)):
    p(f"     {nm}: 1등 평균 {x1[ix].mean()/1e8:5.1f}억(중앙값 {np.median(x1[ix])/1e8:4.1f}억), 2등 {x2[ix].mean()/1e4:6.0f}만, "
      f"3등 {x3[ix].mean()/1e4:5.1f}만 → 1,000원당 기대 수령액 {ev_of(ix):.0f}원")
p(f"     전체 평균: 1,000원당 {ev_of(tst):.0f}원 → 비인기 조합은 {ev_of(lo)/ev_of(tst)*100-100:+.1f}%, 인기 조합은 {ev_of(hi)/ev_of(tst)*100-100:+.1f}%")
mw = stats.mannwhitneyu(x1[lo], x1[hi], alternative="greater")
mw3 = stats.mannwhitneyu(x3[lo], x3[hi], alternative="greater")
p(f"     비인기 vs 인기 차이 검정: 1등 금액 p={mw.pvalue:.3f}, 3등 금액 p={mw3.pvalue:.2g}")

# ---- 추천 조합
m_all = RidgeCV(alphas=np.logspace(-2, 3, 20)).fit(appear[idx_all], y3[idx_all])
coef = m_all.coef_
NCAND = 1500000
cand = np.sort(np.argsort(rng.random((NCAND, 45)), axis=1)[:, :6], axis=1)
sc_c = coef[cand].sum(1)
consec = (np.diff(cand, axis=1) == 1).sum(1)
rowmax = np.array([np.bincount(r_, minlength=7).max() for r_ in (cand // 7)])
colmax = np.array([np.bincount(r_, minlength=7).max() for r_ in (cand % 7)])
low31 = (cand <= 30).sum(1)                  # 0부터 세므로 30 = 31번
okc = (consec <= 1) & (rowmax <= 2) & (colmax <= 2) & (low31 >= 2)
order_c = np.argsort(sc_c)
base = sc_c.mean()
p("\n[8] 위 결과를 반영한 구성 예시: 서로 겹치지 않는 5게임, 사람들이 덜 고르는 번호 위주")
p("    (조건: 연속번호 1쌍 이하, 용지 같은 줄·같은 칸 2개 이하, 31 이하 2개 이상 — 눈에 띄는 무늬는 다른 사람도 고르기 때문)")
used = np.zeros(45, bool); chosen = []
for i in order_c:
    if not okc[i] or used[cand[i]].any():
        continue
    chosen.append(i); used[cand[i]] = True
    if len(chosen) == 5:
        break
for i in chosen:
    p(f"     {', '.join(f'{x+1:2d}' for x in cand[i])}   예상 공동 당첨자 수: 평균 조합의 {math.exp(sc_c[i]-base)*100:.0f}%")
pop_order = np.argsort(-coef)
p("    번호별 인기(많이 고름 → 적게 고름): " + " ".join(str(x + 1) for x in pop_order))
p("    이 조합이 당첨될 확률은 다른 어떤 조합과도 같다(1등 1/8,145,060). 달라지는 것은 당첨됐을 때 나누는 사람 수와 '한 번이라도 당첨될 확률'뿐이다.")

# ================================================================== 요약
p("\n[요약]")
p(f"  번호를 맞히는 규칙: {K:,}개를 탐색했고 탐색 구간에서는 회차당 {mA.max():.2f}개까지 맞는 규칙이 나오지만, "
  f"안 본 구간에서는 0.8개(무작위)로 돌아간다. 당첨번호를 섞은 가짜 데이터에서도 같은 수준의 '최고 규칙'이 나온다.")
p("  실제로 확인된 것: ① 번호가 겹치지 않게 여러 게임을 사면 한 번이라도 당첨될 확률이 오른다. "
  "② 사람들이 덜 고르는 번호는 당첨 확률은 같지만 당첨 시 수령액이 크다.")

if OUT:
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
