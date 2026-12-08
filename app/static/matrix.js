(() => {
  const canvas = document.getElementById("matrix");
  const ctx = canvas.getContext("2d");
  const KANA = "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン";
  const NUMS = Array.from({ length: 45 }, (_, i) => String(i + 1));
  const SIZE = 16;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let cols = 0, drops = [], w = 0, h = 0, timer = null;

  function glyph() {
    return Math.random() < 0.45 ? NUMS[(Math.random() * 45) | 0] : KANA[(Math.random() * KANA.length) | 0];
  }

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    w = window.innerWidth; h = window.innerHeight;
    canvas.width = w * dpr; canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cols = Math.ceil(w / SIZE);
    drops = Array.from({ length: cols }, () => Math.random() * -h / SIZE);
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, w, h);
  }

  function frame() {
    ctx.fillStyle = "rgba(0, 0, 0, 0.07)";
    ctx.fillRect(0, 0, w, h);
    ctx.font = `${SIZE - 2}px "JetBrains Mono", ui-monospace, monospace`;
    ctx.textAlign = "center";
    for (let i = 0; i < cols; i++) {
      const y = drops[i] * SIZE;
      if (y > 0) {
        const head = Math.random() < 0.08;
        ctx.fillStyle = head ? "#d6ffe2" : "#1ee865";
        ctx.shadowColor = "#39ff7a";
        ctx.shadowBlur = head ? 8 : 0;
        ctx.fillText(glyph(), i * SIZE + SIZE / 2, y);
      }
      if (y > h && Math.random() > 0.975) drops[i] = 0;
      drops[i] += 1;
    }
    ctx.shadowBlur = 0;
  }

  function staticFill() {
    for (let k = 0; k < 40; k++) frame();
  }

  function start() {
    if (timer || reduce) return;
    timer = setInterval(frame, 55);
  }
  function stop() { clearInterval(timer); timer = null; }

  resize();
  if (reduce) staticFill(); else start();
  let rt;
  window.addEventListener("resize", () => {
    clearTimeout(rt);
    rt = setTimeout(() => { resize(); if (reduce) staticFill(); }, 150);
  });
  document.addEventListener("visibilitychange", () => (document.hidden ? stop() : start()));
})();
