import os
import sys

# glibc는 스레드마다 메모리 구역을 따로 잡아서, 요청이 몰리면 쓰지도 않는 메모리가 수백 MB 쌓인다
# (재 보니 800MB까지 갔고 서비스 한도는 512MB). 구역을 2개로 묶으면 380MB 안에서 돈다.
# 이 값은 프로세스가 뜰 때만 읽히므로, 없으면 넣고 다시 띄운다.
if sys.platform == "linux" and "MALLOC_ARENA_MAX" not in os.environ:
    os.environ["MALLOC_ARENA_MAX"] = "2"
    os.execv(sys.executable, [sys.executable, "-m", "app"])

import uvicorn  # noqa: E402

# 서버에서는 HOST=127.0.0.1 PORT=8083 BASE_PATH=/lotto 로 띄웁니다.
uvicorn.run(
    "app.main:app",
    host=os.environ.get("HOST", "127.0.0.1"),
    port=int(os.environ.get("PORT", "8000")),
    proxy_headers=False,
    server_header=False,
)
