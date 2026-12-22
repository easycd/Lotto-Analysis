(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const fmt = (v) => Number(v).toLocaleString("ko-KR");
  const won = (v) => fmt(v) + "원";
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const COMB = 8145060;

  function money(v) {
    v = Math.round(v);
    if (v >= 1e8) {
      const eok = v / 1e8;
      return (eok >= 100 ? fmt(Math.round(eok)) : eok.toFixed(1).replace(/\.0$/, "")) + "억원";
    }
    if (v >= 1e4) return fmt(Math.round(v / 1e4)) + "만원";
    return won(v);
  }

  const tone = (n) => (n <= 10 ? 1 : n <= 20 ? 2 : n <= 30 ? 3 : n <= 40 ? 4 : 5);
  const ball = (n, cls = "") => `<span class="ball r${tone(n)} ${cls}">${n}</span>`;
  function balls(nums, bonus, hit) {
    const hs = hit ? new Set(hit) : null;
    let h = nums.map((n) => ball(n, hs && !hs.has(n) ? "dim" : "")).join("");
    if (bonus) h += `<span class="plus">+</span>${ball(bonus, hs && !hs.has(bonus) ? "dim" : "")}`;
    return h;
  }

  const BASE = document.body.dataset.base || "";
  async function api(url, body) {
    const res = await fetch(BASE + url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
    const data = await res.json().catch(() => ({}));
    // 로그인이 풀렸으면 홈페이지 로그인 창으로 갔다가 여기로 돌아온다.
    if (res.status === 401 && BASE) {
      location.replace(`/?login=1&next=${encodeURIComponent(location.pathname + location.hash)}`);
      throw new Error("로그인이 필요해요.");
    }
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "잠시 후 다시 해 주세요.");
    return data;
  }

  function seg(id, onChange) {
    const el = document.getElementById(id);
    el.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b || b.classList.contains("on")) return;
      $$("button", el).forEach((x) => {
        x.classList.toggle("on", x === b);
        if (x.hasAttribute("aria-checked")) x.setAttribute("aria-checked", x === b);
      });
      onChange && onChange(b.dataset.v);
    });
    return () => $("button.on", el).dataset.v;
  }

  function slip(el, onClick) {
    el.innerHTML = Array.from({ length: 45 }, (_, i) => `<button type="button" data-n="${i + 1}">${i + 1}</button>`).join("");
    el.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (b) onClick(Number(b.dataset.n));
    });
  }

  let toastTimer;
  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 1800);
  }

  $$("[data-balls]").forEach((el) => { el.innerHTML = balls(el.dataset.balls.split(",").map(Number), Number(el.dataset.bonus)); });
  $$("[data-money]").forEach((el) => { el.textContent = money(Number(el.dataset.money)); });

  // ================================================================ 탭
  const VIEWS = ["pick", "mine", "sim", "history", "stores"];
  const onShow = {};
  function route() {
    const name = VIEWS.includes(location.hash.slice(1)) ? location.hash.slice(1) : "pick";
    VIEWS.forEach((v) => { $("#v-" + v).hidden = v !== name; });
    $$(".tabs a").forEach((a) => {
      const on = a.dataset.tab === name;
      a.classList.toggle("on", on);
      on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
    });
    window.scrollTo(0, 0);
    onShow[name] && onShow[name]();
  }
  window.addEventListener("hashchange", route);

  // ================================================================ 추천
  const picks = new Map(); // 번호 -> "fixed" | "excl"
  const pickSlip = $("#pick-slip");
  let current = [];
  let pickSeq = 0;

  const listOf = (k) => [...picks].filter(([, v]) => v === k).map(([n]) => n).sort((a, b) => a - b);

  function renderSlip() {
    $$("button", pickSlip).forEach((b) => { b.className = picks.get(Number(b.dataset.n)) || ""; });
    const f = listOf("fixed"), x = listOf("excl");
    $("#fixed-list").textContent = f.join(", ") || "없음";
    $("#excl-list").textContent = x.join(", ") || "없음";
    $("#slip-count").textContent = f.length || x.length ? `고정 ${f.length}, 제외 ${x.length}` : "";
  }

  const SCRAMBLE = "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊ0123456789";
  function reveal(rows) {
    // 번호가 뒤섞이다가 하나씩 자리를 잡는다
    const cells = [];
    rows.forEach((li, r) => $$(".ball", li).forEach((el, i) => cells.push({ el, at: 260 + r * 110 + i * 70, final: el.dataset.n, cls: el.dataset.cls })));
    if (reduce) { cells.forEach((c) => { c.el.className = c.cls; c.el.textContent = c.final; }); return; }
    const t0 = performance.now();
    const seq = pickSeq;
    let lastTick = 0;
    function tick(now) {
      if (seq !== pickSeq) return;
      const t = now - t0;
      const flip = now - lastTick > 55;
      if (flip) lastTick = now;
      let pending = false;
      for (const c of cells) {
        if (c.done) continue;
        if (t >= c.at) { c.el.className = c.cls; c.el.textContent = c.final; c.done = true; }
        else { pending = true; if (flip) c.el.textContent = SCRAMBLE[(Math.random() * SCRAMBLE.length) | 0]; }
      }
      if (pending) requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  }

  function shareCell(g) {
    const d = g.share_pct - 100;
    const wPct = Math.min(Math.abs(d) / 40, 1) * 50;
    const bar = d === 0 ? "" : `<i class="${d < 0 ? "lo" : "hi"}" style="width:${wPct.toFixed(1)}%"></i>`;
    return `<button class="share" data-check="${g.numbers.join(",")}" title="이 번호 확인하기" aria-label="인기도 ${g.share_pct}, 이 번호 확인하기">
      <b>${g.share_pct}</b><span class="delta">${bar}</span></button>`;
  }

  async function generate() {
    const seq = ++pickSeq;
    const err = $("#pick-err");
    const body = { games: Number(getGames()), method: getMethod(), fixed: listOf("fixed"), exclude: listOf("excl") };
    try {
      const d = await api("/api/recommend", body);
      if (seq !== pickSeq) return;
      err.hidden = true;
      current = d.games;
      $("#ticket-title").textContent = `${d.games.length}게임`;
      $("#ticket-rows").innerHTML = d.games.map((g, i) => `
        <li><span class="slot">${"ABCDE"[i]}</span>
          <span class="balls">${g.numbers.map((n) => `<span class="ball scramble" data-n="${n}" data-cls="ball r${tone(n)}">0</span>`).join("")}</span>
          ${shareCell(g)}</li>`).join("");
      $("#any-win").innerHTML = `${d.any_win_pct}%<small>5등 이상</small>`;
      $("#first-prob").innerHTML = `${fmt(Math.round(COMB / d.distinct))}<small>분의 1</small>`;
      reveal($$("#ticket-rows li"));
    } catch (e) {
      if (seq !== pickSeq) return;
      err.textContent = e.message;
      err.hidden = false;
    }
  }

  const getGames = seg("games", generate);
  const getMethod = seg("method", generate);
  let slipTimer;
  slip(pickSlip, (n) => {
    const cur = picks.get(n);
    if (!cur) picks.set(n, listOf("fixed").length >= 5 ? "excl" : "fixed");
    else if (cur === "fixed") picks.set(n, "excl");
    else picks.delete(n);
    renderSlip();
    clearTimeout(slipTimer);
    slipTimer = setTimeout(generate, 450);
  });
  $("#slip-reset").addEventListener("click", () => { picks.clear(); renderSlip(); generate(); });
  $("#pick-go").addEventListener("click", generate);

  $("#pick-copy").addEventListener("click", async () => {
    if (!current.length) return;
    const text = current.map((g, i) => `${"ABCDE"[i]}  ${g.numbers.map((n) => String(n).padStart(2, "0")).join(" ")}`).join("\n");
    const legacy = () => {
      const ta = Object.assign(document.createElement("textarea"), { value: text, readOnly: true });
      ta.style.cssText = "position:fixed;top:0;opacity:0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    };
    let ok = false;
    try {
      if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); ok = true; }
    } catch { /* 권한이 없으면 아래 방식으로 */ }
    if (!ok) ok = legacy();
    toast(ok ? "번호를 복사했어요" : "복사가 안 됐어요");
  });

  $("#ticket-rows").addEventListener("click", (e) => {
    const b = e.target.closest("[data-check]");
    if (!b) return;
    setMine(b.dataset.check.split(",").map(Number));
    location.hash = "#mine";
  });

  // ================================================================ 내 번호
  const mine = new Set();
  const checkSlip = $("#check-slip");
  function renderMine() {
    $$("button", checkSlip).forEach((b) => b.classList.toggle("sel", mine.has(Number(b.dataset.n))));
    $("#check-count").textContent = mine.size;
    if (mine.size === 6) analyze();
    else $("#check-out").innerHTML = `<p class="empty">${mine.size ? `${6 - mine.size}개 더 골라 주세요.` : "번호 6개를 골라 주세요."}</p>`;
  }
  function setMine(nums) { mine.clear(); nums.forEach((n) => mine.add(n)); renderMine(); }
  slip(checkSlip, (n) => {
    if (mine.has(n)) mine.delete(n);
    else if (mine.size < 6) mine.add(n);
    else return toast("6개까지만 고를 수 있어요");
    renderMine();
  });
  $("#check-reset").addEventListener("click", () => setMine([]));

  const RANK_BY_MATCH = { 6: "1등", 5: "3등 이상", 4: "4등", 3: "5등" };
  async function analyze() {
    const out = $("#check-out");
    const nums = [...mine];
    try {
      const d = await api("/api/analyze", { numbers: nums });
      if (nums.join() !== [...mine].join()) return;
      const diff = d.share_pct - 100;
      const headline = diff === 0 ? "딱 평균만큼 고르는 번호예요" : `남들보다 ${Math.abs(diff)}% ${diff < 0 ? "덜" : "더 많이"} 고르는 번호예요`;
      const pos = 100 - d.less_popular_than; // 0 = 가장 덜 고름
      const where = pos <= 50 ? `인기 하위 ${Math.max(pos, 0.1).toFixed(1)}%` : `인기 상위 ${Math.max(d.less_popular_than, 0.1).toFixed(1)}%`;
      const wonCount = d.summary.reduce((a, s) => a + s.count, 0);
      const best = d.best_match >= 3 ? `${d.best_match}개 맞음` : "당첨 없음";
      const rows = d.summary.map((s) => `<tr><td>${s.rank}등</td><td class="num">${fmt(s.count)}회</td><td class="num">${s.amount ? won(s.amount) : "-"}</td></tr>`).join("");
      const wins = d.wins.length
        ? `<h3>4등 이상 당첨된 회차</h3><div class="table-wrap"><table class="tbl"><tbody>${d.wins.map((w) => `
            <tr class="click" data-draw="${w.round}"><td class="num">${w.round}회</td><td>${w.rank}등</td>
            <td><span class="balls sm">${balls(w.numbers, w.rank === 2 ? w.bonus : null, w.rank === 2 ? [...w.matched, w.bonus] : w.matched)}</span></td></tr>`).join("")}
          </tbody></table></div>`
        : "";
      out.innerHTML = `
        <div class="balls" style="margin-bottom:18px">${balls(d.numbers)}</div>
        <div class="meter">
          <div class="meter-head"><b>${headline}</b><span>${where}</span></div>
          <div class="meter-track"><i style="left:${Math.min(Math.max(pos, 1), 99)}%"></i></div>
          <div class="meter-ends"><span>덜 고름</span><span>많이 고름</span></div>
        </div>
        <h3>1회부터 매주 이 번호를 샀다면</h3>
        <div class="stats">
          <div class="stat"><span>쓴 돈</span><b>${money(d.spent)}</b></div>
          <div class="stat"><span>당첨금</span><b>${money(d.total)}</b></div>
          <div class="stat"><span>당첨 횟수</span><b>${fmt(wonCount)}회</b></div>
          <div class="stat"><span>가장 잘 맞은 때</span><b>${best}</b><small>${RANK_BY_MATCH[d.best_match] || ""}</small></div>
        </div>
        <div class="table-wrap"><table class="tbl"><thead><tr><th>등수</th><th class="num">횟수</th><th class="num">당첨금</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${wins}
        <p class="note">1~3등은 그 회차 실제 당첨금, 4등은 5만원, 5등은 5천원으로 계산했어요. 세금은 빼지 않았어요.</p>`;
    } catch (e) {
      out.innerHTML = `<p class="err">${esc(e.message)}</p>`;
    }
  }
  $("#check-out").addEventListener("click", (e) => {
    const r = e.target.closest("[data-draw]");
    if (!r) return;
    loadDraw(Number(r.dataset.draw));
    setHistMode("draws");
    location.hash = "#history";
  });

  // ================================================================ 시뮬레이션
  const SIM_NAMES = { unpopular: "덜 고르는 번호", spread: "안 겹치는 번호", random: "자동" };
  let simLoaded = false;
  let simSeq = 0;
  async function simulate() {
    const out = $("#sim-out");
    const btn = $("#sim-go");
    const seq = ++simSeq;
    btn.disabled = true;
    if (!simLoaded) out.innerHTML = `<p class="empty">계산하고 있어요.</p>`;
    try {
      const d = await api("/api/simulate", { games: Number(getSimGames()), period: Number(getSimPeriod()) });
      if (seq !== simSeq) return; // 그사이 조건을 바꿨으면 나중 결과만 보여 준다
      simLoaded = true;
      const ms = Object.entries(d.methods);
      const spent = ms[0][1].spent;
      const rates = ms.map(([, m]) => (m.net / spent) * 100);
      const max = Math.max(110, ...rates.map((r) => r * 1.05));
      const bars = ms.map(([k, m], i) => `
        <div class="bar-row">
          <span class="name">${SIM_NAMES[k]}</span>
          <span class="track"><i style="width:${(rates[i] / max * 100).toFixed(1)}%"></i><u style="left:${(100 / max * 100).toFixed(1)}%"></u></span>
          <span class="val"><b>${rates[i].toFixed(1)}%</b><small>${money(m.net)}</small></span>
        </div>`).join("");
      const rows = ms.map(([k, m]) => {
        const c = m.counts;
        const r = (x) => Math.round(x * 100) / 100;
        return `<tr><td>${SIM_NAMES[k]}</td><td class="num">${money(m.gross)}</td><td class="num">${money(m.net)}</td>
          <td class="num">${m.any_win_weeks}%</td><td class="num">${r(c["1"])}</td><td class="num">${r(c["2"] + c["3"])}</td><td class="num">${r(c["4"])}</td><td class="num">${r(c["5"])}</td><td class="num">${m.share_pct}</td></tr>`;
      }).join("");
      out.innerHTML = `
        <div class="stats" style="margin-top:20px">
          <div class="stat"><span>기간</span><b>${d.from}~${d.to}회</b><small>${fmt(d.weeks)}주</small></div>
          <div class="stat"><span>쓴 돈</span><b>${money(spent)}</b><small>매주 ${d.games}게임</small></div>
          <div class="stat"><span>이 기간 1등 당첨 확률</span><b>${(d.weeks * d.games / COMB * 100).toFixed(3)}%</b><small>${fmt(Math.round(COMB / (d.weeks * d.games)))}분의 1</small></div>
        </div>
        <h3>쓴 돈 대비 받은 돈</h3>
        <div class="bars">${bars}</div>
        <p class="hint">세로선이 본전이에요.</p>
        <h3>방식별 결과</h3>
        <div class="table-wrap"><table class="tbl sticky">
          <thead><tr><th>방식</th><th class="num">당첨금</th><th class="num">세금 떼고</th><th class="num">당첨된 주</th><th class="num">1등</th><th class="num">2~3등</th><th class="num">4등</th><th class="num">5등</th><th class="num">인기도</th></tr></thead>
          <tbody>${rows}</tbody></table></div>`;
    } catch (e) {
      if (seq === simSeq) out.innerHTML = `<p class="err">${esc(e.message)}</p>`;
    } finally {
      if (seq === simSeq) btn.disabled = false;
    }
  }
  const getSimGames = seg("sim-games", simulate);
  const getSimPeriod = seg("sim-period", simulate);
  $("#sim-go").addEventListener("click", simulate);
  onShow.sim = () => { if (!simLoaded) simulate(); };

  // ================================================================ 기록: 회차별
  const drawNo = $("#draw-no");
  let recentOldest = null;
  let shownDraw = null;
  let drawSeq = 0;

  function markRecent() { $$("#recent button").forEach((b) => b.classList.toggle("on", Number(b.dataset.draw) === shownDraw)); }

  async function loadDraw(n) {
    n = Math.max(1, Math.min(window.LATEST, n || window.LATEST));
    drawNo.value = n;
    const out = $("#draw-out");
    const seq = ++drawSeq;
    try {
      const d = await api(`/api/draw/${n}`);
      if (seq !== drawSeq) return; // 빨리 넘기면 마지막에 누른 회차만 보여 준다
      shownDraw = d.round;
      markRecent();
      const rk = d.ranks.map((r) => `<tr><td>${r.rank}등</td><td class="num">${fmt(r.winners)}명</td><td class="num">${r.winners ? won(r.prize) : "-"}</td></tr>`).join("");
      const a = d.auto;
      const autoLine = a["자동"] != null ? `<p class="hint">1등은 자동 ${a["자동"]}명, 수동 ${a["수동"]}명, 반자동 ${a["반자동"]}명이에요.</p>` : "";
      const st = d.stores.length
        ? `<h3>1등 나온 곳</h3><div class="table-wrap"><table class="tbl"><tbody>${d.stores.map((s) => `<tr><td class="wrap">${esc(s.name)}<small>${esc(s.addr)}</small></td><td class="num">${s.count > 1 ? `${s.count}게임` : ""}</td></tr>`).join("")}</tbody></table></div>`
        : "";
      out.innerHTML = `
        <p class="draw-title"><b>${d.round}회</b><span>${d.date}</span></p>
        <div class="balls">${balls(d.numbers, d.bonus)}</div>
        <p class="hint">인기도 ${d.share_pct}. 100보다 낮으면 남들이 덜 고른 번호예요.</p>
        <div class="table-wrap"><table class="tbl"><thead><tr><th>등수</th><th class="num">당첨자</th><th class="num">한 명당 당첨금</th></tr></thead><tbody>${rk}</tbody></table></div>
        ${autoLine}${st}`;
    } catch (e) {
      if (seq === drawSeq) out.innerHTML = `<p class="err">${esc(e.message)}</p>`;
    }
  }
  $("#draw-form").addEventListener("submit", (e) => { e.preventDefault(); loadDraw(Number(drawNo.value)); });
  $("#draw-prev").addEventListener("click", () => loadDraw(Number(drawNo.value) - 1));
  $("#draw-next").addEventListener("click", () => loadDraw(Number(drawNo.value) + 1));

  let recentBusy = false;
  async function loadRecent() {
    if (recentBusy) return; // 두 번 눌러도 같은 회차가 두 번 붙지 않게
    recentBusy = true;
    const more = $("#recent-more");
    const q = recentOldest ? `&before=${recentOldest}` : "";
    let d;
    try {
      d = await api(`/api/draws?limit=10${q}`);
    } catch (e) {
      toast(e.message);
      return;
    } finally {
      recentBusy = false;
    }
    more.hidden = false;
    $("#recent").insertAdjacentHTML("beforeend", d.draws.map((x) => `
      <li><button data-draw="${x.round}"><span class="rn">${x.round}회</span>
        <span class="balls sm">${balls(x.numbers, x.bonus)}</span>
        <span class="pz">${x.winners ? money(x.prize) : "-"}</span></button></li>`).join(""));
    if (d.draws.length) recentOldest = d.draws[d.draws.length - 1].round;
    $("#recent-more").hidden = recentOldest <= 1;
    markRecent();
  }
  $("#recent").addEventListener("click", (e) => {
    const b = e.target.closest("[data-draw]");
    if (!b) return;
    loadDraw(Number(b.dataset.draw));
    if (window.innerWidth <= 860) $("#draw-out").scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
  });
  $("#recent-more").addEventListener("click", loadRecent);

  // ================================================================ 기록: 번호별
  const METRIC = {
    count: { v: (s) => s.count, label: (s) => s.count, unit: "회", hint: (L) => `지금까지 나온 횟수예요. 번호마다 평균 ${(L * 6 / 45).toFixed(0)}번쯤 나와요. 많이 나왔다고 앞으로 더 잘 나오진 않아요.` },
    recent52: { v: (s) => s.recent52, label: (s) => s.recent52, unit: "회", hint: () => "최근 52회 동안 나온 횟수예요. 평균은 7번쯤이에요." },
    gap: { v: (s) => s.gap, label: (s) => s.gap, unit: "회 전", hint: () => "마지막으로 나온 뒤 몇 회가 지났는지예요. 오래 안 나왔다고 곧 나오는 건 아니에요." },
    pop: { v: (s) => 46 - s.pop_rank, label: (s) => s.pop_rank, unit: "위", hint: () => "사람들이 많이 고르는 순위예요. 밝을수록 인기 번호라, 당첨되면 나눌 사람이 많아요." },
  };
  let numStats = null;
  let metric = "count";
  let heatSel = null;

  function renderHeat() {
    if (!numStats) return;
    const m = METRIC[metric];
    const vals = numStats.map(m.v);
    const lo = Math.min(...vals), hi = Math.max(...vals);
    $("#heat").innerHTML = numStats.map((s) => {
      const h = hi === lo ? 0.5 : (m.v(s) - lo) / (hi - lo);
      return `<button class="cell ${h > 0.5 ? "bright" : ""} ${heatSel === s.n ? "on" : ""}" style="--h:${h.toFixed(3)}" data-n="${s.n}" title="${s.n}번, ${m.label(s)}${m.unit}"><span class="n">${s.n}</span><span class="v">${m.label(s)}</span></button>`;
    }).join("");
    $("#metric-hint").textContent = m.hint(window.LATEST);
    const ends = metric === "pop" ? ["45위", "1위"] : [lo + m.unit, hi + m.unit];
    $("#legend-lo").textContent = ends[0];
    $("#legend-hi").textContent = ends[1];
  }
  function renderDetail() {
    const s = numStats && numStats[heatSel - 1];
    if (!s) return;
    $("#heat-detail").innerHTML = `
      <div class="detail-head">${ball(s.n)}<b>${s.n}번</b></div>
      <dl>
        <dt>나온 횟수</dt><dd>${s.count}회</dd>
        <dt>보너스 번호로</dt><dd>${s.bonus}회</dd>
        <dt>최근 1년</dt><dd>${s.recent52}회</dd>
        <dt>마지막으로 나온 때</dt><dd>${s.last}회, ${s.gap}회 전</dd>
        <dt>인기 순위</dt><dd>45개 중 ${s.pop_rank}위</dd>
      </dl>`;
  }
  seg("metric", (v) => { metric = v; renderHeat(); });
  $("#heat").addEventListener("click", (e) => {
    const c = e.target.closest(".cell");
    if (!c) return;
    heatSel = Number(c.dataset.n);
    $$("#heat .cell").forEach((x) => x.classList.toggle("on", x === c));
    renderDetail();
  });

  function setHistMode(v) {
    $$("#hist-mode button").forEach((b) => b.classList.toggle("on", b.dataset.v === v));
    $("#hist-draws").hidden = v !== "draws";
    $("#hist-numbers").hidden = v !== "numbers";
    if (v === "numbers" && !numStats) {
      api("/api/numbers")
        .then((d) => { numStats = d.numbers; renderHeat(); })
        .catch((e) => { $("#metric-hint").textContent = e.message; });
    }
  }
  seg("hist-mode", setHistMode);

  let histLoaded = false;
  onShow.history = () => {
    if (histLoaded) return;
    histLoaded = true;
    if (!shownDraw) loadDraw(window.LATEST);
    loadRecent();
  };

  // ================================================================ 판매점
  let stores = null, map = null, region = "전체";
  const markers = new Map();

  function storeRows() {
    const q = $("#store-q").value.trim();
    return stores.filter((s) => !s.online && s.w1 > 0 && (region === "전체" || s.region === region) && (!q || s.addr.includes(q) || s.name.includes(q)));
  }
  function renderStores() {
    const rows = storeRows();
    $("#store-tbl tbody").innerHTML = rows.slice(0, 30).map((s, i) => `
      <tr class="click" data-i="${s.i}"><td class="num">${i + 1}</td><td class="wrap">${esc(s.name)}<small>${esc(s.addr)}</small></td><td class="num">${s.w1}</td><td class="num">${s.w2}</td></tr>`).join("")
      || `<tr><td colspan="4" class="empty">찾는 판매점이 없어요.</td></tr>`;
    const online = stores.find((s) => s.online);
    $("#store-foot").textContent = (rows.length > 30 ? `${fmt(rows.length)}곳 중 위에서 30곳만 보여 드려요.` : `모두 ${fmt(rows.length)}곳이에요.`) + (online ? ` 인터넷 구매로는 1등이 ${online.w1}번 나왔어요.` : "");
  }
  const home = () => ($("#map").clientWidth > 600 ? map.setView([36.35, 127.8], 7) : map.setView([36.0, 127.8], 6));
  let singles = null;
  function fitRegion() {
    if (!map) return;
    const pts = storeRows().filter((s) => s.lat != null).map((s) => [s.lat, s.lng]);
    if (region === "전체" || !pts.length) home();
    else map.fitBounds(pts, { padding: [24, 24], maxZoom: 13 });
  }
  function initMap() {
    if (map || typeof L === "undefined") return;
    map = L.map("map", { preferCanvas: true, scrollWheelZoom: false });
    home();
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
    // 1등이 한 번 나온 곳은 수가 많아 지도를 덮으므로 확대했을 때만 보인다
    singles = L.layerGroup();
    const multi = L.layerGroup().addTo(map);
    // 많이 나온 곳이 위에 오도록 적은 곳부터 그린다
    for (const s of stores.filter((x) => x.w1 && !x.online && x.lat != null).reverse()) {
      const m = L.circleMarker([s.lat, s.lng], {
        radius: s.w1 === 1 ? 4 : Math.min(2.5 + Math.sqrt(s.w1) * 1.8, 15),
        color: "#3dff84", weight: 1, opacity: s.w1 > 2 ? 0.95 : 0.55,
        fillColor: "#3dff84", fillOpacity: s.w1 > 2 ? 0.45 : s.w1 > 1 ? 0.2 : 0.12,
      }).bindPopup(`<b>${esc(s.name)}</b><small>${esc(s.addr)}</small>1등 ${s.w1}번, 2등 ${s.w2}번`);
      m.baseRadius = m.options.radius;
      m.addTo(s.w1 === 1 ? singles : multi);
      markers.set(s.i, m);
    }
    const sync = () => {
      const z = map.getZoom();
      const show = z >= 10;
      // 전국이 보이는 배율에서는 원을 줄여 뭉치지 않게 한다
      const k = z <= 6 ? 0.4 : z === 7 ? 0.55 : z === 8 ? 0.75 : 1;
      multi.eachLayer((m) => m.setRadius(Math.max(m.baseRadius * k, 1.5)));
      if (show && !map.hasLayer(singles)) singles.addTo(map);
      if (!show && map.hasLayer(singles)) map.removeLayer(singles);
      $("#map-note").textContent = show ? "원이 클수록 1등이 많이 나온 곳이에요." : "1등이 두 번 이상 나온 곳만 보여요. 확대하면 다 나와요.";
    };
    map.on("zoomend", sync);
    sync();
  }
  $("#store-q").addEventListener("input", renderStores);
  $("#regions").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    region = b.dataset.v;
    $$("#regions button").forEach((x) => x.classList.toggle("on", x === b));
    renderStores();
    fitRegion();
  });
  $("#store-tbl").addEventListener("click", (e) => {
    const r = e.target.closest("[data-i]");
    const m = r && markers.get(Number(r.dataset.i));
    if (!m) return;
    map.setView(m.getLatLng(), 15);
    if (!map.hasLayer(singles)) singles.addTo(map);
    m.openPopup();
    $("#map").scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "center" });
  });
  onShow.stores = async () => {
    if (!stores) {
      let d;
      try {
        d = await api("/api/stores?limit=6000");
      } catch (e) {
        $("#store-foot").textContent = e.message;
        return;
      }
      stores = d.stores.map((s, i) => ({ ...s, i }));
      const count = {};
      stores.forEach((s) => { if (s.w1 && !s.online) count[s.region] = (count[s.region] || 0) + 1; });
      const regions = Object.keys(count).sort((a, b) => count[b] - count[a]);
      $("#regions").innerHTML = `<button class="on" data-v="전체">전체</button>` + regions.map((r) => `<button data-v="${esc(r)}">${esc(r)}</button>`).join("");
      renderStores();
    }
    initMap();
    map && map.invalidateSize();
  };

  // ================================================================ 시작
  renderSlip();
  renderMine();
  route();
  generate();
})();
