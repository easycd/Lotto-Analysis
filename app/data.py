"""당첨 기록 로드와 추천·분석 계산.

인기도 모델은 analysis/lotto_analysis3.py 7~8번 구간과 같은 방식이다.
3등 당첨자 수(2등 총당첨금으로 판매량 보정)를 그 회차 당첨번호로 회귀해
번호별 계수를 얻고, 조합의 계수 합을 '사람들이 많이 고르는 정도'로 쓴다.
"""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "lotto.csv"
NUM_COLS = ["번호1", "번호2", "번호3", "번호4", "번호5", "번호6"]
COMB = math.comb(45, 6)
PROB = {1: 1 / COMB, 2: 6 / COMB, 3: 228 / COMB, 4: 11115 / COMB, 5: 182780 / COMB}
FIXED_PRIZE = {4: 50_000, 5: 5_000}
ONLINE = "dhlottery"
# 최근 기록은 광주와 전남을 '전남광주'로 적는다. 예전 기록도 같은 지역으로 묶는다.
REGION_ALIAS = {"전남": "전남광주", "광주": "전남광주"}


def _draw_many(rng, n: int, size: int, k: int, chunk: int = 40_000) -> np.ndarray:
    """0..size-1 에서 겹치지 않게 k개씩, n번 뽑는다. (n, k)
    한꺼번에 만들면 수백 MB를 쓰므로 나눠서 만든다 (서비스 메모리 한도 512MB)."""
    out = np.empty((n, k), np.int16)
    for a in range(0, n, chunk):
        m = min(chunk, n - a)
        out[a:a + m] = np.argsort(rng.random((m, size), dtype=np.float32), axis=1)[:, :k]
    return out


