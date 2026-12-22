import json
import os
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .data import CSV_PATH, LottoData, latest_round

BASE = Path(__file__).resolve().parent

# wodnjs.com/lotto 아래에서 돌 때는 BASE_PATH=/lotto. 비워 두면 / 기준.
BASE_PATH = "/" + os.environ.get("BASE_PATH", "").strip("/")
BASE_PATH = "" if BASE_PATH == "/" else BASE_PATH

app = FastAPI(title="Lotto Analysis", docs_url=None, redoc_url=None, openapi_url=None)
app.mount(f"{BASE_PATH}/static", StaticFiles(directory=BASE / "static"), name="static")
router = APIRouter(prefix=BASE_PATH)
templates = Jinja2Templates(directory=BASE / "templates")



def _load() -> LottoData:
    """저장소에 든 기록과 LOTTO_DATA(매주 갱신되는 파일) 중 회차가 더 뒤인 쪽을 쓴다."""
    ext = os.environ.get("LOTTO_DATA")
    if ext and latest_round(Path(ext)) > latest_round(CSV_PATH):
        try:
            return LottoData(Path(ext))
        except Exception as e:  # 파일이 깨졌으면 저장소 기록으로
            print(f"LOTTO_DATA를 못 읽어서 저장소 기록을 써요: {e!r}", flush=True)
    return LottoData()


def _stat(path: str):
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def _watch(path: str, seen):
    """새 회차가 들어오면 프로세스를 끝낸다. systemd가 다시 띄우면서 새 기록을 읽는다.
    돌던 채로 다시 계산하면 메모리가 두 배로 필요해서 이렇게 한다."""
    while True:
        time.sleep(float(os.environ.get("LOTTO_WATCH_SECONDS", "60")))
        now = _stat(path)
        if now is None or now == seen:
            continue
        seen = now
        if latest_round(Path(path)) > lotto.latest:
            print("새 회차가 들어와서 다시 시작해요.", flush=True)
            os._exit(75)


lotto = _load()
if os.environ.get("LOTTO_DATA"):
    threading.Thread(target=_watch, args=(os.environ["LOTTO_DATA"], _stat(os.environ["LOTTO_DATA"])), daemon=True).start()
ASSET_VERSION = int(max(f.stat().st_mtime for f in (BASE / "static").iterdir()))


def _check_numbers(nums: list[int], label: str):
    if any(n < 1 or n > 45 for n in nums):
        raise HTTPException(400, f"{label}는 1부터 45까지만 돼요.")
    if len(set(nums)) != len(nums):
        raise HTTPException(400, f"{label}에 같은 번호가 두 번 들어갔어요.")


class RecommendIn(BaseModel):
    games: int = Field(5, ge=1, le=5)
    method: Literal["unpopular", "popular", "spread", "random"] = "unpopular"
    fixed: list[int] = Field(default_factory=list, max_length=5)
    exclude: list[int] = Field(default_factory=list, max_length=30)


class SimulateIn(BaseModel):
    games: int = Field(5, ge=1, le=5)
    period: int = Field(52, ge=1, le=5000)


class AnalyzeIn(BaseModel):
    numbers: list[int] = Field(min_length=6, max_length=6)


@router.api_route("/", methods=["GET", "HEAD"], response_class=HTMLResponse)
def index(request: Request):
    last = lotto.draw(lotto.latest)
    res = templates.TemplateResponse(
        request, "index.html", {
            "latest": lotto.latest,
            "last": last,
            "store_since": lotto.store_since,
            "v": ASSET_VERSION,
            "base": BASE_PATH,
        },
    )
    res.headers["Cache-Control"] = "no-store"
    return res


@router.get("/api/health")
def health():
    return {"ok": True, "latest": lotto.latest}


@router.post("/api/recommend")
def recommend(body: RecommendIn, response: Response):
    _check_numbers(body.fixed, "고정수")
    _check_numbers(body.exclude, "제외수")
    if set(body.fixed) & set(body.exclude):
        raise HTTPException(400, "같은 번호를 고정수와 제외수에 같이 넣을 수 없어요.")
    if not _heavy.acquire(timeout=20):
        raise HTTPException(503, "지금 계산이 밀려 있어요. 잠시 후 다시 눌러 주세요.")
    try:
        out = lotto.recommend(body.games, body.method, body.fixed, body.exclude)
        # 홈페이지(wodnjs.com)가 이 머리말을 읽어 회원별로 뽑은 번호를 적어 두고, 브라우저에는 빼고 보낸다.
        response.headers["X-Lotto-Picks"] = json.dumps(
            {"method": body.method, "games": [g["numbers"] for g in out["games"]]}, separators=(",", ":"))
        return out
    except ValueError as e:
        raise HTTPException(400, str(e))
    finally:
        _heavy.release()


@router.post("/api/analyze")
def analyze(body: AnalyzeIn):
    _check_numbers(body.numbers, "번호")
    return lotto.analyze(body.numbers)


# 계산이 큰 요청(추천, 시뮬레이션)은 한 번에 두 개까지만 돌린다. 나머지는 차례를 기다린다.
# 서비스 메모리 한도(512MB)와 CPU 한도 안에서 돌게 하려는 것.
_heavy = threading.BoundedSemaphore(2)


@router.post("/api/simulate")
def simulate(body: SimulateIn):
    if not _heavy.acquire(timeout=20):
        raise HTTPException(503, "지금 계산이 밀려 있어요. 잠시 후 다시 눌러 주세요.")
    try:
        return lotto.simulate(body.games, body.period)
    finally:
        _heavy.release()


@router.get("/api/numbers")
def numbers():
    return {"latest": lotto.latest, "numbers": lotto.number_stats}


@router.get("/api/draws")
def draws(limit: int = Query(10, ge=1, le=50), before: int | None = None):
    return {"draws": lotto.recent_draws(limit, before)}


@router.get("/api/draw/{rnd}")
def draw(rnd: int):
    d = lotto.draw(rnd)
    if d is None:
        raise HTTPException(404, f"1회부터 {lotto.latest}회까지만 있어요.")
    return d


@router.get("/api/stores")
def stores(limit: int = Query(3000, ge=1, le=20000)):
    # 화면은 1등이 나온 곳만 쓴다. 2등만 나온 곳까지 보내면 받는 양이 몇 배가 된다.
    return {"since": lotto.store_since, "stores": lotto.first_stores[:limit]}


app.include_router(router)

if BASE_PATH:
    @app.get(BASE_PATH, include_in_schema=False)
    def to_base():
        return RedirectResponse(f"{BASE_PATH}/", status_code=301)


@app.middleware("http")
async def cache_headers(request: Request, call_next):
    res = await call_next(request)
    res.headers.setdefault("X-Content-Type-Options", "nosniff")
    res.headers.setdefault("X-Frame-Options", "DENY")
    res.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith(f"{BASE_PATH}/static/"):
        # ?v= 가 붙은 주소는 파일이 바뀌면 주소도 바뀌니 오래 둬도 돼요.
        if "v" in request.query_params:
            res.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            res.headers["Cache-Control"] = "no-cache"
    return res
