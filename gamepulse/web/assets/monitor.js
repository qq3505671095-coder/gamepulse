(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const state = {
    data: null,
    view: "monitor",
    selectedGame: "cs2",
    archiveGame: "cs2",
    newsGame: "all",
    newsCategory: "all",
    newsQuery: "",
    newsLimit: 40,
  };

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[char]));
  const int = (value) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Math.round(Number(value)).toLocaleString("en-US");
  };
  const num = (value, digits = 2) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Number(value).toFixed(digits);
  };
  const pct = (value, digits = 1) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return `${Number(value).toFixed(digits)}%`;
  };
  const signedPct = (value, digits = 1) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    const n = Number(value);
    return `${n > 0 ? "+" : ""}${n.toFixed(digits)}%`;
  };
  const dateShort = (value) => String(value || "").slice(5, 10);
  const dateTime = (value) => String(value || "").replace("T", " ").slice(0, 16);
  const cleanText = (value) =>
    String(value || "")
      .replace(/\{STEAM_CLAN_LOC_IMAGE\}\/[0-9a-f]+/gi, "")
      .replace(/\s+/g, " ")
      .trim();
  const debounce = (fn, delay = 120) => {
    let timer = null;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), delay);
    };
  };
  const gameBySlug = (slug) => state.data?.games.find((game) => game.slug === slug) || state.data?.games[0];
  const categoryClass = (category) =>
    ["版本更新", "维护", "补偿"].includes(category) ? "update" : category === "活动" || category === "赛事" ? "event" : category === "反作弊" ? "anti" : "";

  async function loadData() {
    const response = await fetch("data.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`data.json: ${response.status}`);
    return response.json();
  }

  function sparkline(history) {
    const points = (history || []).map((row) => Number(row.player_count));
    if (points.length < 2) return "";
    const min = Math.min(...points);
    const max = Math.max(...points);
    const W = 120;
    const H = 24;
    const x = (index) => 2 + (index / (points.length - 1)) * (W - 4);
    const y = (value) => H - 3 - ((value - min) / Math.max(1, max - min)) * (H - 6);
    return `<svg class="sparkline" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path d="${points.map((value, index) => `${index ? "L" : "M"} ${x(index).toFixed(1)} ${y(value).toFixed(1)}`).join(" ")}"/></svg>`;
  }

  function snapshotChart(game) {
    const history = (game.snapshot_history || []).slice().sort((a, b) => a.snapshot_date.localeCompare(b.snapshot_date));
    if (!history.length) return "";
    const W = 720;
    const H = 260;
    const L = 62;
    const R = 22;
    const T = 22;
    const B = 43;
    const values = history.map((row) => Number(row.player_count));
    const min = Math.min(...values) * 0.94;
    const max = Math.max(...values) * 1.04;
    const x = (index) => L + (history.length === 1 ? 0 : (index / (history.length - 1)) * (W - L - R));
    const y = (value) => T + (1 - (value - min) / Math.max(1, max - min)) * (H - T - B);
    let svg = `<svg viewBox="0 0 ${W} ${H}" class="snapshot-svg" role="img" aria-label="${esc(game.short_name)} 采集轨迹">`;
    for (let i = 0; i <= 4; i++) {
      const value = min + ((max - min) * i) / 4;
      svg += `<line x1="${L}" x2="${W - R}" y1="${y(value)}" y2="${y(value)}" class="grid-line"/><text x="${L - 8}" y="${y(value) + 3}" text-anchor="end" class="axis-text">${int(value)}</text>`;
    }
    const points = history.map((row, index) => `${index ? "L" : "M"} ${x(index).toFixed(1)} ${y(row.player_count).toFixed(1)}`).join(" ");
    svg += `<path d="${points}" fill="none" stroke="#2b7780" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>`;
    history.forEach((row, index) => {
      const tipHtml = `<b>${esc(game.short_name)}</b> · ${esc(row.snapshot_date)}<br>${int(row.player_count)} 当前在线<br>采集：${esc(dateTime(row.captured_at))}`;
      svg += `<circle cx="${x(index)}" cy="${y(row.player_count)}" r="4.5" fill="#2b7780" stroke="#fff" stroke-width="1.5" data-tip="${esc(tipHtml)}"/>`;
      svg += `<text x="${x(index)}" y="${H - B + 17}" text-anchor="middle" class="axis-text">${esc(dateShort(row.snapshot_date))}</text>`;
      svg += `<text x="${x(index)}" y="${y(row.player_count) - 10}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#18252e">${int(row.player_count)}</text>`;
    });
    svg += `<line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" class="axis-line"/><line x1="${L}" x2="${L}" y1="${T}" y2="${H - B}" class="axis-line"/>`;
    svg += `<text x="${(L + W - R) / 2}" y="${H - 5}" text-anchor="middle" class="axis-title">采集日期（只展示记录，不推断趋势）</text>`;
    svg += `<text x="14" y="${(T + H - B) / 2}" text-anchor="middle" class="axis-title" transform="rotate(-90 14 ${(T + H - B) / 2})">时间点在线人数</text></svg>`;
    return svg;
  }

  function monthlyChart(game) {
    const history = (game.monthly_history || []).slice().sort((a, b) => a.period_date.localeCompare(b.period_date));
    if (!history.length) return "";
    const W = 720;
    const H = 280;
    const L = 58;
    const R = 22;
    const T = 20;
    const B = 42;
    const values = history.map((row) => Number(row.avg_players));
    const min = Math.min(...values) * 0.88;
    const max = Math.max(...values) * 1.06;
    const x = (index) => L + (index / Math.max(1, history.length - 1)) * (W - L - R);
    const y = (value) => T + (1 - (value - min) / Math.max(1, max - min)) * (H - T - B);
    let svg = `<svg viewBox="0 0 ${W} ${H}" class="monthly-svg" role="img" aria-label="${esc(game.short_name)} 月度历史">`;
    for (let i = 0; i <= 4; i++) {
      const value = min + ((max - min) * i) / 4;
      svg += `<line x1="${L}" x2="${W - R}" y1="${y(value)}" y2="${y(value)}" class="grid-line"/><text x="${L - 8}" y="${y(value) + 3}" text-anchor="end" class="axis-text">${int(value)}</text>`;
    }
    const points = history.map((row, index) => `${index ? "L" : "M"} ${x(index).toFixed(1)} ${y(row.avg_players).toFixed(1)}`).join(" ");
    svg += `<path d="${points}" fill="none" stroke="#c08a2d" stroke-width="2.3" stroke-linejoin="round" stroke-linecap="round"/>`;
    history.forEach((row, index) => {
      const tipHtml = `<b>${esc(row.period)}</b><br>均值 ${int(row.avg_players)} · 峰值 ${int(row.peak_players)}<br>SteamCharts 近 30 日 ${esc(row.pct_gain)}`;
      svg += `<circle cx="${x(index)}" cy="${y(row.avg_players)}" r="3.6" fill="#c08a2d" stroke="#fff" stroke-width="1.2" data-tip="${esc(tipHtml)}"/>`;
      if (index % 2 === 0 || index === history.length - 1) {
        svg += `<text x="${x(index)}" y="${H - B + 16}" text-anchor="middle" class="axis-text">${esc(row.period.slice(0, 3))}</text>`;
      }
    });
    svg += `<line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" class="axis-line"/><line x1="${L}" x2="${L}" y1="${T}" y2="${H - B}" class="axis-line"/>`;
    svg += `<text x="${(L + W - R) / 2}" y="${H - 5}" text-anchor="middle" class="axis-title">SteamCharts 月度均值（第三方背景）</text></svg>`;
    return svg;
  }

  function renderMonitor() {
    const data = state.data;
    const stats = data.stats;
    $("#freshnessChip").textContent = `最新快照 ${stats.latest_snapshot_date} · ${stats.freshness_days} 天前`;
    $("#generatedAt").textContent = `生成于 ${dateTime(data.generated_at).slice(0, 10)}`;
    $("#navStatus").textContent = `${stats.games} 款游戏 · ${stats.games_observing}/${stats.games} 正在观察`;
    $("#monitorStrip").innerHTML = `
      <div class="monitor-cell"><b>${stats.games}</b><span>跟踪游戏</span><small>Steam 官方 API</small></div>
      <div class="monitor-cell"><b>${stats.official_snapshots}</b><span>官方时间点快照</span><small>${stats.tracked_days_max} 天最多累计</small></div>
      <div class="monitor-cell"><b>${stats.news_items}</b><span>官方公告缓存</span><small>公告分类采用关键词规则</small></div>
      <div class="monitor-cell"><b>${stats.games_observing}/${stats.games}</b><span>仍在观察期</span><small>满 14 天才启用趋势规则</small></div>`;
    const selected = gameBySlug(state.selectedGame);
    $("#gameStrip").innerHTML = data.games
      .map((game) => {
        const active = game.slug === selected.slug;
        const progress = Math.min(100, (Number(game.observation.days) / Number(game.observation.needed)) * 100);
        return `<button type="button" class="game-tile ${active ? "selected" : ""}" data-game-slug="${esc(game.slug)}">
          <span class="g-name"><strong>${esc(game.short_name)}</strong><span>${game.app_id}</span></span>
          <span class="g-players">${int(game.current_players)}</span>
          <span class="g-sub">${esc(game.observation.status_text)} · ${game.snapshot_history.length} 条快照</span>
          ${sparkline(game.snapshot_history)}
          <span class="g-progress"><i style="width:${progress}%"></i></span>
        </button>`;
      })
      .join("");
    $("#gameCurrent").innerHTML = `
      <div class="game-current-top">
        <div><h2>${esc(selected.name)}</h2><div class="app-id">App ID ${selected.app_id} · ${esc(selected.snapshot.snapshot_date)} · ${esc(dateTime(selected.snapshot.captured_at))}</div></div>
        <div class="current-number"><b>${int(selected.current_players)}</b><span>当前时间点在线 · 非 DAU</span></div>
      </div>
      <div class="current-grid">
        <div class="current-cell"><b>${signedPct(selected.observation.latest_change_pct)}</b><span>较上次采集</span><small>采集时刻不同，不是日环比</small></div>
        <div class="current-cell"><b>${int(selected.last_30_days.avg_players)}</b><span>SteamCharts 30 日均值</span><small>当前偏离 ${signedPct(selected.current_vs_30d_pct)} · 方向性参考</small></div>
        <div class="current-cell"><b>${int(selected.latest_month.avg_players)}</b><span>最新完整月均值</span><small>${esc(selected.latest_month.period)} · ${esc(selected.latest_month.pct_gain)}</small></div>
        <div class="current-cell"><b>#${selected.ranking.rank}</b><span>官方周榜</span><small>${esc(selected.ranking_text)} · ${esc(selected.ranking.snapshot_date)}</small></div>
      </div>
      <div class="current-warning">当前在线是 Valve API 在一个时间点的观测，不是日活。SteamCharts 30 日均值与官方快照采样时点不同，只作方向性背景；较上次采集的差值也不能当作日环比。</div>`;
    const history = selected.snapshot_history || [];
    $("#snapshotNote").textContent = `${history.length} 条采集记录 · ${selected.observation.status_text}`;
    $("#snapshotChart").innerHTML = snapshotChart(selected);
    $("#snapshotNoteBody").textContent = `采集时刻：${history.map((row) => `${row.snapshot_date} ${dateTime(row.captured_at).slice(11)}`).join(" / ")}。不同日期的采集时刻并不一致；这里只展示采集记录，不输出涨跌、异常或趋势结论。`;
    const news = [...(selected.news || [])].sort((a, b) => String(b.published_at).localeCompare(String(a.published_at))).slice(0, 5);
    $("#gameNews").innerHTML = news.length
      ? news.map((item) => `<div class="news-compact-item"><time class="news-date">${esc(dateTime(item.published_at).slice(0, 10))}</time><div><a href="${esc(item.url)}" target="_blank" rel="noopener">${esc(item.title)}</a><small>${esc(item.author || "Steam")} · ${esc(item.feed_label || "")}</small></div><span class="cat-tag ${categoryClass(item.category)}">${esc(item.category)}</span></div>`).join("")
      : '<p class="panel-note">当前没有缓存公告。</p>';
    $("#observationCard").innerHTML = `
      <div class="panel-head"><h2>观察期</h2><span>${esc(selected.observation.status_text)}</span></div>
      <div class="panel-body">
        <div class="obs-head"><b>${selected.observation.days} / ${selected.observation.needed} 天</b><span class="status">${selected.observation.observing ? "观察中" : "已启用趋势规则"}</span></div>
        <div class="progress"><i style="width:${Math.min(100, (selected.observation.days / selected.observation.needed) * 100)}%"></i></div>
        <p class="obs-note">${selected.observation.ready ? "已满 14 天，可计算 7 日均值 vs 基线、z-score 与公告前后初筛；仍保留采样与因果边界。" : "未满 14 天：不计算 7 日均值、基线、z-score、异常波动或公告前后变化。"}</p>
        <div class="obs-rule"><span><b>当前门槛</b> ${data.observation_config.min_days} 个每日快照</span><span><b>趋势规则</b> 最近 ${data.observation_config.recent_days} 天 vs 此前最多 ${data.observation_config.baseline_days} 天</span><span><b>事件初筛</b> ${selected.event_study.ready ? "已启用" : esc(selected.event_study.note)}</span></div>
      </div>`;
    const signalEntries = Object.entries(selected.signal_counts_30d || {});
    $("#signalPanel").innerHTML = `
      <div class="panel-head"><h2>近 30 天公告信号</h2><span>${selected.update_news_30d} 条含版本更新关键词</span></div>
      <div class="panel-body">
        <div class="signal-chips">${signalEntries.length ? signalEntries.map(([category, count]) => `<span class="signal-chip ${count >= 4 ? "hot" : ""}"><span>${esc(category)}</span><b>${count}</b></span>`).join("") : '<span class="signal-chip"><span>暂无</span><b>0</b></span>'}</div>
        <p class="panel-note" style="padding:0">版本更新 / 活动 / 赛事 / 补偿 / 维护 / 反作弊 / 其他按标题优先的关键词规则分类，不是事件效应。</p>
        <button type="button" class="text-btn" data-open-news="${esc(selected.slug)}" style="margin-top:9px">查看该游戏全部公告 →</button>
      </div>`;
    $("#weeklySummary").innerHTML = `
      <p>本周记录 ${stats.official_snapshots} 条官方快照、${stats.news_items} 条公告；最新快照 ${stats.latest_snapshot_date}（${stats.freshness_days} 天前）。</p>
      <p>${stats.games_observing}/${stats.games} 款游戏仍在观察期，单款最多 ${stats.tracked_days_max} 天。当前没有启用趋势或公告效应判断。</p>
      <a href="weekly.md">打开本周 Markdown 简报 ↗</a>`;
  }

  function renderArchive() {
    const games = state.data.games;
    const selected = gameBySlug(state.archiveGame);
    $("#archiveTable").innerHTML = `
      <table class="data-table">
        <thead><tr><th>游戏</th><th class="num">App ID</th><th class="num">当前在线</th><th>观察期</th><th class="num">快照</th><th class="num">30 日均值</th><th class="num">最新月均值</th><th>官方周榜</th><th class="num">30 天公告</th></tr></thead>
        <tbody>${games
          .map((game) => `<tr data-archive-game="${esc(game.slug)}" class="${game.slug === selected.slug ? "selected" : ""}"><td><b>${esc(game.short_name)}</b><br><span class="app-id">${esc(game.name)}</span></td><td class="num">${game.app_id}</td><td class="num">${int(game.current_players)}</td><td><span class="status-pill ${game.observation.ready ? "ready" : ""}">${esc(game.observation.status_text)}</span></td><td class="num">${game.snapshot_history.length}</td><td class="num">${int(game.last_30_days.avg_players)}</td><td class="num">${int(game.latest_month.avg_players)}</td><td>${esc(game.ranking_text || "—")}</td><td class="num">${game.news.length}</td></tr>`)
          .join("")}</tbody>
      </table>`;
    $("#monthlyNote").textContent = `${selected.short_name} · ${selected.monthly_history.length} 个月 · 第三方背景`;
    $("#monthlyChart").innerHTML = monthlyChart(selected);
    $("#archiveSelected").textContent = `${selected.short_name} · App ${selected.app_id}`;
    const signals = Object.entries(selected.signal_counts_30d || {}).map(([category, count]) => `${category} ${count}`).join(" · ") || "暂无";
    $("#archiveDetail").innerHTML = `
      <div class="archive-detail-grid">
        <dl class="archive-kv"><dt>游戏</dt><dd>${esc(selected.name)}</dd></dl>
        <dl class="archive-kv"><dt>最新快照</dt><dd>${esc(selected.snapshot.snapshot_date)} · ${int(selected.current_players)}</dd></dl>
        <dl class="archive-kv"><dt>观察期</dt><dd>${esc(selected.observation.status_text)}</dd></dl>
        <dl class="archive-kv"><dt>30 日 SteamCharts 均值</dt><dd>${int(selected.last_30_days.avg_players)}（${esc(selected.last_30_days.pct_gain)}）</dd></dl>
        <dl class="archive-kv"><dt>最新完整月均值</dt><dd>${int(selected.latest_month.avg_players)}（${esc(selected.latest_month.period)}）</dd></dl>
        <dl class="archive-kv"><dt>官方周榜</dt><dd>${esc(selected.ranking_text || "—")}</dd></dl>
        <dl class="archive-kv"><dt>近 30 天公告信号</dt><dd>${esc(signals)}</dd></dl>
        <dl class="archive-kv"><dt>当前偏差</dt><dd>${signedPct(selected.current_vs_30d_pct)}（与 30 日均值，方向性参考）</dd></dl>
      </div>
      <a class="archive-link" href="#monitor" data-open-monitor="${esc(selected.slug)}">在今日监测中打开 →</a>`;
  }

  function populateNewsControls() {
    const data = state.data;
    const games = data.games;
    $("#newsGame").innerHTML = '<option value="all">全部游戏</option>' + games.map((game) => `<option value="${esc(game.slug)}">${esc(game.short_name)}</option>`).join("");
    const categories = Array.from(new Set(games.flatMap((game) => (game.news || []).map((item) => item.category)).filter(Boolean))).sort();
    $("#newsCategory").innerHTML = '<option value="all">全部分类</option>' + categories.map((category) => `<option value="${esc(category)}">${esc(category)}</option>`).join("");
    $("#newsGame").value = state.newsGame;
    $("#newsCategory").value = state.newsCategory;
    $("#newsSearch").value = state.newsQuery;
  }

  function allNews() {
    return state.data.games.flatMap((game) =>
      (game.news || []).map((item) => ({
        ...item,
        gameShort: game.short_name,
        gameSlug: game.slug,
        gameName: game.name,
      }))
    );
  }
  function filteredNews() {
    const query = state.newsQuery.trim().toLowerCase();
    return allNews()
      .filter((item) => {
        if (state.newsGame !== "all" && item.gameSlug !== state.newsGame) return false;
        if (state.newsCategory !== "all" && item.category !== state.newsCategory) return false;
        if (query && !`${item.title} ${item.summary || ""} ${item.author || ""} ${item.gameShort}`.toLowerCase().includes(query)) return false;
        return true;
      })
      .sort((a, b) => String(b.published_at).localeCompare(String(a.published_at)));
  }
  function renderNews() {
    $("#newsGame").value = state.newsGame;
    $("#newsCategory").value = state.newsCategory;
    const list = filteredNews();
    $("#newsCount").textContent = `${list.length} 条公告`;
    const shown = list.slice(0, state.newsLimit);
    $("#newsList").innerHTML = shown.length
      ? shown
          .map((item) => {
            const summary = cleanText(item.summary || "").slice(0, 260);
            return `<article class="news-item">
              <div class="news-item-top"><time>${esc(dateTime(item.published_at).slice(0, 10))}</time><span class="game-label">${esc(item.gameShort)}</span><span class="cat-tag ${categoryClass(item.category)}">${esc(item.category)}</span></div>
              <h2><a href="${esc(item.url)}" target="_blank" rel="noopener">${esc(item.title)}</a></h2>
              ${summary ? `<p>${esc(summary)}${cleanText(item.summary || "").length > 260 ? "…" : ""}</p>` : ""}
              <div class="author">${esc(item.author || "Steam")} · ${esc(item.feed_label || "Community Announcements")}</div>
            </article>`;
          })
          .join("")
      : '<div class="panel-body small-note">没有匹配的公告。</div>';
    $("#newsMore").hidden = list.length <= state.newsLimit;
    $("#newsMore").textContent = `加载更多（已显示 ${shown.length} / ${list.length}）`;
  }

  function renderRules() {
    const data = state.data;
    const quality = data.data_quality || [];
    const ok = quality.filter((item) => item.ok).length;
    $("#rulesContent").innerHTML = `
      <div class="page-heading"><div><h1>规则与数据</h1><p>观察期门槛、数据质量、字段口径与来源；当前样本不足时，页面拒绝输出趋势结论。</p></div></div>
      <div class="rules-grid">
        <section class="rule-card"><h2>数据质量 · ${ok} / ${quality.length} PASS</h2><div class="table-scroll"><table class="quality-table"><thead><tr><th>检查项</th><th>当前值</th><th>期望 / 备注</th><th>结果</th></tr></thead><tbody>${quality.map((item) => `<tr><td>${esc(item.item)}</td><td>${esc(item.value)}</td><td>${esc(item.expect)}</td><td class="${item.ok ? "quality-ok" : "quality-bad"}">${item.ok ? "PASS" : "FAIL"}</td></tr>`).join("")}</tbody></table></div></section>
        <section class="rule-card"><h2>观察与判断规则</h2><ul>
          <li>累计不足 ${data.observation_config.min_days} 个每日快照：只显示“观察中 X/14 天”，不输出趋势、异常或公告前后结论。</li>
          <li>满 14 天后：最近 ${data.observation_config.recent_days} 个快照均值 vs 此前最多 ${data.observation_config.baseline_days} 个快照基线；|z| ≥ 2 只作复查标记。</li>
          <li>事件初筛是公告前后各 3 个自然日快照均值比较，不是因果估计。</li>
          <li>当前在线不是 DAU；不同采样时刻的差值不是日环比；SteamCharts 只作第三方历史背景。</li>
        </ul></section>
        <section class="rule-card"><h2>字段口径</h2>${(data.data_dictionary || []).map((row) => `<div class="dictionary-row"><b>${esc(row.field)}</b><span>${esc(row.meaning)}</span></div>`).join("")}</section>
        <section class="rule-card"><h2>来源与限制</h2><ul>${(data.sources || []).map((item) => `<li>${esc(item)}</li>`).join("")}${(data.limitations || []).map((item) => `<li>${esc(item)}</li>`).join("")}</ul><p style="margin-top:10px"><a href="weekly.md">本周监测简报</a> · <a href="report.md">文字报告</a> · <a href="https://github.com/qq3505671095-coder/gamepulse/blob/main/README.md" target="_blank" rel="noopener">复现说明</a></p></section>
      </div>`;
  }

  function showView(view, updateHash = true) {
    if (!["monitor", "archive", "news", "rules"].includes(view)) return;
    state.view = view;
    $$(".nav-tab").forEach((button) => button.classList.toggle("active", button.dataset.view === view));
    $$(".view").forEach((panel) => {
      const active = panel.dataset.viewPanel === view;
      panel.hidden = !active;
      panel.classList.toggle("active", active);
    });
    if (updateHash) history.replaceState(null, "", `#${view}`);
    if (view === "monitor") renderMonitor();
    if (view === "archive") renderArchive();
    if (view === "news") renderNews();
    if (view === "rules") renderRules();
  }

  function attachEvents() {
    $$(".nav-tab").forEach((button) => button.addEventListener("click", () => showView(button.dataset.view)));
    $$("[data-view-link]").forEach((link) =>
      link.addEventListener("click", (event) => {
        event.preventDefault();
        showView(link.dataset.viewLink);
      })
    );
    $("#gameStrip").addEventListener("click", (event) => {
      const tile = event.target.closest("[data-game-slug]");
      if (!tile) return;
      state.selectedGame = tile.dataset.gameSlug;
      renderMonitor();
    });
    $("#allNewsBtn").addEventListener("click", () => {
      state.newsGame = state.selectedGame;
      state.newsLimit = 40;
      $("#newsGame").value = state.newsGame;
      showView("news");
    });
    $("#signalPanel").addEventListener("click", (event) => {
      const button = event.target.closest("[data-open-news]");
      if (!button) return;
      state.newsGame = button.dataset.openNews;
      state.newsLimit = 40;
      $("#newsGame").value = state.newsGame;
      showView("news");
    });
    $("#archiveTable").addEventListener("click", (event) => {
      const row = event.target.closest("[data-archive-game]");
      if (!row) return;
      state.archiveGame = row.dataset.archiveGame;
      renderArchive();
    });
    $("#archiveDetail").addEventListener("click", (event) => {
      const link = event.target.closest("[data-open-monitor]");
      if (!link) return;
      event.preventDefault();
      state.selectedGame = link.dataset.openMonitor;
      showView("monitor");
    });
    $("#newsSearch").addEventListener(
      "input",
      debounce((event) => {
        state.newsQuery = event.target.value;
        state.newsLimit = 40;
        renderNews();
      })
    );
    $("#newsGame").addEventListener("change", (event) => {
      state.newsGame = event.target.value;
      state.newsLimit = 40;
      renderNews();
    });
    $("#newsCategory").addEventListener("change", (event) => {
      state.newsCategory = event.target.value;
      state.newsLimit = 40;
      renderNews();
    });
    $("#newsMore").addEventListener("click", () => {
      state.newsLimit += 40;
      renderNews();
    });
    window.addEventListener("hashchange", () => {
      const view = location.hash.replace("#", "");
      if (["monitor", "archive", "news", "rules"].includes(view)) showView(view, false);
    });
  }

  async function init() {
    try {
      state.data = await loadData();
    } catch (error) {
      $("#view-monitor .gp-wrap").innerHTML = `<div class="panel"><div class="panel-body">数据加载失败：${esc(error.message)}</div></div>`;
      return;
    }
    const initialGame = state.data.games.find((game) => game.slug === "cs2") || state.data.games[0];
    state.selectedGame = initialGame.slug;
    state.archiveGame = initialGame.slug;
    populateNewsControls();
    renderMonitor();
    renderArchive();
    renderNews();
    renderRules();
    attachEvents();
    const hash = location.hash.replace("#", "");
    showView(["monitor", "archive", "news", "rules"].includes(hash) ? hash : "monitor", false);
  }

  init();
})();