def latest_round(path: Path) -> int:
    """CSV 마지막 줄의 회차. 파일 전체를 계산하지 않고 빨리 본다. 못 읽으면 0."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(f.tell() - 200_000, 0))
            lines = [ln for ln in f.read().decode("utf-8", "ignore").splitlines() if ln.strip()]
        return int(lines[-1].split(",", 1)[0])
    except (OSError, ValueError, IndexError):
        return 0


def _int(v) -> int:
    return 0 if pd.isna(v) else int(v)


def _split(v) -> list[str]:
    return [s.strip() for s in v.split(" | ")] if isinstance(v, str) and v else []


class LottoData:
    def __init__(self, path: Path = CSV_PATH):
        df = pd.read_csv(path, encoding="utf-8-sig").sort_values("회차").reset_index(drop=True)
        self.df = df
        self.draws = np.sort(df[NUM_COLS].to_numpy(int), axis=1)
        self.bonus = df["보너스번호"].to_numpy(int)
        self.rounds = df["회차"].to_numpy(int)
        self.latest = int(self.rounds[-1])
        n = len(df)
        self.appear = np.zeros((n, 45))
        for i, r in enumerate(self.draws):
            self.appear[i, r - 1] = 1
        self._fit_popularity()
        self._build_prizes()
        # '한 번이라도 당첨될 확률' 계산용 가상 추첨 40만 회 (고정 표본이라 조합끼리 비교가 일정하다)
        rng = np.random.default_rng(45)
        sample = _draw_many(rng, 400_000, 45, 6)
        self._mc = np.zeros((400_000, 45), np.uint8)
        np.put_along_axis(self._mc, sample.astype(np.intp), 1, axis=1)
        self._build_number_stats()
        self._build_stores()

    # ------------------------------------------------------------ 인기도
    def _fit_popularity(self):
        df = self.df
        pool2 = (df["2등_1게임당_당첨금"] * df["2등_당첨게임수"]).replace(0, np.nan)
        ok = (df["회차"] >= 262) & pool2.notna() & (df["3등_당첨게임수"] > 0)
        idx = np.where(ok)[0]
        y = np.log(df["3등_당첨게임수"].to_numpy(float).clip(1)) - np.log(pool2.to_numpy(float))
        model = RidgeCV(alphas=np.logspace(-2, 3, 20)).fit(self.appear[idx], y[idx])
        self.coef = model.coef_
        self.base = 6 * self.coef.mean()  # 무작위 조합의 평균 점수
        # 무작위 조합 점수 분포 (백분위 계산용)
        rng = np.random.default_rng(0)
        sample = _draw_many(rng, 200_000, 45, 6)
        self.ref_scores = np.sort(self.coef[sample].sum(1))
        self.pop_rank = np.empty(45, int)  # 1 = 가장 많이 고르는 번호
        self.pop_rank[np.argsort(-self.coef)] = np.arange(1, 46)
        self.popular_order = [int(k + 1) for k in np.argsort(-self.coef)]

    def share_pct(self, nums) -> int:
        """예상 공동 당첨자 수, 평균 조합 대비 %"""
        s = self.coef[np.asarray(nums) - 1].sum()
        return round(math.exp(s - self.base) * 100)

    def less_popular_than(self, nums) -> float:
        """무작위 조합 중 이 조합보다 많이 고르는 조합의 비율(%)"""
        s = self.coef[np.asarray(nums) - 1].sum()
        return round(100 * (1 - np.searchsorted(self.ref_scores, s) / len(self.ref_scores)), 1)

    # ------------------------------------------------------------ 시뮬레이션용 당첨금
    def _build_prizes(self):
        """그 회차에 내가 한 게임 더 맞혔다면 받았을 1인당 금액(세전)"""
        df = self.df
        w = {r: df[f"{r}등_당첨게임수"].fillna(0).to_numpy(float) for r in (1, 2, 3)}
        per = {r: df[f"{r}등_1게임당_당첨금"].fillna(0).to_numpy(float) for r in (1, 2, 3)}
        self.prize = {}
        for r in (1, 2, 3):
            pool = df[f"{r}등_총당첨금"].fillna(0).to_numpy(float)
            pool = np.where(pool > 0, pool, per[r] * w[r])
            # 당첨자가 없던 회차는 총액 기록이 없어 직전 회차 1인당 금액으로 대신한다
            fallback = pd.Series(np.where(per[r] > 0, per[r], np.nan)).ffill().bfill().to_numpy()
            self.prize[r] = np.where(pool > 0, pool / (w[r] + 1), fallback)
        self.prize[4] = np.full(len(df), 50_000.0)
        self.prize[5] = np.full(len(df), 5_000.0)
        # '덜 고르는 번호 위주' 후보: 무늬 조건을 통과한 조합 중 인기도 하위
        rng = np.random.default_rng(1)
        cand = np.sort(_draw_many(rng, 300_000, 45, 6).astype(int), axis=1) + 1
        z = cand - 1
        ok = ((np.diff(cand, axis=1) == 1).sum(1) <= 1) \
            & (((z // 7)[:, :, None] == np.arange(7)).sum(1).max(1) <= 2) \
            & (((z % 7)[:, :, None] == np.arange(7)).sum(1).max(1) <= 2) \
            & ((cand <= 31).sum(1) >= 2)
        cand = cand[ok]
        self.low_pool = cand[np.argsort(self.coef[cand - 1].sum(1))[:5000]]

    @staticmethod
    def net_amount(gross: np.ndarray) -> np.ndarray:
        """세후 금액. 200만원 이하 비과세, 3억원까지 22%, 초과분 33% (구매액 1,000원 공제)"""
        taxable = np.maximum(gross - 1000, 0)
        tax = np.where(gross <= 2_000_000, 0,
                       np.minimum(taxable, 3e8) * 0.22 + np.maximum(taxable - 3e8, 0) * 0.33)
        return gross - tax

    def _sim_tickets(self, rng, method: str, W: int, games: int) -> np.ndarray:
        """한 번 돌릴 때 살 번호. (주, 게임, 6)"""
        if method == "random":
            return np.sort(np.argsort(rng.random((W, games, 45), dtype=np.float32), axis=2)[..., :6], axis=2) + 1
        if method == "spread":
            perm = np.argsort(rng.random((W, 45), dtype=np.float32), axis=1)[:, : games * 6] + 1
            return np.sort(perm.reshape(W, games, 6), axis=2)
        t = np.empty((W, games, 6), int)
        pool = self.low_pool
        picks = rng.integers(0, len(pool), (W, 60))
        for w_ in range(W):
            used = np.zeros(46, bool)
            k = 0
            for i in picks[w_]:
                c = pool[i]
                if used[c].any():
                    continue
                t[w_, k] = c
                used[c] = True
                k += 1
                if k == games:
                    break
            while k < games:  # 겹치지 않는 조합이 모자라면 겹침 허용
                t[w_, k] = pool[rng.integers(len(pool))]
                k += 1
        return t

    def simulate(self, games: int, period: int, runs: int = 20) -> dict:
        period = min(period, len(self.rounds))
        di = np.arange(len(self.rounds) - period, len(self.rounds))
        rng = np.random.default_rng()
        W = len(di)
        app = self.appear[di]                       # (W, 45)
        bonus = self.bonus[di][:, None, None]
        week = np.arange(W)[:, None, None]
        spent = W * games * 1000
        out = {}
        for method in ("unpopular", "spread", "random"):
            # 한 번에 다 만들면 메모리를 수백 MB 쓰므로 한 번 돌릴 때마다 계산해서 더한다
            gross_sum = net_sum = any_weeks = share_sum = 0.0
            counts = {r: 0 for r in (1, 2, 3, 4, 5)}
            for _ in range(runs):
                t = self._sim_tickets(rng, method, W, games)
                match = app[week, t - 1].sum(2).astype(int)   # (W, games)
                hasb = (t == bonus).any(2)
                rank = np.zeros_like(match)
                rank[match == 6] = 1
                rank[(match == 5) & hasb] = 2
                rank[(match == 5) & ~hasb] = 3
                rank[match == 4] = 4
                rank[match == 3] = 5
                gross = np.zeros(rank.shape)
                for r in (1, 2, 3, 4, 5):
                    gross = np.where(rank == r, self.prize[r][di][:, None], gross)
                    counts[r] += int((rank == r).sum())
                gross_sum += float(gross.sum())
                net_sum += float(self.net_amount(gross).sum())
                any_weeks += float((rank > 0).any(1).mean())
                share_sum += float(np.exp(self.coef[t - 1].sum(2) - self.base).mean())
            out[method] = {
                "spent": spent,
                "gross": round(gross_sum / runs),
                "net": round(net_sum / runs),
                "counts": {str(r): round(counts[r] / runs, 2) for r in (1, 2, 3, 4, 5)},
                "any_win_weeks": round(any_weeks / runs * 100, 1),
                "share_pct": round(share_sum / runs * 100),
            }
        return {
            "games": games,
            "weeks": W,
            "from": int(self.rounds[di[0]]),
            "to": int(self.rounds[di[-1]]),
            "runs": runs,
            "first_prob": f"{W * games:,} / {COMB:,}",
            "methods": out,
        }

    # ------------------------------------------------------------ 번호별 통계
    def _build_number_stats(self):
        counts = self.appear.sum(0).astype(int)
        bonus_counts = np.bincount(self.bonus, minlength=46)[1:]
        last = np.zeros(45, int)
        for k in range(45):
            hit = np.where(self.appear[:, k] == 1)[0]
            last[k] = self.rounds[hit[-1]] if len(hit) else 0
        recent = self.appear[-52:].sum(0).astype(int)
        self.number_stats = [
            {
                "n": k + 1,
                "count": int(counts[k]),
                "bonus": int(bonus_counts[k]),
                "recent52": int(recent[k]),
                "last": int(last[k]),
                "gap": int(self.latest - last[k]),
                "pop_rank": int(self.pop_rank[k]),
                "pop": round(math.exp(self.coef[k] - self.coef.mean()) * 100, 1),
            }
            for k in range(45)
        ]

    # ------------------------------------------------------------ 판매점
    def _build_stores(self):
        stores: dict[tuple[str, str], dict] = {}
        for _, row in self.df.iterrows():
            rnd = int(row["회차"])
            for rank in (1, 2):
                names = _split(row[f"{rank}등_판매점_상호"])
                addrs = _split(row[f"{rank}등_판매점_주소"])
                coords = _split(row[f"{rank}등_판매점_좌표"])
                for i, (nm, ad) in enumerate(zip(names, addrs)):
                    key = (nm, ad)
                    st = stores.get(key)
                    if st is None:
                        first = (ad.split() or [""])[0]
                        st = {"name": nm, "addr": ad, "region": "인터넷" if ONLINE in ad else REGION_ALIAS.get(first, first),
                              "w1": 0, "w2": 0, "lat": None, "lng": None,
                              "online": ONLINE in ad, "last": 0}
                        stores[key] = st
                    st[f"w{rank}"] += 1
                    st["last"] = max(st["last"], rnd)
                    c = coords[i] if i < len(coords) else ""
                    if c and st["lat"] is None:
                        try:
                            la, lo = map(float, c.split(","))
                            st["lat"], st["lng"] = round(la, 6), round(lo, 6)
                        except ValueError:
                            pass
        self.stores = sorted(stores.values(), key=lambda s: (-s["w1"], -s["w2"], -s["last"]))
        self.first_stores = [s for s in self.stores if s["w1"] > 0]
        first_with_store = self.df.loc[self.df["1등_판매점_상호"].notna(), "회차"]
        self.store_since = int(first_with_store.min()) if len(first_with_store) else None

    def any_win_pct(self, sets: list[list[int]]) -> float:
        """이 게임들 중 하나라도 5등 이상 당첨될 확률(%)"""
        hit = np.zeros(len(self._mc), bool)
        for t in sets:
            hit |= self._mc[:, np.asarray(t) - 1].sum(1) >= 3
        return round(float(hit.mean() * 100), 1)

    def recent_draws(self, limit: int, before: int | None = None) -> list[dict]:
        end = len(self.rounds) if before is None else int(np.searchsorted(self.rounds, before))
        out = []
        for i in range(end - 1, max(end - 1 - limit, -1), -1):
            row = self.df.iloc[i]
            out.append({
                "round": int(self.rounds[i]),
                "date": str(row["추첨일"]),
                "numbers": self.draws[i].tolist(),
                "bonus": int(self.bonus[i]),
                "winners": _int(row["1등_당첨게임수"]),
                "prize": _int(row["1등_1게임당_당첨금"]),
            })
        return out

    # ------------------------------------------------------------ 회차 조회
    def draw(self, rnd: int) -> dict | None:
        hit = np.where(self.rounds == rnd)[0]
        if not len(hit):
            return None
        i = int(hit[0])
        row = self.df.iloc[i]
        ranks = []
        for r in (1, 2, 3):
            ranks.append({
                "rank": r,
                "prize": _int(row[f"{r}등_1게임당_당첨금"]),
                "winners": _int(row[f"{r}등_당첨게임수"]),
            })
        # 한 곳에서 여러 게임이 나오면 같은 가게가 여러 번 적혀 있다. 한 줄로 묶고 몇 게임인지 센다.
        grouped: dict[tuple[str, str], dict] = {}
        for nm, ad in zip(_split(row["1등_판매점_상호"]), _split(row["1등_판매점_주소"])):
            g = grouped.setdefault((nm, ad), {"name": nm, "addr": ad, "count": 0})
            g["count"] += 1
        stores = list(grouped.values())
        auto = {k: (None if pd.isna(row[f"1등_{k}"]) else int(row[f"1등_{k}"])) for k in ("자동", "수동", "반자동")}
        nums = self.draws[i].tolist()
        return {
            "round": rnd,
            "date": str(row["추첨일"]),
            "numbers": nums,
            "bonus": int(self.bonus[i]),
            "ranks": ranks,
            "auto": auto,
            "stores": stores,
            "share_pct": self.share_pct(nums),
        }

    # ------------------------------------------------------------ 내 번호 분석
    def analyze(self, nums: list[int]) -> dict:
        s = set(nums)
        match = self.appear[:, np.array(nums) - 1].sum(1).astype(int)
        has_bonus = np.isin(self.bonus, nums)
        rank = np.zeros(len(match), int)
        rank[match == 6] = 1
        rank[(match == 5) & has_bonus] = 2
        rank[(match == 5) & ~has_bonus] = 3
        rank[match == 4] = 4
        rank[match == 3] = 5
        summary = []
        total = 0
        wins = []
        for r in (1, 2, 3, 4, 5):
            ix = np.where(rank == r)[0]
            if r <= 3:
                amount = int(sum(_int(self.df.iloc[i][f"{r}등_1게임당_당첨금"]) for i in ix))
            else:
                amount = FIXED_PRIZE[r] * len(ix)
            total += amount
            summary.append({"rank": r, "count": int(len(ix)), "amount": amount})
            if r <= 4:
                for i in ix:
                    wins.append({
                        "round": int(self.rounds[i]),
                        "rank": r,
                        "numbers": self.draws[i].tolist(),
                        "bonus": int(self.bonus[i]),
                        "matched": sorted(s & set(self.draws[i].tolist())),
                    })
        wins.sort(key=lambda w: (w["rank"], -w["round"]))
        return {
            "numbers": sorted(nums),
            "share_pct": self.share_pct(nums),
            "less_popular_than": self.less_popular_than(nums),
            "pop_ranks": [int(self.pop_rank[n - 1]) for n in sorted(nums)],
            "rounds": len(self.rounds),
            "spent": len(self.rounds) * 1000,
            "total": total,
            "summary": summary,
            "wins": wins[:30],
            "best_match": int(match.max()),
        }

    # ------------------------------------------------------------ 추천
    def recommend(self, games: int, method: str, fixed: list[int], exclude: list[int],
                  seed: int | None = None) -> dict:
        rng = np.random.default_rng(seed)
        fixed = sorted(set(fixed))
        pool = np.array([n for n in range(1, 46) if n not in set(fixed) | set(exclude)])
        need = 6 - len(fixed)
        if need < 0 or len(pool) < need:
            raise ValueError("제외수가 너무 많아요. 몇 개만 풀어 주세요.")

        if method == "random":
            sets = [sorted(fixed + rng.choice(pool, need, replace=False).tolist()) for _ in range(games)]
        elif method == "spread":
            sets = self._spread(rng, pool, fixed, need, games)
        elif method == "popular":
            sets = self._by_popularity(rng, pool, fixed, need, games, popular=True)
        else:
            sets = self._by_popularity(rng, pool, fixed, need, games)
        sets = [[int(x) for x in s] for s in sets]
        return {
            "games": [{"numbers": s, "share_pct": self.share_pct(s)} for s in sets],
            "any_win_pct": self.any_win_pct(sets),
            "distinct": len({tuple(s) for s in sets}),
        }

    @staticmethod
    def _spread(rng, pool, fixed, need, games):
        """고정수 외에는 게임끼리 번호가 겹치지 않게"""
        sets, avail = [], list(pool)
        for _ in range(games):
            if len(avail) < need:
                avail = list(pool)
            pick = rng.choice(avail, need, replace=False).tolist()
            avail = [n for n in avail if n not in pick]
            sets.append(sorted(fixed + pick))
        return sets

    def _by_popularity(self, rng, pool, fixed, need, games, popular=False):
        """덜 고르는 번호 위주. 눈에 띄는 무늬(연속번호, 용지 같은 줄·칸)는 피하고 게임끼리 겹치지 않게.
        popular 이면 반대로 많이 고르는 번호 위주. 사람들이 실제로 그렇게 고르므로 무늬는 가리지 않는다."""
        n_cand = 120_000
        if need:
            part = pool[_draw_many(rng, n_cand, len(pool), need)]
            cand = np.sort(np.hstack([np.tile(fixed, (n_cand, 1)), part]).astype(int), axis=1) if fixed else np.sort(part, axis=1)
        else:
            cand = np.array([fixed])
        z = cand - 1
        score = self.coef[z].sum(1)
        consec = (np.diff(cand, axis=1) == 1).sum(1)
        rows = ((z // 7)[:, :, None] == np.arange(7)).sum(1).max(1)
        cols = ((z % 7)[:, :, None] == np.arange(7)).sum(1).max(1)
        low = (cand <= 31).sum(1)
        ok = (consec <= 1) & (rows <= 2) & (cols <= 2) & (low >= 2)
        if popular or not ok.any():
            ok = np.ones(len(cand), bool)
        # 매번 같은 조합만 나오지 않도록 점수에 작은 흔들림을 준다
        jitter = rng.normal(0, 0.04, len(score))
        order = np.argsort(np.where(ok, (-score if popular else score) + jitter, np.inf))
        fixed_set = set(fixed)
        used: set[int] = set()
        taken: list[set[int]] = []
        sets = []
        for i in order:
            if not ok[i]:
                break
            free = set(cand[i].tolist()) - fixed_set
            if popular:
                # 인기 번호는 몇 개 안 돼서 하나도 안 겹치게 하면 뒤쪽 게임이 평범해진다. 두 개까지는 겹쳐도 둔다.
                if any(len(free & t) > min(2, len(free) - 1) for t in taken):
                    continue
            elif free & used:
                continue
            sets.append(cand[i].tolist())
            used |= free
            taken.append(free)
            if len(sets) == games:
                break
        # 번호가 모자라 겹치지 않는 세트를 다 못 만들면 겹침을 허용해 채운다
        for i in order:
            if len(sets) == games or not ok[i]:
                break
            c = cand[i].tolist()
            if c not in sets:
                sets.append(c)
        return sets
