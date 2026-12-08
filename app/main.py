from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from .data import LottoData

BASE = Path(__file__).resolve().parent

app = FastAPI(title="Lotto Analysis", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")

lotto = LottoData()
ASSET_VERSION = int(max(f.stat().st_mtime for f in (BASE / "static").iterdir()))


def _check_numbers(nums: list[int], label: str):
    if any(n < 1 or n > 45 for n in nums):
        raise HTTPException(400, f"{label}는 1부터 45까지만 돼요.")
    if len(set(nums)) != len(nums):
        raise HTTPException(400, f"{label}에 같은 번호가 두 번 들어갔어요.")


class RecommendIn(BaseModel):
    games: int = Field(5, ge=1, le=5)
    method: Literal["unpopular", "spread", "random"] = "unpopular"
    fixed: list[int] = Field(default_factory=list, max_length=5)
    exclude: list[int] = Field(default_factory=list, max_length=30)


class SimulateIn(BaseModel):
    games: int = Field(5, ge=1, le=5)
    period: int = Field(52, ge=1, le=5000)


class AnalyzeIn(BaseModel):
    numbers: list[int] = Field(min_length=6, max_length=6)


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    last = lotto.draw(lotto.latest)
    return templates.TemplateResponse(
        request, "index.html", {
            "latest": lotto.latest,
            "last": last,
            "store_since": lotto.store_since,
            "v": ASSET_VERSION,
        },
    )


@app.post("/api/recommend")
def recommend(body: RecommendIn):
    _check_numbers(body.fixed, "고정수")
    _check_numbers(body.exclude, "제외수")
    if set(body.fixed) & set(body.exclude):
        raise HTTPException(400, "같은 번호를 고정수와 제외수에 같이 넣을 수 없어요.")
    try:
        return lotto.recommend(body.games, body.method, body.fixed, body.exclude)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/analyze")
def analyze(body: AnalyzeIn):
    _check_numbers(body.numbers, "번호")
    return lotto.analyze(body.numbers)


@app.post("/api/simulate")
def simulate(body: SimulateIn):
    return lotto.simulate(body.games, body.period)


@app.get("/api/numbers")
def numbers():
    return {"latest": lotto.latest, "numbers": lotto.number_stats}


@app.get("/api/draws")
def draws(limit: int = Query(10, ge=1, le=50), before: int | None = None):
    return {"draws": lotto.recent_draws(limit, before)}


@app.get("/api/draw/{rnd}")
def draw(rnd: int):
    d = lotto.draw(rnd)
    if d is None:
        raise HTTPException(404, f"1회부터 {lotto.latest}회까지만 있어요.")
    return d


@app.get("/api/stores")
def stores(limit: int = Query(3000, ge=1, le=20000)):
    return {"since": lotto.store_since, "stores": lotto.stores[:limit]}
