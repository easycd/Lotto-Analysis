import os

import uvicorn

# 서버에서는 HOST=127.0.0.1 PORT=8083 BASE_PATH=/lotto 로 띄웁니다.
uvicorn.run(
    "app.main:app",
    host=os.environ.get("HOST", "127.0.0.1"),
    port=int(os.environ.get("PORT", "8000")),
    proxy_headers=False,
    server_header=False,
)
