"""당첨 기록(data/lotto.csv)에 새 회차를 붙인다.

동행복권 사이트(https://www.dhlottery.co.kr/lt645/result)가 화면을 그릴 때 부르는 주소에서 받아 온다.
파이썬 기본 모듈만 쓴다.

    python tools/update_data.py                # data/lotto.csv 를 고침
    python tools/update_data.py --check        # 받아만 보고 파일은 안 고침
    python tools/update_data.py --csv 다른.csv

끝날 때 값: 0 = 새 회차를 붙였거나 이미 최신, 2 = 새 회차가 있지만 아직 다 안 올라와서 다음에 다시,
1 = 사이트 형식이 바뀌었거나 받은 값이 이상해서 아무것도 안 고침.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

SITE = "https://www.dhlottery.co.kr"
DRAW_URL = SITE + "/lt645/selectPstLt645InfoNew.do"
STORE_URL = SITE + "/wnprchsplcsrch/selectLtWnShp.do"
CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "lotto.csv"
SEP = " | "
KST = dt.timezone(dt.timedelta(hours=9))


class Bad(Exception):
    """받은 값을 믿을 수 없음"""


class NotYet(Exception):
    """새 회차가 아직 다 안 올라옴"""


def get(url: str, params: dict, referer: str) -> dict:
    req = urllib.request.Request(
        url + "?" + urllib.parse.urlencode(params),
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) lotto-data-updater",
            "Accept": "application/json",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": SITE + referer,
        },
    )
    last = None
    for wait in (0, 3, 10):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(req, timeout=20) as res:
                body = json.loads(res.read().decode("utf-8"))
            data = body.get("data")
            if not isinstance(data, dict) or not isinstance(data.get("list"), list):
                raise Bad(f"응답 모양이 달라졌어요: {url}")
            return data
        except Bad:
            raise
        except Exception as e:  # 네트워크, JSON
            last = e
    raise Bad(f"사이트에서 못 받았어요: {url} ({last})")


def newer_draws(after: int) -> list[dict]:
    """after 회보다 뒤 회차들, 오래된 것부터"""
    out, cursor = {}, after
    for _ in range(60):  # 한 번에 몇 회차씩만 준다
        got = [d for d in get(DRAW_URL, {"srchDir": "latest", "srchCursorLtEpsd": cursor}, "/lt645/result")["list"]
               if int(d["ltEpsd"]) > after]
        fresh = [d for d in got if int(d["ltEpsd"]) not in out]
        if not fresh:
            break
        for d in fresh:
            out[int(d["ltEpsd"])] = d
        nxt = max(out)
        if nxt == cursor:
            break
        cursor = nxt
        time.sleep(1)
    return [out[k] for k in sorted(out)]


def one_draw(rnd: int) -> dict:
    for d in get(DRAW_URL, {"srchDir": "center", "srchLtEpsd": rnd}, "/lt645/result")["list"]:
        if int(d["ltEpsd"]) == rnd:
            return d
    raise Bad(f"{rnd}회를 사이트에서 못 찾았어요.")


def stores(rnd: int, rank: int) -> list[dict]:
    lst = get(STORE_URL, {"srchWnShpRnk": rank, "srchLtEpsd": rnd, "srchShpLctn": ""}, "/wnprchsplcsrch/home")["list"]
    for s in lst:
        if int(s.get("draw", rnd)) != rnd or int(s.get("wnShpRnk", rank)) != rank:
            raise Bad(f"{rnd}회 {rank}등 판매점 목록에 다른 회차가 섞여 있어요.")
    return lst


def _clean(v) -> str:
    return " ".join(str(v or "").replace("|", " ").split())


def to_row(d: dict, s1: list[dict], s2: list[dict], fields: list[str]) -> dict:
    """사이트 값을 CSV 한 줄로. 열 이름은 기존 파일 그대로."""
    try:
        nums = [int(d[f"tm{i}WnNo"]) for i in range(1, 7)]
        bonus = int(d["bnsWnNo"])
        ymd = str(d["ltRflYmd"])
        date = dt.date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))
        row = {
            "회차": int(d["ltEpsd"]),
            "추첨일": date.isoformat(),
            **{f"번호{i + 1}": n for i, n in enumerate(nums)},
            "보너스번호": bonus,
        }
        for r in (1, 2, 3):
            row[f"{r}등_1게임당_당첨금"] = int(d[f"rnk{r}WnAmt"])
            row[f"{r}등_총당첨금"] = int(d[f"rnk{r}SumWnAmt"])
            row[f"{r}등_당첨게임수"] = int(d[f"rnk{r}WnNope"])
        row["1등_자동"], row["1등_수동"], row["1등_반자동"] = int(d["winType1"]), int(d["winType2"]), int(d["winType3"])
    except (KeyError, TypeError, ValueError) as e:
        raise Bad(f"회차 정보 형식이 달라졌어요: {e!r}")

    if nums != sorted(nums) or len(set(nums)) != 6 or not all(1 <= n <= 45 for n in nums + [bonus]) or bonus in nums:
        raise Bad(f"{row['회차']}회 번호가 이상해요: {nums} + {bonus}")
    for r in (1, 2, 3):
        if min(row[f"{r}등_1게임당_당첨금"], row[f"{r}등_총당첨금"], row[f"{r}등_당첨게임수"]) < 0:
            raise Bad(f"{row['회차']}회 {r}등 값이 음수예요.")
    w1 = row["1등_당첨게임수"]
    if w1 and row["1등_자동"] + row["1등_수동"] + row["1등_반자동"] not in (0, w1):
        raise Bad(f"{row['회차']}회 1등 자동, 수동, 반자동 합이 당첨 게임 수와 달라요.")

    for rank, lst in ((1, s1), (2, s2)):
        try:
            row[f"{rank}등_판매점_상호"] = SEP.join(_clean(s["shpNm"]) for s in lst)
            # 문 닫은 곳은 주소가 비어 올 때가 있어서 예전 주소로 채운다
            row[f"{rank}등_판매점_주소"] = SEP.join(
                _clean(s["shpAddr"]) or _clean(s.get("befAddr")) or _clean(s.get("rdnm")) for s in lst)
            row[f"{rank}등_판매점_좌표"] = SEP.join(
                f"{float(s['shpLat'])},{float(s['shpLot'])}" if s.get("shpLat") and s.get("shpLot") else "" for s in lst)
        except (KeyError, TypeError, ValueError) as e:
            raise Bad(f"판매점 목록 형식이 달라졌어요: {e!r}")
        for s in lst:
            if s.get("shpLat") and not (32 < float(s["shpLat"]) < 40 and 123 < float(s["shpLot"]) < 133):
                raise Bad(f"{row['회차']}회 판매점 좌표가 우리나라 밖이에요: {s.get('shpNm')}")
    missing = [f for f in fields if f not in row]
    if missing or len(row) != len(fields):
        raise Bad(f"CSV 열이 맞지 않아요: {missing or sorted(set(row) - set(fields))}")
    return {f: row[f] for f in fields}


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        return list(reader.fieldnames or []), rows


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\r\n")  # 기존 파일과 같은 줄바꿈
    w.writeheader()
    w.writerows(rows)
    tmp = path.with_suffix(".csv.tmp")
    tmp.write_bytes(b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8"))
    os.replace(tmp, path)  # 읽는 쪽이 반쯤 쓰인 파일을 보지 않게


CHECK_FIELDS = ["추첨일", "번호1", "번호2", "번호3", "번호4", "번호5", "번호6", "보너스번호",
                "1등_1게임당_당첨금", "2등_1게임당_당첨금", "3등_1게임당_당첨금", "1등_당첨게임수", "2등_당첨게임수", "3등_당첨게임수"]


def update(path: Path, check_only: bool = False, today: dt.date | None = None) -> tuple[int, str]:
    today = today or dt.datetime.now(KST).date()
    fields, rows = read_csv(path)
    if not rows:
        raise Bad("CSV가 비어 있어요.")
    last = rows[-1]
    latest = int(last["회차"])

    # 사이트 형식이 그대로인지: 이미 가진 마지막 회차를 다시 받아 파일과 같은지 본다
    again = to_row(one_draw(latest), [], [], fields)
    diff = [f for f in CHECK_FIELDS if str(again[f]) != str(last[f])]
    if diff:
        raise Bad(f"{latest}회를 다시 받아 보니 파일과 달라요({', '.join(diff)}). 사이트 형식이 바뀐 것 같아요.")

    added, waiting = [], ""
    prev_date = dt.date.fromisoformat(last["추첨일"])
    for d in newer_draws(latest):
        rnd = int(d["ltEpsd"])
        if rnd != latest + len(added) + 1:
            raise Bad(f"{latest + len(added) + 1}회가 빠지고 {rnd}회가 왔어요.")
        time.sleep(1)
        s1 = stores(rnd, 1)
        time.sleep(1)
        s2 = stores(rnd, 2)
        row = to_row(d, s1, s2, fields)
        date = dt.date.fromisoformat(row["추첨일"])
        if date != prev_date + dt.timedelta(days=7) or date > today:
            raise Bad(f"{rnd}회 추첨일이 이상해요: {date} (앞 회차 {prev_date})")
        # 추첨 직후에는 당첨금이나 판매점이 덜 올라와 있을 수 있다. 사흘이 지나도 그대로면 그 값으로 받는다.
        incomplete = (
            row["3등_당첨게임수"] == 0 or row["2등_총당첨금"] == 0
            or len(s1) != row["1등_당첨게임수"] or len(s2) != row["2등_당첨게임수"]
        )
        if incomplete and (today - date).days < 3:
            waiting = f"{rnd}회는 아직 다 안 올라왔어요(1등 판매점 {len(s1)}/{row['1등_당첨게임수']}, 2등 {len(s2)}/{row['2등_당첨게임수']})."
            break
        added.append(row)
        prev_date = date

    if added and not check_only:
        write_csv(path, fields, rows + added)
    if added:
        msg = f"{added[0]['회차']}회" + (f"부터 {added[-1]['회차']}회까지" if len(added) > 1 else "") + (" 받을 수 있어요." if check_only else " 붙였어요.")
        return (2 if waiting else 0), msg + (" " + waiting if waiting else "")
    if waiting:
        return 2, waiting
    return 0, f"이미 최신이에요({latest}회)."


def main() -> int:
    ap = argparse.ArgumentParser(description="당첨 기록 CSV에 새 회차 붙이기")
    ap.add_argument("--csv", type=Path, default=CSV_PATH)
    ap.add_argument("--check", action="store_true", help="파일은 안 고침")
    a = ap.parse_args()
    try:
        code, msg = update(a.csv, a.check)
    except Bad as e:
        print(f"안 고쳤어요: {e}", file=sys.stderr)
        return 1
    print(msg)
    return code


if __name__ == "__main__":
    sys.exit(main())
