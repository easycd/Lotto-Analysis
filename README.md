# Lotto-Analysis

로또 6/45 1회부터의 당첨 기록으로 만든 번호 추천 사이트와 분석 스크립트. 기록은 매주 새 회차가 붙는다.

## 실행

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

브라우저에서 http://localhost:8000

### 서버에서 (wodnjs.com/lotto)

```bash
HOST=127.0.0.1 PORT=8083 BASE_PATH=/lotto .venv/bin/python -m app
```

- 화면과 API가 모두 `/lotto` 아래로 갑니다. `BASE_PATH` 를 비우면 `/` 기준.
- 로그인은 홈페이지(easycd/wodnjs.com_Web)가 맡습니다. 로그인한 회원의 요청만 이 앱으로 넘어오고, 번호를 뽑을 때 응답 머리말 `X-Lotto-Picks` 에 뽑은 번호를 실어 주면 홈페이지가 회원별 기록으로 남깁니다. API가 401을 받으면 화면이 홈페이지 로그인 창으로 갑니다.
- 상태 확인: `GET /lotto/api/health`
- HTML은 `Cache-Control: no-store`, JS와 CSS는 `?v=` 붙은 주소로 오래 캐시합니다.
- 실행 중에 밖으로 나가는 연결이 없습니다. 글꼴과 지도는 브라우저가 CDN에서 받습니다.

## 화면

| 탭 | 내용 |
|---|---|
| 추천 | 1~5게임 번호 뽑기. 덜 고르는 번호, 많이 고르는 번호, 안 겹치는 번호, 자동 중에 고르고 고정수와 제외수를 넣을 수 있다. 게임별 인기도와 한 게임이라도 당첨될 확률을 보여 준다 |
| 내 번호 | 고른 6개의 인기도, 1회부터 매주 샀을 때 등수별 횟수와 금액 |
| 시뮬레이션 | 세 방식으로 지난 회차를 매주 샀을 때 쓴 돈과 받은 돈(세후) 비교 |
| 당첨번호 | 회차별 당첨번호와 당첨금, 1등 판매점. 번호별 나온 횟수, 안 나온 기간, 인기도 |
| 판매점 | 1등 판매점 지도와 지역별 순위 |

## 추천 방식

번호를 맞히는 규칙은 찾지 못했다(`analysis/lotto_analysis3_result.txt`). 그래서 추천은 당첨 확률이 아니라 당첨됐을 때 나눠 갖는 사람 수를 줄이는 쪽으로 한다.

- 회차별 3등 당첨자 수(2등 총당첨금으로 판매량 보정)를 그 회차 당첨번호로 RidgeCV 회귀해 번호별 인기도 계수를 구한다. 서버 시작 시 CSV를 읽어 계산한다.
- 조합의 계수 합으로 예상 공동 당첨자 수를 평균 조합 대비로 낸다. 화면에서는 이 값을 인기도(평균 100)라고 부른다.
- '덜 고르는 번호'는 연속번호 1쌍 이하, 용지 같은 줄·칸 2개 이하, 31 이하 2개 이상인 조합 중 점수가 낮은 것을 게임끼리 겹치지 않게 고른다.
- '많이 고르는 번호'는 반대로 점수가 높은 조합을 고른다. 사람들이 실제로 고르는 무늬를 가리지 않고, 게임끼리 번호 두 개까지는 겹쳐도 둔다.
- '한 게임이라도 당첨될 확률'은 가상 추첨 40만 회에 대입해 계산한다.

## 폴더

- `app/` FastAPI 앱 (`data.py` 계산, `main.py` 라우트, `templates/`, `static/`)
- `data/lotto.csv` 당첨 기록 (1회부터, 매주 한 줄씩 늘어남)
- `tools/` 새 회차 받기 (`update_data.py`, `weekly-update.sh`, `systemd/`)
- `analysis/` 분석 스크립트 1~3차와 결과

## 당첨 기록 갱신

기록은 동행복권 사이트(https://www.dhlottery.co.kr/lt645/result)에서 받는다.

```bash
python3 tools/update_data.py          # data/lotto.csv 에 새 회차를 붙임
python3 tools/update_data.py --check  # 받아만 보고 파일은 안 고침
```

- 붙이기 전에 이미 가진 마지막 회차를 다시 받아 파일과 같은지 본다. 다르면 사이트 형식이 바뀐 것으로 보고 아무것도 고치지 않는다.
- 번호, 추첨일(앞 회차에서 7일 뒤), 판매점 수가 맞는지 확인한다. 추첨 직후라 판매점이 덜 올라와 있으면 다음 차례로 미룬다.

서버(jwserver)에서는 사용자 타이머가 매주 돌린다. 토요일 21시 30분부터 수요일까지 다섯 번 받아 보고, 새 회차가 있으면 GitHub에 올리고 사이트가 읽는 파일(`LOTTO_DATA`, 서버에서는 `/var/lib/webgames/lotto/lotto.csv`)을 바꾼다. 사이트는 새 회차가 들어온 걸 보면 스스로 다시 뜬다(몇 초).

```bash
# 타이머 설치 (한 번, sudo 없이)
git clone https://github.com/easycd/Lotto-Analysis.git ~/.local/share/lotto-update/repo
cp ~/.local/share/lotto-update/repo/tools/systemd/lotto-update.* ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now lotto-update.timer
systemctl --user start lotto-update.service   # 지금 한 번 돌려 보기
journalctl --user -u lotto-update -n 20        # 결과 보기
```
