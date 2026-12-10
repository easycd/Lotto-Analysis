// 전체 화면 매트릭스 비: 한글 자모와 글자, 로또 번호(1~45)가 떨어진다.
(() => {
  const canvas = document.getElementById("rain");
  const ctx = canvas.getContext("2d");
  const HANGUL = "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎㅏㅑㅓㅕㅗㅛㅜㅠㅡㅣ가나다라마바사아자차카타파하";
  const COL = 20, ROW = 20;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let w = 0, h = 0, cols = [], timer = null;

  const glyph = () => (Math.random() < 0.5 ? String(1 + ((Math.random() * 45) | 0)) : HANGUL[(Math.random() * HANGUL.length) | 0]);

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = window.innerWidth; h = window.innerHeight;
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = Math.ceil(w / COL);
    cols = Array.from({ length: n }, () => ({
      y: (Math.random() * 2 - 1) * (h / ROW), // 화면 안팎에서 제각각 시작
      speed: 0.35 + Math.random() * 0.65,    // 열마다 다른 속도
      last: -1,
    }));
    ctx.fillStyle = "#010302";
    ctx.fillRect(0, 0, w, h);
  }

  function frame() {
    ctx.fillStyle = "rgba(1, 3, 2, 0.085)";
    ctx.fillRect(0, 0, w, h);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (let i = 0; i < cols.length; i++) {
      const c = cols[i];
      c.y += c.speed;
      const row = Math.floor(c.y);
      if (row === c.last) continue;
      c.last = row;
      if (row < 0) continue;
      const x = i * COL + COL / 2, y = row * ROW;
      // 바로 위 글자는 초록으로 덮어 꼬리로 남기고, 맨 앞 글자만 밝게
      ctx.font = '14px "JetBrains Mono", "Pretendard Variable", Pretendard, "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", ui-monospace, monospace';
      if (c.prev) {
        ctx.fillStyle = "#010302";
        ctx.fillRect(x - COL / 2, y - ROW, COL, ROW);
        ctx.fillStyle = "#19c95a";
        ctx.fillText(c.prev, x, y - ROW + 3);
      }
      const g = glyph();
      ctx.fillStyle = "#d9ffe6";
      ctx.fillText(g, x, y + 3);
      c.prev = g;
      if (y > h && Math.random() > 0.6) { c.y = Math.random() * -20; c.speed = 0.35 + Math.random() * 0.65; c.prev = null; c.last = -1; }
    }
  }

  function start() { if (!timer && !reduce) timer = setInterval(frame, 40); }
  function stop() { clearInterval(timer); timer = null; }

  function still() { for (let k = 0; k < 220; k++) frame(); }

  resize();
  if (reduce) still(); else start();

  let rt, lastW = w;
  window.addEventListener("resize", () => {
    // 모바일에서 주소창이 접힐 때(높이만 변함)는 다시 그리지 않는다
    if (window.innerWidth === lastW && Math.abs(window.innerHeight - h) < 160) return;
    clearTimeout(rt);
    rt = setTimeout(() => { lastW = window.innerWidth; resize(); if (reduce) still(); }, 150);
  });
  document.addEventListener("visibilitychange", () => (document.hidden ? stop() : start()));
})();
