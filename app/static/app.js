(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const won = (v) => Number(v).toLocaleString("ko-KR") + "원";
  const fmt = (v) => Number(v).toLocaleString("ko-KR");
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function money(v) {
    if (v >= 1e8) {
      const eok = Math.floor(v / 1e8), man = Math.round((v % 1e8) / 1e4);
      return `${fmt(eok)}억${man ? " " + fmt(man) + "만" : ""}원`;
    }
    if (v >= 1e4) return `${fmt(Math.round(v / 1e4))}만원`;
    return won(v);
  }

  function ball(n, extra = "") {
    const r = n <= 10 ? 1 : n <= 20 ? 2 : n <= 30 ? 3 : n <= 40 ? 4 : 5;
    return `<span class="ball r${r} ${extra}">${n}</span>`;
  }
  function balls(nums, bonus, hit) {
    const hs = hit ? new Set(hit) : null;
    let h = nums.map((n) => ball(n, hs && !hs.has(n) ? "dim" : "")).join("");
    if (bonus) h += `<span class="plus">+</span>${ball(bonus, hs && !hs.has(bonus) ? "dim" : "")}`;
    return h;
  }

  async function api(url, body) {
    const res = await fetch(url, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {});
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const d = data.detail;
      throw new Error(typeof d === "string" ? d : "입력값을 확인해 주세요.");
    }
    return data;
  }

  function seg(id, onChange) {
    const el = document.getElementById(id);
    el.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      el.querySelectorAll("button").forEach((x) => x.classList.toggle("on", x === b));
      onChange && onChange(b.dataset.v);
    });
    return () => $("button.on", el).dataset.v;
  }

  function slip(el, onClick) {
    el.innerHTML = Array.from({ length: 45 }, (_, i) => `<button type="button" data-n="${i + 1}">${i + 1}</button>`).join("");
    el.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (b) onClick(Number(b.dataset.n), b);
    });
  }

  document.querySelectorAll("[data-balls]").forEach((el) => {
    el.innerHTML = balls(el.dataset.balls.split(",").map(Number), Number(el.dataset.bonus));
  });

  // ---------------------------------------------------------------- 01 추천
  const HINTS = {
    unpopular: "당첨됐을 때 나눠 갖는 사람이 적은 조합을 고릅니다. 연속번호 2쌍 이상, 용지 같은 줄·칸 3개 이상처럼 눈에 띄는 무늬는 뺍니다. 게임끼리 번호가 겹치지 않습니다.",
    spread: "게임끼리 번호가 겹치지 않게 뽑습니다. 여러 게임을 살 때 한 번이라도 당첨될 확률이 조금 올라갑니다.",
    random: "자동 구매와 같은 방식입니다.",
  };
  const getGames = seg("games");
  const getMethod = seg("method", (v) => ($("#method-hint").textContent = HINTS[v]));
  $("#method-hint").textContent = HINTS.unpopular;

  const state = new Map(); // n -> "fixed" | "excl"
  const pickSlip = $("#pick-slip");
  function renderPickState() {
    pickSlip.querySelectorAll("button").forEach((b) => {
      const s = state.get(Number(b.dataset.n));
      b.className = s || "";
    });
    const list = (k) => [...state].filter(([, v]) => v === k).map(([n]) => n).sort((a, b) => a - b);
    $("#fixed-list").textContent = list("fixed").join(", ") || "없음";
    $("#excl-list").textContent = list("excl").join(", ") || "없음";
  }
  slip(pickSlip, (n) => {
    const cur = state.get(n);
    const fixedCount = [...state.values()].filter((v) => v === "fixed").length;
    if (!cur) {
      if (fixedCount >= 5) state.set(n, "excl");
      else state.set(n, "fixed");
    } else if (cur === "fixed") state.set(n, "excl");
    else state.delete(n);
    renderPickState();
  });
  $("#slip-reset").addEventListener("click", () => { state.clear(); renderPickState(); });

  $("#pick-go").addEventListener("click", async () => {
    const out = $("#pick-out");
    const fixed = [...state].filter(([, v]) => v === "fixed").map(([n]) => n);
    const exclude = [...state].filter(([, v]) => v === "excl").map(([n]) => n);
    try {
      const data = await api("/api/recommend", { games: Number(getGames()), method: getMethod(), fixed, exclude });
      out.innerHTML = data.games.map((g, i) => `
        <div class="game">
          <span class="tag-l">${"ABCDE"[i]}</span>
          <div class="balls">${balls(g.numbers)}</div>
          <span class="share">예상 공동 당첨자 <b class="${g.share_pct > 100 ? "high" : ""}">${g.share_pct}%</b>
            <button class="link" data-check="${g.numbers.join(",")}">분석</button></span>
        </div>`).join("");
    } catch (e) {
      out.innerHTML = `<p class="err">${esc(e.message)}</p>`;
    }
  });
  $("#pick-out").addEventListener("click", (e) => {
    const b = e.target.closest("[data-check]");
    if (!b) return;
    setCheck(b.dataset.check.split(",").map(Number));
    $("#check").scrollIntoView();
    runCheck();
  });

  // ---------------------------------------------------------------- 02 내 번호
  const picked = new Set();
  const checkSlip = $("#check-slip");
  function renderCheck() {
    checkSlip.querySelectorAll("button").forEach((b) => b.classList.toggle("sel", picked.has(Number(b.dataset.n))));
    $("#check-list").textContent = [...picked].sort((a, b) => a - b).join(", ") || "없음";
    $("#check-go").disabled = picked.size !== 6;
  }
  function setCheck(nums) { picked.clear(); nums.forEach((n) => picked.add(n)); renderCheck(); }
  slip(checkSlip, (n) => {
    if (picked.has(n)) picked.delete(n);
    else if (picked.size < 6) picked.add(n);
    renderCheck();
  });
  $("#check-reset").addEventListener("click", () => { picked.clear(); renderCheck(); $("#check-out").innerHTML = ""; });

  async function runCheck() {
    const out = $("#check-out");
    try {
      const d = await api("/api/analyze", { numbers: [...picked] });
      const net = d.total - d.spent;
      const rows = d.summary.map((s) => `<tr><td>${s.rank}등</td><td class="num">${fmt(s.count)}회</td><td class="num">${won(s.amount)}</td></tr>`).join("");
      const wins = d.wins.length
        ? `<h3>4등 이상 당첨된 회차</h3><div class="table-wrap"><table class="tbl"><thead><tr><th>회차</th><th>등수</th><th>당첨번호</th></tr></thead><tbody>${
            d.wins.map((w) => `<tr><td class="num"><button class="link" data-draw="${w.round}">${w.round}회</button></td><td>${w.rank}등</td><td><div class="balls">${balls(w.numbers, w.rank === 2 ? w.bonus : null, w.rank === 2 ? [...w.matched, w.bonus] : w.matched)}</div></td></tr>`).join("")
          }</tbody></table></div>`
        : "";
      out.innerHTML = `
        <div class="stats">
          <div class="stat"><span>예상 공동 당첨자 (평균 대비)</span><b>${d.share_pct}%</b></div>
          <div class="stat"><span>이 조합보다 인기 많은 조합</span><b>${d.less_popular_than}%</b></div>
          <div class="stat"><span>${fmt(d.rounds)}회 구매액</span><b>${money(d.spent)}</b></div>
          <div class="stat"><span>당첨금 합계</span><b class="${net >= 0 ? "pos" : "neg"}">${money(d.total)}</b></div>
        </div>
        <p class="hint">번호별 인기 순위(1=가장 많이 고름): ${d.numbers.map((n, i) => `${n}번 ${d.pop_ranks[i]}위`).join(" · ")}</p>
        <div class="table-wrap"><table class="tbl"><thead><tr><th>등수</th><th class="num">당첨</th><th class="num">당첨금(세전)</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${wins}
        <p class="note">1~3등은 해당 회차 1게임당 당첨금, 4등 5만원, 5등 5천원으로 계산했습니다. 최고 ${d.best_match}개 일치.</p>`;
    } catch (e) {
      out.innerHTML = `<p class="err">${esc(e.message)}</p>`;
    }
  }
  $("#check-go").addEventListener("click", runCheck);
  $("#check-out").addEventListener("click", (e) => {
    const b = e.target.closest("[data-draw]");
    if (b) { loadDraw(Number(b.dataset.draw)); $("#draw").scrollIntoView(); }
  });

  // ---------------------------------------------------------------- 03 번호별 통계
  const METRIC = {
    count: { label: (s) => `${s.count}회`, val: (s) => s.count, hint: (L) => `1~${L}회 본번호 출현 횟수. 회차당 기대값은 ${(L * 6 / 45).toFixed(1)}회입니다.` },
    gap: { label: (s) => `${s.gap}회`, val: (s) => s.gap, hint: () => "마지막으로 나온 뒤 지난 회차 수. 오래 안 나왔다고 다음에 나올 확률이 높아지지는 않습니다." },
    recent52: { label: (s) => `${s.recent52}회`, val: (s) => s.recent52, hint: () => "최근 52회(약 1년) 출현 횟수. 기대값은 6.9회입니다." },
    pop: { label: (s) => `${s.pop_rank}위`, val: (s) => s.pop, hint: () => "사람들이 이 번호를 얼마나 많이 고르는지. 진할수록 많이 고르는 번호입니다(지난 회차 당첨자 수로 추정)." },
  };
  let numStats = [];
  let metric = "count";
  function renderHeat() {
    const m = METRIC[metric];
    const vals = numStats.map(m.val);
    const lo = Math.min(...vals), hi = Math.max(...vals);
    $("#heat").innerHTML = numStats.map((s) => {
      const h = hi === lo ? 0.5 : (m.val(s) - lo) / (hi - lo);
      return `<button class="cell ${h > 0.62 ? "dark" : ""}" style="--h:${h.toFixed(3)}" data-n="${s.n}"><span class="n">${s.n}</span><span class="v">${m.label(s)}</span></button>`;
    }).join("");
    $("#metric-hint").textContent = m.hint(window.LATEST);
  }
  seg("metric", (v) => { metric = v; renderHeat(); });
  $("#heat").addEventListener("click", (e) => {
    const c = e.target.closest(".cell");
    if (!c) return;
    const s = numStats[Number(c.dataset.n) - 1];
    $("#heat-detail").textContent = `${s.n}번: 출현 ${s.count}회 · 보너스 ${s.bonus}회 · 최근 52회 ${s.recent52}회 · 마지막 ${s.last}회(${s.gap}회 전) · 인기 ${s.pop_rank}위`;
  });
  api("/api/numbers").then((d) => { numStats = d.numbers; renderHeat(); });

  // ---------------------------------------------------------------- 04 회차 조회
  const drawNo = $("#draw-no");
  async function loadDraw(n) {
    n = Math.max(1, Math.min(window.LATEST, n));
    drawNo.value = n;
    const out = $("#draw-out");
    try {
      const d = await api(`/api/draw/${n}`);
      const rk = d.ranks.map((r) => `<tr><td>${r.rank}등</td><td class="num">${fmt(r.winners)}명</td><td class="num">${r.winners ? won(r.prize) : "-"}</td></tr>`).join("");
      const a = d.auto;
      const autoLine = a["자동"] != null ? `<p class="hint">1등 구매 방식: 자동 ${a["자동"]} · 수동 ${a["수동"]} · 반자동 ${a["반자동"]}</p>` : "";
      const st = d.stores.length
        ? `<h3>1등 판매점</h3><div class="table-wrap"><table class="tbl"><tbody>${d.stores.map((s) => `<tr><td>${esc(s.name)}</td><td class="addr">${esc(s.addr)}</td></tr>`).join("")}</tbody></table></div>`
        : "";
      out.innerHTML = `
        <p class="label hint">${d.round}회 · ${d.date}</p>
        <div class="balls">${balls(d.numbers, d.bonus)}</div>
        <p class="hint">이 번호 조합의 예상 공동 당첨자: 평균 대비 ${d.share_pct}%</p>
        <div class="table-wrap"><table class="tbl"><thead><tr><th>등수</th><th class="num">당첨자</th><th class="num">1인당 당첨금</th></tr></thead><tbody>${rk}</tbody></table></div>
        ${autoLine}${st}`;
    } catch (e) {
      out.innerHTML = `<p class="err">${esc(e.message)}</p>`;
    }
  }
  $("#draw-form").addEventListener("submit", (e) => { e.preventDefault(); loadDraw(Number(drawNo.value)); });
  $("#draw-prev").addEventListener("click", () => loadDraw(Number(drawNo.value) - 1));
  $("#draw-next").addEventListener("click", () => loadDraw(Number(drawNo.value) + 1));
  loadDraw(window.LATEST);

  // ---------------------------------------------------------------- 05 판매점
  let stores = [];
  let map = null;
  function renderStores() {
    const q = $("#store-q").value.trim();
    const online = $("#store-online").checked;
    let rank = 0;
    const rows = [];
    for (const s of stores) {
      if (!s.w1) break;
      if (s.online && !online) continue;
      rank++;
      if (q && !(s.addr.includes(q) || s.name.includes(q))) continue;
      rows.push(`<tr><td class="num">${rank}</td><td>${esc(s.name)}</td><td class="addr">${esc(s.addr)}</td><td class="num">${s.w1}</td><td class="num">${s.w2}</td></tr>`);
      if (rows.length >= 30) break;
    }
    $("#store-tbl tbody").innerHTML = rows.join("") || `<tr><td colspan="5" class="hint">검색 결과가 없습니다.</td></tr>`;
  }

  function initMap() {
    if (map || typeof L === "undefined") return;
    map = L.map("map", { preferCanvas: true, scrollWheelZoom: false }).setView([36.3, 127.8], 7);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(map);
    const pts = stores.filter((s) => s.w1 && !s.online && s.lat != null).reverse();
    for (const s of pts) {
      L.circleMarker([s.lat, s.lng], {
        radius: Math.min(1.5 + Math.sqrt(s.w1) * 2, 16),
        color: "#39ff7a", weight: 1, opacity: s.w1 > 1 ? 0.9 : 0.3,
        fillColor: "#39ff7a", fillOpacity: s.w1 > 2 ? 0.5 : s.w1 > 1 ? 0.3 : 0.1,
      }).bindPopup(`<b>${esc(s.name)}</b><br>${esc(s.addr)}<br>1등 ${s.w1}회 · 2등 ${s.w2}회`).addTo(map);
    }
  }

  ["input", "change"].forEach((ev) => {
    $("#store-q").addEventListener(ev, renderStores);
    $("#store-online").addEventListener(ev, renderStores);
  });
  api("/api/stores?limit=6000").then((d) => {
    stores = d.stores;
    renderStores();
    const io = new IntersectionObserver((ents) => {
      if (ents.some((x) => x.isIntersecting)) { initMap(); io.disconnect(); }
    }, { rootMargin: "300px" });
    io.observe($("#map"));
  });

  // ---------------------------------------------------------------- 06 시뮬레이션
  const NAMES = { unpopular: "덜 고르는 번호 위주", spread: "번호 안 겹치는 세트", random: "무작위(자동)" };
  const getSimGames = seg("sim-games");
  const getSimPeriod = seg("sim-period");
  $("#sim-go").addEventListener("click", async () => {
    const out = $("#sim-out");
    const btn = $("#sim-go");
    btn.disabled = true;
    out.innerHTML = `<p class="hint">계산 중...</p>`;
    try {
      const d = await api("/api/simulate", { games: Number(getSimGames()), period: Number(getSimPeriod()) });
      const ms = Object.entries(d.methods);
      const bestNet = Math.max(...ms.map(([, m]) => m.net));
      const rows = ms.map(([k, m]) => {
        const rate = (m.net / m.spent) * 100;
        const c = m.counts;
        return `<tr>
          <td>${NAMES[k]}</td>
          <td class="num">${money(m.gross)}</td>
          <td class="num ${m.net === bestNet ? "best" : ""}">${money(m.net)}</td>
          <td class="num">${rate.toFixed(1)}%</td>
          <td class="num">${m.any_win_weeks}%</td>
          <td class="num">${Math.round((c["2"] + c["3"]) * 100) / 100}</td>
          <td class="num">${c["4"]}</td>
          <td class="num">${c["5"]}</td>
          <td class="num">${m.share_pct}%</td>
        </tr>`;
      }).join("");
      const spent = ms[0][1].spent;
      out.innerHTML = `
        <div class="stats">
          <div class="stat"><span>기간</span><b>${d.from}~${d.to}회</b></div>
          <div class="stat"><span>구매액 (${fmt(d.weeks)}주 × ${d.games}게임)</span><b>${money(spent)}</b></div>
          <div class="stat"><span>이 기간 1등 확률</span><b>${(d.weeks * d.games / 8145060 * 100).toFixed(4)}%</b></div>
        </div>
        <div class="table-wrap"><table class="tbl">
          <thead><tr><th>방식</th><th class="num">당첨금(세전)</th><th class="num">실수령(세후)</th><th class="num">회수율</th><th class="num">5등 이상 당첨 주</th><th class="num">2·3등</th><th class="num">4등</th><th class="num">5등</th><th class="num">공동 당첨자</th></tr></thead>
          <tbody>${rows}</tbody>
        </table></div>
        <p class="hint">횟수는 20번 평균입니다. 공동 당첨자는 고른 조합의 평균 대비 값으로, 낮을수록 1~3등 당첨 시 나눠 갖는 사람이 적습니다.</p>`;
    } catch (e) {
      out.innerHTML = `<p class="err">${esc(e.message)}</p>`;
    } finally {
      btn.disabled = false;
    }
  });
})();
