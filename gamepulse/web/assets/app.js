/* GamePulse dashboard — zero dependencies */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const state = { data: null, tab: "overview", game: "cs2", newsGame: "ALL", newsCat: "ALL" };
const TABS = {
  overview: { kicker: "OVERVIEW", title: "今日观察", hint: "数据新鲜度、观察期状态与公告信号。" },
  games: { kicker: "GAMES", title: "游戏详情", hint: "逐款游戏的快照、月度背景、观察期状态与公告分类。" },
  method: { kicker: "METHOD", title: "公告与方法", hint: "公告分类、数据质量、指标口径与局限。" },
};
const CAT_COLORS = { 版本更新: "blue", 活动: "amber", 赛事: "green", 补偿: "red", 维护: "grey", 反作弊: "red", 其他: "grey" };
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const int = (v) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Math.round(Number(v)).toLocaleString("en-US"));
const num = (v, d = 1) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d));
const pct = (v, d = 1) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : `${Number(v) >= 0 ? "+" : ""}${Number(v).toFixed(d)}%`);
const catTag = (c, cls = "") => `<span class="tag ${cls || CAT_COLORS[c] || "grey"}">${esc(c)}</span>`;
const dateStr = (s) => (s ? String(s).slice(0, 10) : "—");

function switchTab(name, scroll = true) {
  if (!TABS[name]) return;
  state.tab = name;
  $$(".pane").forEach((p) => p.classList.toggle("active", p.id === `pane-${name}`));
  $$("[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $("#paneKicker").textContent = TABS[name].kicker;
  $("#paneTitle").textContent = TABS[name].title;
  $("#paneHint").textContent = TABS[name].hint;
  if (location.hash !== `#${name}`) history.replaceState(null, "", `#${name}`);
  if (scroll) $("#workspace").scrollIntoView({ behavior: "smooth", block: "start" });
}

function gameBySlug(slug) { return state.data.games.find((g) => g.slug === slug) || state.data.games[0]; }

/* ---------- hero & overview ---------- */
function renderHero() {
  const d = state.data, s = d.stats;
  $("#heroFoot").innerHTML = `<span><b>${s.games}</b> 款游戏</span><span><b>${int(s.official_snapshots)}</b> 条官方快照</span><span><b>${int(s.news_items)}</b> 条官方公告</span><span>最新快照 <b>${esc(s.latest_snapshot_date || "—")}</b></span>`;
  const decisionState = $("#decisionState");
  if (decisionState) {
    decisionState.innerHTML = s.games_observing > 0
      ? `截至 ${esc(s.latest_snapshot_date || "当前")}，<strong>${s.games_observing}/${s.games} 款仍在观察期</strong>，单款最多累计 ${int(s.tracked_days_max)} 天快照。`
      : `<strong>${s.games}/${s.games} 款已满 14 天观察门槛</strong>；趋势与事件观察已启用，但仍需结合采集时刻和口径解释。`;
  }
  const dmSnapshots = $("#dmSnapshots");
  const dmDays = $("#dmDays");
  const dmFreshness = $("#dmFreshness");
  if (dmSnapshots) dmSnapshots.textContent = int(s.official_snapshots);
  if (dmDays) dmDays.textContent = `${int(s.tracked_days_max)} / 14 天`;
  if (dmFreshness) dmFreshness.textContent = s.latest_snapshot_date ? `${s.latest_snapshot_date} · ${s.freshness_days === null ? "—" : s.freshness_days + " 天前"}` : "—";
  const cards = [
    [String(s.games), "", "跟踪游戏", "CS2 · Dota 2 · Apex · PUBG · Rust · Warframe"],
    [int(s.official_snapshots), "", "官方快照", `覆盖 ${s.games} 款游戏 · 最新 ${s.latest_snapshot_date || "—"}`],
    [int(s.news_items), "", "官方公告", "Valve 官方 Community Announcements"],
    [esc(s.latest_snapshot_date || "—"), "", "最新快照日期", `${s.freshness_days === null ? "—" : s.freshness_days + " 天前"}`],
    [`${s.games_observing}/${s.games}`, "", "仍在观察期", `累计 ${s.tracked_days_max} 天快照 · 满 14 天激活趋势判断`],
  ];
  $("#statStrip").innerHTML = cards.map(([v, u, k, c]) => `<div class="stat"><div class="num">${v}${u ? `<small>${u}</small>` : ""}</div><div class="cap">${k} · ${c}</div></div>`).join("");
}

function renderOverview() {
  const d = state.data;
  const games = [...d.games].sort((a, b) => (b.current_players || 0) - (a.current_players || 0));
  const rows = games.map((g) => {
    const obs = g.observation || {};
    const sigTotal = Object.values(g.signal_counts_30d || {}).reduce((a, b) => a + b, 0);
    const topCat = Object.entries(g.signal_counts_30d || {}).sort((a, b) => b[1] - a[1])[0];
    return `<tr class="clickable" data-game="${esc(g.slug)}">
      <td><b>${esc(g.short_name)}</b> <span class="small-note">${esc(g.name)}</span></td>
      <td><b>${int(g.current_players)}</b></td>
      <td>${obs.latest_change_pct == null ? "—" : pct(obs.latest_change_pct)}</td>
      <td>${obs.observing ? `<span class="tag amber">观察中 ${obs.days}/${obs.needed} 天</span>` : obs.anomaly ? '<span class="tag red">异常波动</span>' : '<span class="tag green">正常范围</span>'}</td>
      <td>${sigTotal}${topCat ? ` <span class="small-note">${esc(topCat[0])} ${topCat[1]}</span>` : ""}</td>
      <td>${g.ranking ? `#${g.ranking.rank}` : "未入榜"}</td>
    </tr>`;
  }).join("");
  $("#watchTable").innerHTML = `<div class="table-scroll"><table class="table"><thead><tr><th>游戏</th><th>当前在线</th><th>较上次快照*</th><th>观察期状态</th><th>30 天信号</th><th>官方周榜</th></tr></thead><tbody>${rows}</tbody></table></div><p class="small-note">当前在线为每天 08:15（北京时间）时间点快照，不是 DAU；观察期未满 14 天时只展示“观察中”，不做趋势结论。* 早期快照的采集时刻不完全一致（如 15:14 UTC vs 12:18 UTC），“较上次”仅展示差值，不作日环比。</p>`;
  $$("#watchTable tr[data-game]").forEach((tr) => tr.addEventListener("click", () => { state.game = tr.dataset.game; renderGameTabs(); renderGameDetail(); switchTab("games"); }));

  const s = d.stats;
  $("#freshness").innerHTML = `<div class="pill"><div class="v">${esc(s.latest_snapshot_date || "—")}</div><div class="k">最新快照 · ${s.freshness_days === null ? "—" : s.freshness_days + " 天前"}</div></div><div class="pill"><div class="v">${int(s.official_snapshots)}</div><div class="k">官方在线快照</div></div><div class="pill"><div class="v">${int(s.news_items)}</div><div class="k">官方公告</div></div><div class="pill warn"><div class="v">${s.games_observing}/${s.games}</div><div class="k">观察中 · 尚不做趋势判断</div></div>`;
  const agg = {};
  d.games.forEach((g) => Object.entries(g.signal_counts_30d || {}).forEach(([k, v]) => { agg[k] = (agg[k] || 0) + v; }));
  const order = ["版本更新", "活动", "赛事", "反作弊", "维护", "补偿", "其他"];
  const sigHtml = order.filter((k) => agg[k]).map((k) => `<div class="pill"><div class="v">${agg[k]}</div><div class="k">${esc(k)} · 最近 30 天</div></div>`).join("");
  $("#signalSummary").innerHTML = `<div class="small-note" style="margin-bottom:6px">最近 30 天官方公告分类（6 款游戏合计）</div><div class="pill-set">${sigHtml || '<span class="small-note">暂无最近 30 天公告</span>'}</div>`;
  $("#weeklyLink").innerHTML = `<a class="btn ghost" style="display:inline-block;padding:8px 14px;font-size:12px" href="weekly.md" target="_blank" rel="noopener">打开本周运营周报（Markdown）→</a>`;

  const actions = [
    ["信号 01 · 版本更新 / 补丁", "先看补丁内容，再核对 7 日均值与玩家反馈", "版本更新是内容与舆情的高峰：确认改动是否影响核心玩法/经济系统，记录更新后 48 小时的官方快照与社区讨论。", "游戏运营 / 内容运营", "7 日均值 · 更新帖互动 · 社区情绪"],
    ["信号 02 · 活动 / 赛季", "核对活动参与与回流，而不是只看当天在线", "活动上线可能在周末造成自然上涨；把官方在线与 SteamCharts 月度基线放在一起看，避免把周末效应当成活动效果。", "活动运营", "活动期日均在线 · 回流 · 付费/参与率"],
    ["信号 03 · 反作弊 / 维护", "先判断是计划内维护还是口碑事件", "维护会造成短暂下跌；反作弊封禁公告往往伴随玩家讨论。需要区分技术原因与舆情原因，再决定是否发声。", "社区运营 / 客服", "在线恢复时间 · 投诉量 · 舆情关键词"],
    ["规则 04 · 观察期 < 14 天", "只记录，不写“上升/下降趋势”结论", "累计不足 14 个快照时，7 日均值与基线都不可靠；看板只显示“观察中 X/14 天”，让每日 Actions 自然补齐数据。", "数据运营", "快照天数 · 数据新鲜度"],
  ];
  $("#actionCards").innerHTML = actions.map(([sig, title, body, owner, metric]) => `<div class="action"><div class="sig">${esc(sig)}</div><h4>${esc(title)}</h4><p>${esc(body)}</p><div class="meta"><span class="tag">${esc(owner)}</span><span class="tag amber">${esc(metric)}</span></div></div>`).join("");
}

/* ---------- games ---------- */
function lineSVG(points, opts) {
  // points: [{x: label, v: number, tip: string}]
  if (!points || points.length < 2) return "";
  const W = 620, H = 210, L = 50, R = 16, T = 14, B = 30;
  const vals = points.map((p) => Number(p.v));
  const vmin = Math.min(...vals), vmax = Math.max(...vals);
  const span = vmax - vmin || vmax || 1;
  const x = (i) => L + (points.length === 1 ? 0 : (i / (points.length - 1)) * (W - L - R));
  const y = (v) => T + (1 - (v - vmin) / span) * (H - T - B);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.label || "趋势")}">`;
  for (let i = 0; i <= 3; i++) {
    const val = vmin + (span * i) / 3;
    s += `<line x1="${L}" x2="${W - R}" y1="${y(val)}" y2="${y(val)}" class="grid-line"/><text x="${L - 7}" y="${y(val) + 3}" text-anchor="end" class="axis-text">${val >= 1e6 ? (val / 1e6).toFixed(1) + "M" : val >= 1000 ? Math.round(val / 1000) + "k" : Math.round(val)}</text>`;
  }
  s += `<polyline points="${points.map((p, i) => `${x(i).toFixed(1)},${y(p.v).toFixed(1)}`).join(" ")}" fill="none" stroke="${opts.color || "var(--blue)"}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>`;
  points.forEach((p, i) => { s += `<circle cx="${x(i)}" cy="${y(p.v)}" r="3" fill="${opts.color || "var(--blue)"}" stroke="#fff" stroke-width="1"><title>${esc(p.tip)}</title></circle>`; });
  [0, Math.floor((points.length - 1) / 2), points.length - 1].filter((v, i, a) => a.indexOf(v) === i).forEach((i) => { s += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" class="axis-text">${esc(points[i].x)}</text>`; });
  s += `<line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" class="axis-line"/></svg>`;
  return s;
}
function snapshotChart(g) {
  const h = g.snapshot_history || [];
  if (h.length < 2) return `<div class="empty-chart">累计 ${h.length} 天官方快照；≥2 天后显示逐日曲线。<br>观察期需累计 ${g.observation.needed} 天，当前 ${g.observation.observing ? `观察中 ${g.observation.days}/${g.observation.needed}` : "已就绪"}。</div>`;
  return lineSVG(h.map((s) => ({ x: dateStr(s.snapshot_date).slice(5), v: s.player_count, tip: `${s.snapshot_date} · ${int(s.player_count)} 人在线（时间点快照）` })), { label: "逐日官方快照", color: "var(--blue)" });
}
function monthlyChart(g) {
  const h = g.monthly_history || [];
  if (h.length < 2) return `<div class="empty-chart">暂无足够的 SteamCharts 月度历史。</div>`;
  const W = 620, H = 210, L = 50, R = 16, T = 14, B = 30;
  const vals = h.flatMap((m) => [Number(m.avg_players || 0), Number(m.peak_players || 0)]);
  const vmax = Math.max(...vals) * 1.08 || 1;
  const x = (i) => L + (i / (h.length - 1)) * (W - L - R);
  const y = (v) => T + (1 - v / vmax) * (H - T - B);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="月度均值与峰值">`;
  for (let i = 0; i <= 3; i++) { const val = (vmax * i) / 3; s += `<line x1="${L}" x2="${W - R}" y1="${y(val)}" y2="${y(val)}" class="grid-line"/><text x="${L - 7}" y="${y(val) + 3}" text-anchor="end" class="axis-text">${val >= 1e6 ? (val / 1e6).toFixed(1) + "M" : Math.round(val / 1000) + "k"}</text>`; }
  [["avg_players", "var(--azure)"], ["peak_players", "var(--amber)"]].forEach(([field, color]) => {
    s += `<polyline points="${h.map((m, i) => `${x(i).toFixed(1)},${y(Number(m[field] || 0)).toFixed(1)}`).join(" ")}" fill="none" stroke="${color}" stroke-width="2.2" stroke-linejoin="round"/>`;
    h.forEach((m, i) => { s += `<circle cx="${x(i)}" cy="${y(Number(m[field] || 0))}" r="2.6" fill="${color}"><title>${esc(m.period_date || m.period)} · ${field === "avg_players" ? "月均" : "月峰值"} ${int(m[field])}</title></circle>`; });
  });
  [0, Math.floor((h.length - 1) / 2), h.length - 1].filter((v, i, a) => a.indexOf(v) === i).forEach((i) => { s += `<text x="${x(i)}" y="${H - 8}" text-anchor="middle" class="axis-text">${esc(String(h[i].period_date || h[i].period).slice(0, 7))}</text>`; });
  s += `<line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" class="axis-line"/></svg><div class="small-note"><span class="tag" style="background:rgba(42,143,163,.12);color:var(--azure)">蓝 = 月均</span> <span class="tag amber">琥珀 = 月峰值</span> · SteamCharts 第三方历史背景</div>`;
  return s;
}
function renderGameTabs() {
  $("#gameTabs").innerHTML = state.data.games.map((g) => `<button class="game-tab ${g.slug === state.game ? "active" : ""}" data-game="${esc(g.slug)}">${esc(g.short_name)}</button>`).join("");
  $$("#gameTabs .game-tab").forEach((b) => b.addEventListener("click", () => { state.game = b.dataset.game; renderGameTabs(); renderGameDetail(); }));
}
function newsList(items, limit = 8) {
  if (!items || !items.length) return `<div class="empty-chart">最近没有抓取到官方公告。</div>`;
  return `<ul class="news-list">${items.slice(0, limit).map((n) => `<li><div class="meta"><span>${dateStr(n.published_at)}</span>${catTag(n.category)}${(n.tags || []).filter((t) => t !== n.category).map((t) => `<span class="tag grey">${esc(t)}</span>`).join("")}</div><a href="${esc(n.url || "#")}" target="_blank" rel="noopener">${esc(n.title)}</a>${n.summary ? `<div class="sum">${esc(n.summary)}</div>` : ""}</li>`).join("")}</ul>`;
}
function renderGameDetail() {
  const g = gameBySlug(state.game), obs = g.observation, snapshot = g.snapshot || {}, l30 = g.last_30_days || {};
  const sig = Object.entries(g.signal_counts_30d || {}).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<div class="pill"><div class="v">${v}</div><div class="k">${esc(k)} · 30 天</div></div>`).join("");
  const es = g.event_study || { ready: false, note: "", events: [] };
  const eventHtml = es.ready && es.events.length
    ? `<div class="table-scroll"><table class="table"><thead><tr><th>公告</th><th>日期</th><th>分类</th><th>前 3 日均值</th><th>后 3 日均值</th><th>变化</th></tr></thead><tbody>${es.events.map((e) => `<tr><td>${esc((e.title || "").slice(0, 42))}</td><td>${e.date}</td><td>${catTag(e.category)}</td><td>${int(e.pre_mean)}</td><td>${int(e.post_mean)}</td><td>${pct(e.pct_change)}</td></tr>`).join("")}</tbody></table></div><p class="small-note">${esc(es.note)}</p>`
    : `<p class="small-note" style="margin:0">${esc(es.note || "观察期未满，暂无事件前后对比。")}</p>`;
  $("#gameDetail").innerHTML = `
    <div class="card">
      <div class="game-head"><div><h3>${esc(g.name)}</h3><div class="en">Steam App ID ${g.app_id} · ${esc(g.slug)}</div></div><span class="tag ${g.ranking ? "green" : "grey"}">${esc(g.ranking_text)}</span></div>
      <div class="kpi-grid">
        <div class="kpi"><div class="k">官方当前在线</div><div class="v">${int(g.current_players)}</div><div class="d">${esc(snapshot.snapshot_date || "尚无快照")} · 时间点</div></div>
        <div class="kpi"><div class="k">较上次快照*</div><div class="v">${obs.latest_change_pct == null ? "—" : pct(obs.latest_change_pct)}</div><div class="d">采样时点可能不同，仅作记录</div></div>
        <div class="kpi"><div class="k">近 30 日均值</div><div class="v">${int(l30.avg_players)}</div><div class="d">SteamCharts · 第三方</div></div>
        <div class="kpi"><div class="k">近 30 日峰值</div><div class="v">${int(l30.peak_players)}</div><div class="d">SteamCharts</div></div>
        <div class="kpi"><div class="k">周榜内峰值</div><div class="v">${int(g.ranking ? g.ranking.peak_in_game : null)}</div><div class="d">${g.ranking ? `官方周榜 #${g.ranking.rank}` : "未进入官方周榜"}</div></div>
      </div>
      <div class="charts-two">
        <div class="chart-box"><h4>逐日官方快照</h4><div class="sub">GetNumberOfCurrentPlayers · 每日 08:15（北京时间）</div>${snapshotChart(g)}</div>
        <div class="chart-box"><h4>SteamCharts 月度背景（近 12 个月）</h4><div class="sub">月均 / 月峰值 · 第三方历史数据</div>${monthlyChart(g)}</div>
      </div>
      <div class="obs-box"><h4>观察期状态 · ${obs.observing ? `观察中 ${obs.days}/${obs.needed} 天` : (obs.anomaly ? "异常波动" : "正常范围")}</h4><p>${esc(obs.status_text)}${obs.observing ? `。累计满 ${obs.needed} 天后，自动比较最近 7 日均值与此前最多 28 天基线（|z|≥2 标记异常）。` : `。7 日均值 ${int(obs.avg_7d)}，基线 ${int(obs.baseline)}（${obs.baseline_n} 天），z = ${num(obs.z, 2)}。`}</p></div>
      <div class="obs-box"><h4>公告前后初筛 · ${es.ready ? "已启用" : "观察中"}</h4>${eventHtml}</div>
      <div class="card-title" style="margin:6px 0 8px"><h3 style="font-size:16px">最近 30 天公告信号</h3><span class="sub">关键词分类</span></div>
      <div class="pill-set" style="margin-bottom:12px">${sig || '<span class="small-note">暂无最近 30 天公告信号</span>'}</div>
      <div class="card-title" style="margin:6px 0 4px"><h3 style="font-size:16px">最近官方公告</h3><span class="sub">标题 → 原文链接 · 分类规则见“公告与方法”</span></div>
      ${newsList(g.news, 8)}
      <p class="small-note" style="margin:10px 0 0">注：当前在线是每天 08:15 的单点快照，不能当作 DAU；SteamCharts 仅作历史背景；公告分类为关键词规则，可能有误判。</p>
    </div>`;
  renderCompareTable();
}
function renderCompareTable() {
  const rows = state.data.games.map((g) => {
    const obs = g.observation || {};
    return `<tr class="clickable" data-game="${esc(g.slug)}"><td><b>${esc(g.short_name)}</b></td><td>${int(g.current_players)}</td><td>${obs.latest_change_pct == null ? "—" : pct(obs.latest_change_pct)}</td><td>${int(g.last_30_days ? g.last_30_days.avg_players : null)}</td><td>${g.ranking ? `#${g.ranking.rank}` : "—"}</td><td>${obs.observing ? `观察中 ${obs.days}/${obs.needed}` : `${obs.days} 天 · ${obs.anomaly ? "异常" : "正常"}`}</td><td>${Object.values(g.signal_counts_30d || {}).reduce((a, b) => a + b, 0)}</td></tr>`;
  }).join("");
  $("#compareTable").innerHTML = `<div class="table-scroll"><table class="table"><thead><tr><th>游戏</th><th>当前在线</th><th>较上次</th><th>近 30 日均值</th><th>周榜</th><th>观察期</th><th>30 天信号</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  $$("#compareTable tr[data-game]").forEach((tr) => tr.addEventListener("click", () => { state.game = tr.dataset.game; renderGameTabs(); renderGameDetail(); window.scrollTo({ top: $("#gameTabs").getBoundingClientRect().top + window.scrollY - 90, behavior: "smooth" }); }));
}

/* ---------- method & news explorer ---------- */
function renderMethod() {
  const d = state.data;
  const checks = (d.data_quality || []).map((c) => `<tr><td>${esc(c.item)}</td><td>${esc(c.value)}</td><td>${esc(c.expect || "")}</td><td class="${c.ok ? "ok" : "bad"}">${c.ok ? "PASS" : "FAIL"}</td></tr>`).join("");
  $("#dqCard").innerHTML = `<div class="table-scroll"><table class="dq-table"><thead><tr><th>检查项</th><th>当前值</th><th>期望</th><th>结果</th></tr></thead><tbody>${checks}</tbody></table></div>`;
  $("#dictCard").innerHTML = (d.data_dictionary || []).map((r) => `<div class="dict-row"><b>${esc(r.field)}</b><span>${esc(r.meaning)}</span></div>`).join("");
  const gameSel = $("#newsGame"), catSel = $("#newsCat");
  gameSel.innerHTML = `<option value="ALL">全部游戏</option>` + d.games.map((g) => `<option value="${esc(g.slug)}">${esc(g.short_name)}</option>`).join("");
  const cats = ["ALL"].concat(Array.from(new Set(d.games.flatMap((g) => (g.news || []).map((n) => n.category)))));
  catSel.innerHTML = cats.map((c) => `<option value="${esc(c)}">${c === "ALL" ? "全部分类" : esc(c)}</option>`).join("");
  gameSel.value = state.newsGame; catSel.value = state.newsCat;
  gameSel.addEventListener("change", (e) => { state.newsGame = e.target.value; renderNewsExplorer(); });
  catSel.addEventListener("change", (e) => { state.newsCat = e.target.value; renderNewsExplorer(); });
  renderNewsExplorer();
  $("#limitsCard").innerHTML = `<ul class="limit-list"><li><b>数据来源：</b>${d.sources.map(esc).join("；")}。</li>${d.limitations.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><p class="small-note" style="margin:10px 0 0">完整文字版：<a href="report.md" target="_blank" style="text-decoration:underline">report.md</a> · 本周周报：<a href="weekly.md" target="_blank" style="text-decoration:underline">weekly.md</a> · 仓库：<a href="https://github.com/qq3505671095-coder/gamepulse" target="_blank" rel="noopener" style="text-decoration:underline">GitHub</a></p>`;
}
function renderNewsExplorer() {
  const d = state.data;
  const all = [];
  d.games.forEach((g) => (g.news || []).forEach((n) => all.push({ ...n, game: g.short_name, slug: g.slug })));
  let list = all.filter((n) => (state.newsGame === "ALL" || n.slug === state.newsGame) && (state.newsCat === "ALL" || n.category === state.newsCat));
  list.sort((a, b) => String(b.published_at || "").localeCompare(String(a.published_at || "")));
  $("#newsCount").textContent = `共 ${list.length} 条 · 显示最近 ${Math.min(50, list.length)} 条`;
  const items = list.slice(0, 50).map((n) => `<li><div class="meta"><span class="tag">${esc(n.game)}</span>${catTag(n.category)}<span>${dateStr(n.published_at)}</span></div><a href="${esc(n.url || "#")}" target="_blank" rel="noopener">${esc(n.title)}</a></li>`).join("");
  $("#newsExplorer").innerHTML = items ? `<ul class="news-list">${items}</ul>` : `<div class="empty-chart">该筛选下暂无公告。</div>`;
}

async function init() {
  try {
    const data = await fetch("data.json", { cache: "no-store" }).then((r) => { if (!r.ok) throw new Error(`data.json: ${r.status}`); return r.json(); });
    state.data = data;
  } catch (err) {
    $("#workspace").innerHTML = `<div class="card"><h3>数据加载失败</h3><p class="small-note">请通过 HTTP 服务器打开本页。错误：${esc(err.message)}</p></div>`;
    return;
  }
  renderHero(); renderOverview(); renderGameTabs(); renderGameDetail(); renderMethod();
  $$("[data-tab]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
  $$("[data-goto]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.goto)));
  const hash = location.hash.replace("#", "");
  if (TABS[hash] && hash !== "overview") switchTab(hash, false);
}
init();
