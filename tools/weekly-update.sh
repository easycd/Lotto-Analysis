#!/usr/bin/env bash
# 매주 새 회차를 받아 GitHub에 올리고, 돌고 있는 사이트가 읽는 자리에 놓는다.
# jwserver에서 systemd 사용자 타이머(tools/systemd/)가 부른다. sudo 없이 돈다.
#   REPO_DIR   이 작업만 쓰는 저장소 사본 (기본 ~/.local/share/lotto-update/repo)
#   LIVE_CSV   사이트가 읽는 파일 (기본 /var/lib/webgames/lotto/lotto.csv, 폴더가 없으면 건너뜀)
set -euo pipefail

REPO_URL="${REPO_URL:-https://github.com/easycd/Lotto-Analysis.git}"
REPO_DIR="${REPO_DIR:-$HOME/.local/share/lotto-update/repo}"
LIVE_CSV="${LIVE_CSV:-/var/lib/webgames/lotto/lotto.csv}"

if [[ ! -d "$REPO_DIR/.git" ]]; then
  mkdir -p "$(dirname "$REPO_DIR")"
  git clone -q "$REPO_URL" "$REPO_DIR"
fi
cd "$REPO_DIR"
git fetch -q origin main
git checkout -q -B main origin/main   # 이 사본은 손으로 고치지 않는다

code=0
python3 tools/update_data.py || code=$?
# 1 = 사이트 형식이 바뀜: 아무것도 안 고쳤으니 여기서 끝 (타이머가 실패로 남김)
if [[ $code == 1 ]]; then exit 1; fi

if ! git diff --quiet -- data/lotto.csv; then
  last="$(tail -n 1 data/lotto.csv | cut -d, -f1)"
  git -c user.name=easycd -c user.email=102917842+easycd@users.noreply.github.com \
    commit -q -m "당첨 기록 ${last}회까지" -- data/lotto.csv
  git push -q origin main
  echo "GitHub에 올렸어요: ${last}회까지"
fi

# 사이트가 읽는 자리에 놓기. 내용이 같으면 그대로 둔다. 사이트는 새 회차를 보면 스스로 다시 뜬다.
live_dir="$(dirname "$LIVE_CSV")"
if [[ -d "$live_dir" && -w "$live_dir" ]]; then
  if ! cmp -s data/lotto.csv "$LIVE_CSV"; then
    cp data/lotto.csv "$LIVE_CSV.tmp"
    chmod 0644 "$LIVE_CSV.tmp"
    mv -f "$LIVE_CSV.tmp" "$LIVE_CSV"
    echo "사이트 기록을 바꿨어요: $LIVE_CSV"
  fi
else
  echo "사이트 기록 폴더가 없어요($live_dir). GitHub에만 올렸어요."
fi

# 2 = 새 회차가 아직 다 안 올라옴: 실패는 아니고 다음 차례에 다시 받는다
exit 0
