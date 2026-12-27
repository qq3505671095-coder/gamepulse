(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const CATEGORY_ORDER = ["版本更新", "活动", "赛事", "补偿", "维护", "反作弊", "其他"];
  const RANGE_OPTIONS = [
    { value: 7, label: "7 天" },
    { value: 30, label: "30 天" },
    { value: 90, label: "90 天" },
    { value: 365, label: "365 天" },
    { value: 0, label: "全部" },
  ];

  const state = {
    data: null,
    archive: null,
    manifest: null,
    archiveItems: [],
    loadedShards: new Set(),
    shardPromises: new Map(),
    failedShards: new Set(),
    calendar: { days: 30, track: "all", category: "all", slug: "", bin: -1 },
    view: "feed",
    range: 30,
    track: "all",
    game: "all",
    category: "all",
    query: "",
    limit: 40,
    selectedGid: null,
    byGid: new Map(),
    bySlug: new Map(),
    detailCache: new Map(),
    detailPromises: new Map(),
    dossierSlug: "cs2",
    briefSlugs: new Set(),
    ready: false,
  };

  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[char]);

  const fmtInt = (value) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Math.round(Number(value)).toLocaleString("en-US");
  };

  const signedPct = (value, digits = 1) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    const number = Number(value);
    return `${number > 0 ? "+" : ""}${number.toFixed(digits)}%`;
  };

  const dateTime = (value) => String(value || "").replace("T", " ").slice(0, 16);
  const shiftDate = PulseCalendar.offset;

  const categoryClass = (category) => {
    if (category === "版本更新") return "cat-update";
    if (category === "活动" || category === "赛事") return "cat-event";
    if (category === "补偿" || category === "维护") return "cat-warn";
    if (category === "反作弊") return "cat-anti";
    return "cat-other";
  };

  const categoryTag = (category) =>
    `<span class="cat-tag ${categoryClass(category)}">${esc(category || "其他")}</span>`;

  const debounce = (fn, delay = 140) => {
    let timer = null;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), delay);
    };
  };

  const gameBySlug = (slug) => state.data?.games.find((game) => game.slug === slug) || null;
  const referenceDate = () => state.data?.cadence_reference_date || "";

  function matchRuleLabel(item) {
    if (!item || !item.matched_source || item.matched_source === "none") return "未命中规则（归入其他）";
    const src = item.matched_source === "title" ? "标题" : "正文前300字";
    return item.matched_term ? `${src}命中「${item.matched_term}」` : `${src}命中规则`;
  }

  async function loadData() {
    const [dataResponse, manifestResponse, recentResponse] = await Promise.all([
      fetch("data.json", { cache: "no-store" }),
      fetch("data/news-shards/manifest.json", { cache: "no-store" }),
      fetch("data/news-shards/recent.json", { cache: "no-store" }),
    ]);
    if (!dataResponse.ok) throw new Error(`data.json: ${dataResponse.status}`);
    if (!manifestResponse.ok) throw new Error(`news-shards/manifest.json: ${manifestResponse.status}`);
    if (!recentResponse.ok) throw new Error(`news-shards/recent.json: ${recentResponse.status}`);
    const data = await dataResponse.json();
    const manifest = await manifestResponse.json();
    const recent = await recentResponse.json();
    if (recent.count !== recent.items?.length || recent.count !== manifest.recent_count ||
        recent.cutoff !== manifest.recent_cutoff || manifest.total !== data.stats.news_items ||
        recent.cutoff !== shiftDate(data.cadence_reference_date, -89)) {
      throw new Error("索引版本不一致，请待页面更新完成后刷新");
    }
    return { data, manifest, archive: { total: manifest.total, items: recent.items || [] } };
  }

  function mergeArchiveItems(items) {
    let added = false;
    for (const item of items || []) {
      if (!item || !item.gid || state.byGid.has(item.gid)) continue;
      state.byGid.set(item.gid, item);
      state.archiveItems.push(item);
      if (!state.bySlug.has(item.slug)) state.bySlug.set(item.slug, []);
      state.bySlug.get(item.slug).push(item);
      added = true;
    }
    if (added) {
      state.archiveItems.sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")) || String(b.gid).localeCompare(String(a.gid)));
      state.archive.items = state.archiveItems;
      for (const list of state.bySlug.values()) {
        list.sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")) || String(b.gid).localeCompare(String(a.gid)));
      }
    }
  }

  function missingFiles() {
    return PulseCalendar.filesForRange(state.manifest.shards, referenceDate(), state.range,
      state.manifest.recent_cutoff).filter(file => !state.loadedShards.has(file));
  }

  async function fetchShard(file) {
    const meta = state.manifest.shards.find(shard => shard.file === file);
    const url = `data/news-shards/${encodeURIComponent(file)}?v=${encodeURIComponent(state.manifest.generated_at)}`;
    const response = await fetch(url);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const payload = await response.json();
    if (!Array.isArray(payload.items) || payload.items.length !== meta.count ||
        new Set(payload.items.map(row => row.gid)).size !== meta.count) {
      throw new Error("分片条目不完整");
    }
    return payload.items;
  }

  async function ensureShardsForCurrentFilter() {
    const files = missingFiles().filter(f => !state.failedShards.has(f));
    if (!files.length) return;
    const payloads = await Promise.all(files.map(file => {
      if (!state.shardPromises.has(file)) {
        const request = fetchShard(file).catch(() => {
          state.failedShards.add(file);
          return null;
        });
        state.shardPromises.set(file, request);
      }
      return state.shardPromises.get(file);
    }));
    const rows = [];
    files.forEach((file, i) => {
      state.shardPromises.delete(file);
      if (payloads[i] && !state.loadedShards.has(file)) {
        rows.push(...payloads[i]);
        state.loadedShards.add(file);
      }
    });
    if (rows.length) mergeArchiveItems(rows);
    if (state.view === "feed") renderFeed();
  }

  // The dashboard already contains each game's 20 most recent items, even
  // when none of them are in the last 90 days. Never derive a brief from
  // whichever archive shards a visitor happens to have opened.
  function recentFor(game) {
    return (game.news || []).map(item => ({
      ...item, date: item.published_at?.slice(0, 10), slug: game.slug,
      game: game.short_name, track: game.track, snippet: item.summary,
    }));
  }

  function buildMaps() {
    state.byGid.clear();
    state.bySlug.clear();
    state.archiveItems = [];
    for (const game of state.data.games) state.bySlug.set(game.slug, []);
    mergeArchiveItems(state.archive.items || []);
  }

  function populateStaticControls() {
    const tracks = state.data.tracks || [];
    $("#feedTrack").innerHTML =
      '<option value="all">全部赛道</option>' +
      tracks.map((track) => `<option value="${esc(track)}">${esc(track)}</option>`).join("");
    const present = new Set((state.archive.items || []).map((item) => item.category));
    const categories = [...CATEGORY_ORDER.filter((category) => present.has(category)), ...CATEGORY_ORDER.filter((category) => !present.has(category))];
    $("#feedCategory").innerHTML =
      '<option value="all">全部类型</option>' +
      categories.map((category) => `<option value="${esc(category)}">${esc(category)}</option>`).join("");
    $("#calendarTrack").innerHTML = $("#feedTrack").innerHTML;
    $("#calendarCategory").innerHTML = $("#feedCategory").innerHTML;
    $("#dateChips").innerHTML = RANGE_OPTIONS.map(
      (option) => `<button type="button" class="date-chip" data-range="${option.value}">${option.label}</button>`
    ).join("");
  }

  function refreshGameOptions() {
    const games = state.data.games.filter((game) => state.track === "all" || game.track === state.track);
    let html = `<option value="all">全部游戏（${games.length}）</option>`;
    for (const track of state.data.tracks || []) {
      const inTrack = games.filter((game) => game.track === track);
      if (!inTrack.length) continue;
      html += `<optgroup label="${esc(track)}">`;
      html += inTrack.map((game) => `<option value="${esc(game.slug)}">${esc(game.short_name)}</option>`).join("");
      html += "</optgroup>";
    }
    $("#feedGame").innerHTML = html;
    if (state.game !== "all" && !games.some((game) => game.slug === state.game)) state.game = "all";
    $("#feedGame").value = state.game;
  }

  function syncFeedControls() {
    $("#feedSearch").value = state.query;
    $("#feedTrack").value = state.track;
    refreshGameOptions();
    $("#feedCategory").value = state.category;
    $$("#dateChips [data-range]").forEach((button) =>
      button.classList.toggle("active", Number(button.dataset.range) === state.range)
    );
  }

  function filteredFeed() {
    if (!state.data || !state.archive) return [];
    const cutoff = state.range ? shiftDate(referenceDate(), 1 - state.range) : null;
    const query = state.query.trim().toLowerCase();
    const app = state.data.games.find(g => String(g.app_id) === query);
    const terms = query.split(/\s+/);
    return (state.archive.items || []).filter((item) => {
      if (cutoff && (!item.date || item.date < cutoff || item.date > referenceDate())) return false;
      if (state.track !== "all" && item.track !== state.track) return false;
      if (state.game !== "all" && item.slug !== state.game) return false;
      if (state.category !== "all" && item.category !== state.category) return false;
      if (app) return item.slug === app.slug;
      if (query) {
        const game = gameBySlug(item.slug);
        const haystack = [item.title, item.snippet, item.game, item.track, item.category,
          item.author, item.slug, game?.app_id, game?.name].join(" ").toLowerCase();
        if (!terms.every(token => haystack.includes(token))) return false;
      }
      return true;
    });
  }

  function ensureSelection(list) {
    if (!list.length) {
      state.selectedGid = null;
      return;
    }
    if (!state.selectedGid || !list.some((item) => item.gid === state.selectedGid)) {
      state.selectedGid = list[0].gid;
    }
  }

  function renderFeedList(list = filteredFeed()) {
    ensureSelection(list);
    const missing = missingFiles();
    const failed = missing.filter(f => state.failedShards.has(f));
    const label = state.range ? `近 ${state.range} 天` : "全部年份";
    const status = $("#shardStatus");
    status.hidden = !missing.length;
    status.innerHTML = failed.length
      ? `${failed.length} 个年份未载入，结果不全。<button type="button" class="text-btn" id="retryShards">重新加载</button>`
      : `正在补齐 ${missing.length} 个年份，完成后可导出。`;
    $("#exportCsv").disabled = !!missing.length || !list.length;
    $("#feedCount").textContent = `${label} · ${missing.length ? "已载入 " : ""}${fmtInt(list.length)} 条`;
    $("#feedList").setAttribute("aria-busy", String(missing.length > failed.length));
    const shown = list.slice(0, state.limit);
    $("#feedList").innerHTML = shown.length
      ? shown
          .map(
            (item) => `
            <button type="button" class="feed-row ${item.gid === state.selectedGid ? "selected" : ""}" data-gid="${esc(item.gid)}" aria-pressed="${item.gid === state.selectedGid}">
              <span class="feed-row-top">
                <span class="feed-row-date">${esc(item.date || "—")}</span>
                <span class="game-chip">${esc(item.game)}</span>
                ${categoryTag(item.category)}
              </span>
              <span class="feed-row-title">${esc(item.title)}</span>
              <span class="feed-row-snippet">${esc(item.snippet || "（无摘要）")}</span>
            </button>`
          )
          .join("")
      : missing.length ? '<div class="empty-state">历史公告尚未全部载入。</div>'
      : '<div class="empty-state">没有匹配的公告。<br>可以放宽时间范围或清空关键词。</div>';
    const more = $("#feedMore");
    more.hidden = list.length <= state.limit;
    more.textContent = `加载更多（已显示 ${fmtInt(shown.length)} / ${fmtInt(list.length)}）`;
  }

  function loadGameDetails(slug) {
    if (state.detailCache.has(slug)) return Promise.resolve(state.detailCache.get(slug));
    if (state.detailPromises.has(slug)) return state.detailPromises.get(slug);
    const promise = fetch(`data/news/${encodeURIComponent(slug)}.json`, { cache: "no-cache" })
      .then((response) => {
        if (!response.ok) throw new Error(`news/${slug}.json: ${response.status}`);
        return response.json();
      })
      .then((payload) => {
        const map = new Map((payload.items || []).map((item) => [item.gid, item]));
        state.detailCache.set(slug, map);
        state.detailPromises.delete(slug);
        return map;
      })
      .catch((error) => {
        state.detailPromises.delete(slug);
        throw error;
      });
    state.detailPromises.set(slug, promise);
    return promise;
  }

  function updateDetailBody(item) {
    const body = $("#detailBody");
    if (!body || state.selectedGid !== item.gid) return;
    const detail = state.detailCache.get(item.slug)?.get(item.gid);
    const text = detailBodyText(item, detail);
    body.classList.remove("loading");
    body.textContent = text;
  }

  function detailBodyText(item, detail) {
    let text = detail?.contents || item.snippet || "该公告没有可显示的正文摘要，请打开 Steam 原文核对。";
    if (detail?.contents && detail.contents.length >= 680) {
      text += "\n\n……（Steam 接口最多返回 700 字摘要；完整内容请打开 Steam 原文）";
    }
    return text;
  }

  function renderFeedDetail() {
    const host = $("#feedDetail");
    const item = state.selectedGid ? state.byGid.get(state.selectedGid) : null;
    if (!item) {
      host.innerHTML = missingFiles().length ? "" : '<div class="empty-state">当前条件下没有公告。调整时间或清空搜索后重试。</div>';
      return;
    }
    const game = gameBySlug(item.slug);
    const detail = state.detailCache.get(item.slug)?.get(item.gid);
    const bodyText = detailBodyText(item, detail);
    host.innerHTML = `
      <div class="detail-eyebrow">
        <span>${esc(item.track)}</span><span>${esc(game?.name || item.name)}</span>${categoryTag(item.category)}
      </div>
      <h1 class="detail-title">${esc(item.title)}</h1>
      <div class="detail-meta">
        <span>发布 <b>${esc(item.date || "—")}</b></span>
        <span>${esc(item.author || "Steam 官方")}</span>
        <span>${esc(item.feed_label || "Community Announcements")}</span>
        <span>分类依据：<b>${esc(matchRuleLabel(detail || item))}</b></span>
      </div>
      <div class="detail-body ${detail ? "" : "loading"}" id="detailBody">${esc(bodyText)}</div>
      <div class="detail-actions">
        <a class="primary-btn" href="${esc(item.url || "#")}" target="_blank" rel="noopener">打开 Steam 原文</a>
        <button type="button" class="mini-btn" data-open-dossier="${esc(item.slug)}">查看游戏档案</button>
        <button type="button" class="mini-btn" data-export-one="${esc(item.slug)}">导出该游戏简报 .md</button>
      </div>
      <p class="source-note">公告类型由关键词匹配，完整内容以 Steam 原文为准。</p>`;
    loadGameDetails(item.slug)
      .then(() => updateDetailBody(item))
      .catch(() => {
        const body = $("#detailBody");
        if (body && state.selectedGid === item.gid) {
          body.classList.remove("loading");
          body.textContent = `${item.snippet || "该公告摘要未载入。"}\n\n正文分片未载入，请打开 Steam 原文查看完整内容。`;
        }
      });
  }

  function renderFeedContext() {
    const host = $("#feedContext");
    const item = state.selectedGid ? state.byGid.get(state.selectedGid) : null;
    if (!item) {
      host.innerHTML = "";
      return;
    }
    const game = gameBySlug(item.slug);
    if (!game) {
      host.innerHTML = "";
      return;
    }
    const cadence = game.cadence;
    const related = recentFor(game).filter((row) => row.gid !== item.gid).slice(0, 4);
    const interval =
      cadence.update_interval_median_days !== null && cadence.update_interval_median_days !== undefined
        ? `${Number(cadence.update_interval_median_days).toFixed(1)} 天`
        : "—";
    host.innerHTML = `
      ${peerStrip(game)}
      <section class="context-panel">
        <div class="context-title">
          <h2>${esc(game.short_name)} 公告节奏</h2>
          <button type="button" class="text-btn" data-open-dossier="${esc(game.slug)}">打开完整档案</button>
        </div>
        <div class="context-grid">
          <div class="context-box">
            <h3>以 ${esc(referenceDate())} 为基准</h3>
            <div class="mini-stats">
              <div class="mini-stat"><b>${fmtInt(cadence.last_30d)}</b><span>近 30 天公告</span></div>
              <div class="mini-stat"><b>${fmtInt(cadence.last_90d)}</b><span>近 90 天公告</span></div>
              <div class="mini-stat"><b>${fmtInt(cadence.last_12m)}</b><span>近 12 个月公告</span></div>
              <div class="mini-stat"><b>${fmtInt(cadence.updates_90d)}</b><span>近 90 天版本更新</span></div>
              <div class="mini-stat"><b>${esc(interval)}</b><span>更新间隔中位数</span></div>
            </div>
            <div class="sample-banner">
              <span>最近更新：<b>${esc(cadence.last_update_at || "—")}</b></span>
              <span>采样：<b>${esc(game.observation.status_text)}</b>${game.observation.ready ? "" : "（只记录，不推断趋势）"}</span>
            </div>
          </div>
          <div class="context-box">
            <h3>该游戏最近公告</h3>
            ${
              related.length
                ? `<ul class="context-news">${related
                    .map(
                      (row) => `<li><time>${esc(row.date || "—")}</time><button type="button" data-pick-gid="${esc(row.gid)}">${esc(row.title)}</button></li>`
                    )
                    .join("")}</ul>`
                : '<p class="note-line">归档内没有更多同游戏公告。</p>'
            }
          </div>
        </div>
      </section>`;
  }

  function renderFeed() {
    const list = filteredFeed();
    renderFeedList(list);
    renderFeedDetail();
    renderFeedContext();
  }

  /* ---------- Calendar: equal-length windows, not player activity ---------- */

  const dayLabel = day => day.slice(5).replace("-", "/");
  const periodLabel = bin => bin.start === bin.end ? dayLabel(bin.start) : `${dayLabel(bin.start)}–${dayLabel(bin.end)}`;
  const changeLabel = row => `${row.total > row.previous ? "+" : ""}${row.total - row.previous}`;
  const band = n => Math.min(4, n);

  function calendarData() {
    const { days, track, category } = state.calendar;
    const games = state.data.games.filter(g => track === "all" || g.track === track);
    return PulseCalendar.compare(games, state.archiveItems, referenceDate(), days, category);
  }

  function peerStrip(game) {
    const period = PulseCalendar.compare(gamesByTrack(game.track), state.archiveItems, referenceDate(), 30, "all");
    return `<section class="peer-strip">
      <div class="context-title"><h2>同赛道近 30 天公告</h2>
        <button type="button" class="text-btn" data-compare="${esc(game.slug)}">打开公告日历</button>
      </div>
      <div class="peer-grid">${period.rows.map(row => `<button type="button" data-compare="${esc(row.game.slug)}"
        class="peer${row.game.slug === game.slug ? " current" : ""}"
        title="${esc(row.game.name)}，近 30 天 ${row.total} 条，前 30 天 ${row.previous} 条">
        <span>${esc(row.game.short_name)}</span><b>${row.total}</b>
        <span aria-hidden="true" class="peer-bins">${row.cells.map(c => `<i data-band="${band(c.length)}"></i>`).join("")}</span>
      </button>`).join("")}</div>
      <p class="source-note">${dayLabel(period.start)} 至 ${dayLabel(period.end)}，每格 3 天。颜色越亮，发布越密集。</p>
    </section>`;
  }

  function renderCalendar() {
    const c = state.calendar;
    $("#calendarDays").value = String(c.days);
    $("#calendarTrack").value = c.track;
    $("#calendarCategory").value = c.category;
    const period = calendarData();
    const { rows, bins, step } = period;
    const sum = rows.reduce((total, row) => total + row.total, 0);
    const active = rows.filter(row => row.total > 0).length;
    $("#calendarRange").textContent = `${period.start} 至 ${period.end}，对比 ${period.priorStart} 至 ${period.priorEnd}`;
    $("#calendarSummary").textContent = `${rows.length} 款中 ${active} 款有公告，共 ${sum} 条。每格 ${step} 天。`;
    if (!rows.some(r => r.game.slug === c.slug)) { c.slug = rows[0]?.game.slug || ""; c.bin = -1; }
    const grid = $("#calendarGrid");
    grid.style.setProperty("--bins", bins.length);
    const labels = bins.map(b => `<span title="${periodLabel(b)}">${dayLabel(b.start)}</span>`).join("");
    grid.innerHTML = `<div class="cal-row cal-head">
        <span>游戏</span><div class="cal-dates">${labels}</div>
        <span>本期</span><span>上期</span><span>变化</span>
      </div>` +
      rows.map(row => {
        const slug = esc(row.game.slug);
        return `<div class="cal-row" data-row="${slug}">
          <button class="cal-game" type="button" data-cal-game="${slug}" data-bin="-1">${esc(row.game.short_name)}</button>
          <div class="cal-dates">${row.cells.map((items, i) => {
            const label = `${esc(row.game.short_name)} ${periodLabel(bins[i])}，${items.length} 条`;
            return `<button type="button" data-cal-game="${slug}" data-bin="${i}" data-band="${band(items.length)}"
              title="${label}" aria-label="${label}" ${items.length ? "" : "disabled"}>${items.length || "·"}</button>`;
          }).join("")}</div>
          <b><span>本期 </span>${row.total}</b>
          <span class="cal-prev"><span>上期 </span>${row.previous}</span>
          <span class="cal-change ${row.total > row.previous ? "rising" : ""}"><span>变化 </span>${changeLabel(row)}</span>
        </div>`;
      }).join("");
    renderPeriodDetails(period);
  }

  function renderPeriodDetails(period) {
    const { slug, bin } = state.calendar;
    const row = period.rows.find(r => r.game.slug === slug);
    if (!row) return;
    const selected = row.cells[bin];
    const items = selected || row.cells.slice().reverse().flat();
    const days = selected ? period.bins[bin] : period;
    $$("#calendarGrid [data-row]").forEach(el => el.classList.toggle("current", el.dataset.row === slug));
    $$("#calendarGrid [data-bin]").forEach(el => el.setAttribute("aria-pressed",
      String(el.dataset.calGame === slug && Number(el.dataset.bin) === bin)));
    $("#calendarDetail").innerHTML = `<div class="cal-selected">
        <button type="button" class="text-btn cal-back" data-back-grid>返回日历</button>
        <h2>${esc(row.game.short_name)}</h2>
        <div>${periodLabel(days)}，${items.length} 条公告
        ${selected ? '<button type="button" class="text-btn" data-entire-period>查看整期</button>' : ""}</div>
      </div>
      ${items.length ? items.map(item => `<button type="button" class="cal-news" data-calendar-gid="${esc(item.gid)}">
          <span>${esc(item.date)} ${categoryTag(item.category)}</span>
          <strong>${esc(item.title)}</strong>
        </button>`).join("") : '<p class="cal-empty">本期未收录匹配的公告。可切换公告类型或查看其他游戏。</p>'}
      <button type="button" class="mini-btn" data-archive="${esc(row.game.slug)}">查看游戏档案</button>`;
    $("#calendarDetail").scrollTop = 0;
  }

  function exportCalendar() {
    const { bins, rows, start, end, priorStart, priorEnd } = calendarData();
    const header = ["游戏", "赛道", "公告类型", "开始日期", "结束日期", "本期", "上期开始", "上期结束", "上期", "变化",
      ...bins.map(b => `${b.start}~${b.end}`)];
    const body = rows.map(row => [row.game.short_name, row.game.track, $("#calendarCategory").selectedOptions[0].textContent,
      start, end, row.total, priorStart, priorEnd, row.previous, row.total - row.previous, ...row.cells.map(cell => cell.length)]);
    const csv = "\ufeff" + [header, ...body].map(line => line.map(v => typeof v === "number" ? v : csvCell(v)).join(",")).join("\r\n");
    downloadFile(`gamepulse_calendar_${start}_${end}.csv`, csv, "text/csv;charset=utf-8");
  }

  function focusArticle() {
    $("#feedMain").scrollTop = 0;
    if (window.matchMedia("(max-width: 860px)").matches) {
      $("#feedDetail").setAttribute("tabindex", "-1");
      $("#feedDetail").focus({ preventScroll: true });
      $("#feedMain").scrollIntoView({ block: "start" });
    }
  }

  function bindCalendar() {
    for (const [selector, key] of [["#calendarDays", "days"], ["#calendarTrack", "track"], ["#calendarCategory", "category"]]) {
      $(selector).addEventListener("change", e => {
        state.calendar[key] = key === "days" ? Number(e.target.value) : e.target.value;
        Object.assign(state.calendar, { bin: -1, slug: "" });
        renderCalendar();
      });
    }
    $("#calendarExport").addEventListener("click", exportCalendar);
    $("#calendarGrid").addEventListener("click", e => {
      const button = e.target.closest("[data-cal-game]");
      if (!button) return;
      Object.assign(state.calendar, { slug: button.dataset.calGame, bin: Number(button.dataset.bin) });
      renderPeriodDetails(calendarData());
      if (window.matchMedia("(max-width: 980px)").matches) {
        $("#calendarDetail").focus({ preventScroll: true });
        $("#calendarDetail").scrollIntoView({ block: "start" });
      }
    });
    $("#calendarDetail").addEventListener("click", e => {
      const button = e.target.closest("button");
      if (!button) return;
      if (button.hasAttribute("data-back-grid")) {
        const cell = $('#calendarGrid [aria-pressed="true"]');
        cell?.focus({ preventScroll: true });
        cell?.scrollIntoView({ block: "center" });
      } else if (button.hasAttribute("data-entire-period")) {
        state.calendar.bin = -1;
        renderPeriodDetails(calendarData());
      } else if (button.dataset.archive) {
        state.dossierSlug = button.dataset.archive;
        showView("dossiers");
      } else if (button.dataset.calendarGid) {
        const { category, days, slug } = state.calendar;
        Object.assign(state, { category, game: slug, range: days, track: "all", query: "", limit: 40 });
        syncFeedControls();
        jumpToGid(button.dataset.calendarGid);
      }
    });
  }

  /* ---------- Dossiers ---------- */

  function gamesByTrack(track) {
    return state.data.games.filter((game) => game.track === track);
  }

  function updateBriefActions() {
    const count = state.briefSlugs.size;
    $("#briefCount").textContent = count ? `已勾选 ${count} 款` : "未勾选时导出当前档案";
    $("#exportBrief").textContent = count ? `导出竞品简报 Markdown（${count}）` : "导出当前游戏简报 Markdown";
  }

  function renderDossierList() {
    const selected = state.dossierSlug;
    let html = "";
    for (const track of state.data.tracks || []) {
      const games = gamesByTrack(track);
      html += `<div class="track-label">${esc(track)}，${games.length} 款</div>`;
      for (const game of games) {
        html += `
          <div class="dossier-row ${game.slug === selected ? "selected" : ""}" data-dossier-row="${esc(game.slug)}">
            <input type="checkbox" data-brief-slug="${esc(game.slug)}" aria-label="加入简报：${esc(game.short_name)}" ${
              state.briefSlugs.has(game.slug) ? "checked" : ""
            }>
            <button type="button" class="dossier-select" data-dossier-slug="${esc(game.slug)}">
              <b>${esc(game.short_name)}</b>
              <small>${esc(game.name)}，App ${game.app_id}，采样 ${game.observation.days} 天</small>
            </button>
          </div>`;
      }
    }
    $("#dossierList").innerHTML = html;
    updateBriefActions();
  }

  function monthlyChart(game) {
    const history = (game.monthly_history || [])
      .slice()
      .sort((left, right) => String(left.period_date).localeCompare(String(right.period_date)));
    if (history.length < 2) return '<p class="note-line">暂无足够的 SteamCharts 月度数据。</p>';
    const W = 720;
    const H = 246;
    const L = 58;
    const R = 18;
    const T = 16;
    const B = 38;
    const values = history.map((row) => Number(row.avg_players) || 0);
    const lo = Math.min(...values) * 0.9;
    const hi = Math.max(...values) * 1.06 || 1;
    const x = (index) => L + (index / Math.max(1, history.length - 1)) * (W - L - R);
    const y = (value) => T + (1 - (value - lo) / Math.max(1, hi - lo)) * (H - T - B);
    let svg = `<svg viewBox="0 0 ${W} ${H}" class="monthly-svg" role="img" aria-label="${esc(game.short_name)} SteamCharts 月度平均在线">`;
    for (let index = 0; index <= 4; index += 1) {
      const value = lo + ((hi - lo) * index) / 4;
      svg += `<line x1="${L}" x2="${W - R}" y1="${y(value).toFixed(1)}" y2="${y(value).toFixed(1)}" class="grid-line"/>`;
      svg += `<text x="${L - 8}" y="${(y(value) + 3).toFixed(1)}" text-anchor="end" class="axis-text">${fmtInt(value)}</text>`;
    }
    const points = history
      .map((row, index) => `${index ? "L" : "M"} ${x(index).toFixed(1)} ${y(Number(row.avg_players) || 0).toFixed(1)}`)
      .join(" ");
    svg += `<path d="${points}" fill="none" stroke="#2fa9a0" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>`;
    history.forEach((row, index) => {
      const cx = x(index);
      const cy = y(Number(row.avg_players) || 0);
      const tip = `${row.period} · 均值 ${fmtInt(row.avg_players)} · 峰值 ${fmtInt(row.peak_players)} · 变化 ${row.pct_gain || "—"}`;
      svg += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="3.4" fill="#e0a63c" stroke="#0d1620" stroke-width="1.2"><title>${esc(tip)}</title></circle>`;
      if (index === 0 || index === history.length - 1 || index === Math.floor((history.length - 1) / 2)) {
        svg += `<text x="${cx.toFixed(1)}" y="${H - B + 17}" text-anchor="middle" class="axis-text">${esc(String(row.period_date || row.period).slice(0, 7))}</text>`;
      }
    });
    svg += `<line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" class="axis-line"/>`;
    svg += `<line x1="${L}" x2="${L}" y1="${T}" y2="${H - B}" class="axis-line"/>`;
    svg += `<text x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle" class="axis-title">月份（SteamCharts 第三方月度均值，仅作背景）</text></svg>`;
    return `<div class="chart-wrap">${svg}</div>`;
  }

  function renderDossierDetail() {
    const game = gameBySlug(state.dossierSlug) || state.data.games[0];
    if (!game) return;
    state.dossierSlug = game.slug;
    const cadence = game.cadence;
    const observation = game.observation;
    const interval =
      cadence.update_interval_median_days !== null && cadence.update_interval_median_days !== undefined
        ? `${Number(cadence.update_interval_median_days).toFixed(1)} 天`
        : "—";
    const intervalSub = cadence.update_interval_median_days !== null ? `${cadence.update_interval_n} 个间隔` : "间隔不足 3 个";

    const categoryEntries = Object.entries(cadence.category_counts_90d || {});
    const categoryMax = Math.max(1, ...categoryEntries.map(([, count]) => count));
    const categoryHtml = categoryEntries.length
      ? `<div class="type-bars">${categoryEntries
          .map(
            ([category, count]) => `
            <div class="type-row">
              <span>${esc(category)}</span>
              <span class="type-track"><i style="width:${((count / categoryMax) * 100).toFixed(1)}%"></i></span>
              <b>${count}</b>
            </div>`
          )
          .join("")}</div>`
      : '<p class="note-line">近 90 天没有官方公告。</p>';

    const months = cadence.monthly_counts_12m || [];
    const monthMax = Math.max(1, ...months.map((month) => month.count));
    const monthsHtml = months
      .map((month, index) => {
        const height = month.count ? Math.max(4, Math.round((month.count / monthMax) * 48)) : 2;
        const label = index % 2 === 0 || index === months.length - 1 ? month.month.slice(5) : "";
        return `<span class="month-bar" title="${esc(month.month)}：${month.count} 条"><i style="height:${height}px"></i><small>${esc(label)}</small></span>`;
      })
      .join("");

    const snapshots = (game.snapshot_history || []).slice().reverse();
    const shownSnaps = snapshots.slice(0, 30);
    const snapshotTable = shownSnaps.length
      ? `<div class="table-scroll"><table class="data-table">
          <thead><tr><th>日期（北京）</th><th>采集时刻（北京）</th><th class="num">时间点在线</th></tr></thead>
          <tbody>${shownSnaps
            .map(
              (row) =>
                `<tr><td>${esc(row.snapshot_date)}</td><td>${esc(row.captured_at ? new Date(row.captured_at).toLocaleTimeString("zh-CN", { timeZone: "Asia/Shanghai", hour: "2-digit", minute: "2-digit", hour12: false }) : "—")}</td><td class="num">${fmtInt(row.player_count)}</td></tr>`
            )
            .join("")}</tbody>
        </table></div>${snapshots.length > shownSnaps.length ? `<p class="note-line">仅展示最近 30 条，共 ${snapshots.length} 条采样记录。</p>` : ""}`
      : '<p class="note-line">暂无官方在线采样记录。</p>';

    const observationBlock = observation.ready
      ? `<div class="observation-line"><span class="observation-pill ready">已满 ${observation.needed} 天</span><span>${esc(observation.status_text)}</span></div>
         <p class="note-line">最近 7 次采样均值 ${fmtInt(observation.avg_7d)}，基线 ${fmtInt(observation.baseline)}（${observation.baseline_n} 个快照），z = ${observation.z ?? "—"}，${observation.z == null ? "基线方差不足" : observation.anomaly ? "标记为异常波动，待复查" : "未达异常阈值"}。事件初筛：${game.event_study.ready ? "已启用（仍不是因果）" : "观察中，尚未启用"}。</p>`
      : `<div class="observation-line"><span class="observation-pill">观察中</span><span>${esc(observation.status_text)}</span></div>
         <div class="progress"><i style="width:${Math.min(100, (observation.days / Math.max(1, observation.needed)) * 100).toFixed(1)}%"></i></div>
         <p class="note-line">未满 14 天：只保留采样日志，不计算 7 日均值、基线、z-score、异常波动或公告前后变化。</p>`;

    const recent = recentFor(game).slice(0, 10);
    const recentHtml = recent.length
      ? `<ul class="news-list-mini">${recent
          .map(
            (item) => `<li>
              <div class="news-meta"><span>${esc(item.date || "—")}</span>${categoryTag(item.category)}</div>
              <button type="button" class="news-link" data-open-gid="${esc(item.gid)}">${esc(item.title)}</button>
            </li>`
          )
          .join("")}</ul>
        <p class="note-line">共 ${fmtInt(cadence.news_total)} 条归档公告，展示最近 10 条。</p>`
      : '<p class="note-line">该游戏暂无归档公告。</p>';

    const steamLast30 = game.last_30_days;
    const latestMonth = game.latest_month;
    const backgroundBits = [];
    if (steamLast30) backgroundBits.push(`SteamCharts 近 30 日均值 ${fmtInt(steamLast30.avg_players)}（${esc(steamLast30.pct_gain || "—")}）`);
    if (latestMonth) backgroundBits.push(`最新完整月 ${esc(latestMonth.period)}：均值 ${fmtInt(latestMonth.avg_players)}`);
    backgroundBits.push(`官方周榜：${esc(game.ranking_text)}`);

    $("#dossierDetail").innerHTML = `
      <div class="dossier-head">
        <div>
          <h2>${esc(game.name)}</h2>
          <div class="dossier-sub">${esc(game.track)}，App ID ${game.app_id}，最新官方公告 <b>${esc(cadence.last_news_at || "—")}</b></div>
        </div>
        <div class="dossier-head-right">
          <b>${fmtInt(game.current_players)}</b>
          <span>时间点在线，非 DAU，${esc(game.snapshot?.snapshot_date || "—")}</span>
          <button type="button" class="link-btn" data-open-feed-game="${esc(game.slug)}" style="margin-top:5px">在动态流查看该游戏公告</button>
        </div>
      </div>
      <div class="stat-strip">
        <div class="stat-cell"><b>${fmtInt(cadence.last_30d)}</b><span>近 30 天公告</span></div>
        <div class="stat-cell"><b>${fmtInt(cadence.last_90d)}</b><span>近 90 天公告</span></div>
        <div class="stat-cell"><b>${fmtInt(cadence.last_12m)}</b><span>近 12 个月公告</span></div>
        <div class="stat-cell"><b>${fmtInt(cadence.updates_90d)}</b><span>近 90 天版本更新</span></div>
        <div class="stat-cell"><b>${esc(interval)}</b><span>更新间隔中位数，${esc(intervalSub)}</span></div>
      </div>
      <p class="callout">${esc(backgroundBits.join("；"))}。最近更新：${esc(cadence.last_update_at || "—")}。公告分类为关键词规则，仅作复核线索。</p>
      <div class="dossier-grid">
        <section class="panel">
          <div class="panel-head"><h3>近 90 天公告类型</h3><span>关键词规则，复核线索</span></div>
          ${categoryHtml}
        </section>
        <section class="panel">
          <div class="panel-head"><h3>近 12 个月公告节奏</h3><span>按月公告条数</span></div>
          <div class="month-bars">${monthsHtml}</div>
          <p class="month-note">仅统计官方 Community Announcements；公告多不等于玩家活跃。</p>
        </section>
        <section class="panel">
          <div class="panel-head"><h3>SteamCharts 月度背景</h3><span>第三方历史，12 个月</span></div>
          ${monthlyChart(game)}
        </section>
        <section class="panel">
          <div class="panel-head"><h3>在线采样日志</h3><span>${esc(observation.status_text)}</span></div>
          ${observationBlock}
          ${snapshotTable}
          <p class="note-line">不同日期的采集时刻可能不同；这里只展示记录，不把不同时刻的点连成趋势线，也不把当前在线当作 DAU。</p>
        </section>
        <section class="panel" style="grid-column:1 / -1">
          <div class="panel-head"><h3>最近官方公告</h3><span>点击到动态流查看正文</span></div>
          ${recentHtml}
        </section>
      </div>`;
  }

  /* ---------- Rules ---------- */

  function renderRules() {
    const data = state.data;
    const quality = data.data_quality || [];
    const passed = quality.filter((item) => item.ok).length;
    $("#rulesContent").innerHTML = `
      <div class="rules-head">
        <h1>数据与规则</h1>
        <p>GamePulse 的口径、质量检查与边界。游戏样本、公告分类与采样日志分别有明确的解释范围；请勿把它们当作 Steam 全量榜单或玩家热度预测。</p>
      </div>
      <div class="rules-grid">
        <section class="rule-card wide">
          <h2>数据质量：${passed}/${quality.length} 项通过</h2>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>检查项</th><th>当前值</th><th>期望</th><th>结果</th></tr></thead>
              <tbody>${quality
                .map(
                  (item) => `<tr><td>${esc(item.item)}</td><td>${esc(item.value)}</td><td>${esc(item.expect)}</td><td class="${
                    item.ok ? "quality-ok" : "quality-bad"
                  }">${item.ok ? "PASS" : "FAIL"}</td></tr>`
                )
                .join("")}</tbody>
            </table>
          </div>
        </section>
        <section class="rule-card">
          <h2>公告与节奏口径</h2>
          <ul>
            <li>公告来自 Valve Steam Web API 的 Community Announcements；首次回填使用 <code>count=5000</code>，之后每日抓最新 20 条并按 gid upsert。</li>
            <li>公告类型为关键词规则：标题优先，标题未命中时看正文前 300 字；优先顺序为补偿 → 反作弊 → 维护 → 赛事 → 版本更新 → 活动 → 其他。</li>
            <li>节奏指标以数据基准日（<code>${esc(data.cadence_reference_date)}</code>）为基准：近 30 / 90 / 365 天按发布日计数。</li>
            <li>更新间隔 = 近 12 个月相邻“版本更新”公告之间天数的中位数，至少 3 个间隔才计算。</li>
            <li>游戏池为 5 条赛道 24 款游戏的编辑样本，不是 Steam 全市场；未入样不代表热度低。</li>
          </ul>
        </section>
        <section class="rule-card">
          <h2>采样与观察期</h2>
          <ul>
            <li>GetNumberOfCurrentPlayers 记录每天一次的在线人数。北京时间 08:15 和 14:15 为计划刷新时段，实际采集时间见日志。</li>
            <li>采样日志只展示日期、采集时刻和在线人数；在累计满 14 个快照前不计算趋势、异常或公告前后变化。</li>
            <li>满 14 个采样日后，比较最近 7 次采样和之前最多 28 次采样的均值。|z| ≥ 2 时提示复查。事件初筛按北京时间剔除公告当日，比较前后各 3 天。</li>
            <li>事件初筛比较公告前后各 3 个自然日快照均值，未控制周末与叠加活动，不是因果。</li>
            <li>SteamCharts 月度均值为第三方历史背景；官方周榜只代表是否进入 GetMostPlayedGames 榜单。</li>
          </ul>
        </section>
        <section class="rule-card wide">
          <h2>字段口径</h2>
          ${(data.data_dictionary || [])
            .map((row) => `<div class="dictionary-row"><b>${esc(row.field)}</b><span>${esc(row.meaning)}</span></div>`)
            .join("")}
        </section>
        <section class="rule-card wide">
          <h2>来源与限制</h2>
          <ul>
            ${(data.sources || []).map((item) => `<li>${esc(item)}</li>`).join("")}
            ${(data.limitations || []).map((item) => `<li>${esc(item)}</li>`).join("")}
          </ul>
          <div class="rule-links">
            <a href="report.md">文字报告</a>
            <a href="weekly.md">本周动态周报</a>
            <a href="https://github.com/qq3505671095-coder/gamepulse/blob/main/README.md" target="_blank" rel="noopener">复现说明</a>
          </div>
        </section>
      </div>`;
  }

  /* ---------- Export ---------- */

  function downloadFile(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }

  function flashButton(button, message) {
    if (!button) return;
    button.dataset.originalText ||= button.textContent;
    button.textContent = message;
    clearTimeout(button._flashTimer);
    button._flashTimer = setTimeout(() => {
      if (button.dataset.originalText) {
        button.textContent = button.dataset.originalText;
        delete button.dataset.originalText;
      }
    }, 1800);
  }

  function csvCell(value) {
    let text = String(value ?? "");
    if (/^\s*[=+\-@]/.test(text)) text = `'${text}`;
    return `"${text.replace(/"/g, '""')}"`;
  }

  function exportCsv(button) {
    const rows = filteredFeed();
    if (missingFiles().length || !rows.length) return;
    const header = ["日期 (UTC)", "游戏", "赛道", "公告类型", "标题", "链接", "作者", "分类依据"];
    const body = rows.map((item) => [
      item.date || "",
      item.game || "",
      item.track || "",
      item.category || "",
      item.title || "",
      item.url || "",
      item.author || "",
      matchRuleLabel(item),
    ]);
    const csv = "\ufeff" + [header, ...body].map((row) => row.map(csvCell).join(",")).join("\r\n");
    downloadFile(`gamepulse_announcements_${referenceDate()}.csv`, csv, "text/csv;charset=utf-8");
    flashButton(button, `已导出 ${rows.length} 条`);
  }

  const mdTitle = (value) => String(value || "").replace(/\s+/g, " ").replace(/[\[\]]/g, "\\$&");

  function buildBriefMarkdown(slugs) {
    const ordered = state.data.games
      .filter((game) => slugs.includes(game.slug))
      .sort((left, right) => state.data.games.indexOf(left) - state.data.games.indexOf(right));
    const lines = [
      "# GamePulse 竞品动态简报",
      "",
      `> 生成时间：${new Date().toISOString().slice(0, 16).replace("T", " ")} UTC · 数据基准：${referenceDate()} · 范围：${ordered.length} 款游戏`,
      "",
      "## 口径提醒",
      "",
      "- 公告类型由标题优先的关键词规则判定，是检索与复核线索，不是 Valve 官方分类，也不证明公告带来了玩家变化。",
      "- 节奏指标以数据基准日为基准：近 30 / 90 / 365 天按发布日计数；更新间隔为近 12 个月相邻“版本更新”公告间隔中位数（至少 3 个间隔才计算）。",
      "- 在线人数是每日一个时间点采样，不是 DAU；未满 14 个快照只记录，不做趋势或事件结论。",
      "",
    ];
    for (const game of ordered) {
      const cadence = game.cadence;
      const observation = game.observation;
      const interval =
        cadence.update_interval_median_days !== null && cadence.update_interval_median_days !== undefined
          ? `${Number(cadence.update_interval_median_days).toFixed(1)} 天（n=${cadence.update_interval_n}）`
          : "间隔不足 3 个";
      lines.push(`## ${game.short_name} · ${game.name}`, "");
      lines.push(`- 赛道：${game.track} · App ID：${game.app_id}`);
      lines.push(`- 公告：近 30 天 ${cadence.last_30d} 条 · 近 90 天 ${cadence.last_90d} 条 · 近 12 个月 ${cadence.last_12m} 条 · 总归档 ${cadence.news_total} 条`);
      lines.push(`- 版本更新：近 90 天 ${cadence.updates_90d} 条 · 近 12 个月 ${cadence.updates_12m} 条 · 最近更新 ${cadence.last_update_at || "—"} · 更新间隔中位数 ${interval}`);
      const categories = Object.entries(cadence.category_counts_90d || {})
        .map(([category, count]) => `${category} ${count}`)
        .join(" · ");
      if (categories) lines.push(`- 近 90 天类型：${categories}`);
      lines.push(`- 官方周榜：${game.ranking_text}`);
      if (game.last_30_days) {
        lines.push(`- SteamCharts 近 30 日均值：${fmtInt(game.last_30_days.avg_players)}（${game.last_30_days.pct_gain || "—"}）`);
      }
      lines.push(`- 采样：${observation.status_text} · 最新时间点在线 ${fmtInt(game.current_players)}（${game.snapshot?.snapshot_date || "—"}，非 DAU）`);
      lines.push("");
      const items = recentFor(game).slice(0, 10);
      if (items.length) {
        lines.push("最近官方公告（10 条）：", "");
        for (const item of items) {
          lines.push(`- ${item.date || "—"} [${mdTitle(item.title)}](${item.url || "#"}) · ${item.category}`);
        }
        lines.push("");
      }
    }
    lines.push("## 数据来源与边界", "");
    lines.push("- 数据：Valve Steam Web API（GetNewsForApp / GetNumberOfCurrentPlayers / GetMostPlayedGames）；SteamCharts 月度背景为第三方统计。");
    lines.push("- 24 款游戏 / 5 条赛道为编辑样本；公告分类为关键词规则；采样只作日志；事件初筛不是因果。");
    lines.push("");
    return lines.join("\n");
  }

  function exportBrief(slugs, button) {
    const unique = [...new Set((slugs || []).filter((slug) => gameBySlug(slug)))];
    if (!unique.length) return;
    const markdown = buildBriefMarkdown(unique);
    downloadFile(`gamepulse_brief_${referenceDate()}.md`, markdown, "text/markdown;charset=utf-8");
    flashButton(button, "已导出简报");
  }

  /* ---------- Navigation ---------- */

  function viewFromHash() {
    const raw = location.hash.replace(/^#\/?/, "").split("?")[0];
    if (raw === "monitor" || raw === "news") return "feed";
    if (raw === "archive") return "dossiers";
    if (["feed", "calendar", "dossiers", "rules"].includes(raw)) return raw;
    return "feed";
  }

  function showView(view, updateHash = true) {
    if (!["feed", "calendar", "dossiers", "rules"].includes(view)) view = "feed";
    state.view = view;
    $$(".nav-tab").forEach((button) => button.classList.toggle("active", button.dataset.view === view));
    $$(".view").forEach((panel) => {
      const active = panel.dataset.viewPanel === view;
      panel.hidden = !active;
      panel.classList.toggle("active", active);
    });
    if (updateHash) {
      history.replaceState(null, "", `#${view}`);
      window.scrollTo({ top: 0, behavior: "auto" });
    }
    if (view === "feed") {
      renderFeed();
      ensureShardsForCurrentFilter();
    }
    if (view === "calendar") renderCalendar();
    if (view === "dossiers") {
      renderDossierList();
      renderDossierDetail();
    }
    if (view === "rules") renderRules();
  }

  function jumpToGid(gid) {
    const item = state.byGid.get(gid) || state.data.games.flatMap(recentFor).find(n => n.gid === gid);
    if (!item) return;
    if (!state.byGid.has(gid)) mergeArchiveItems([item]);
    state.selectedGid = gid;
    if (!filteredFeed().some((row) => row.gid === gid)) {
      state.range = item.date >= state.manifest.recent_cutoff ? 90 : 0;
      state.track = "all";
      state.game = item.slug;
      state.category = "all";
      state.query = "";
      state.limit = 40;
      syncFeedControls();
    }
    state.limit = Math.max(state.limit, filteredFeed().findIndex(row => row.gid === gid) + 1);
    showView("feed");
    focusArticle();
  }

  function openGameInFeed(slug) {
    const items = state.bySlug.get(slug) || [];
    state.range = 0;
    state.track = "all";
    state.category = "all";
    state.query = "";
    state.game = slug;
    state.limit = 40;
    state.selectedGid = items[0]?.gid || null;
    syncFeedControls();
    showView("feed");
  }

  function attachEvents() {
    bindCalendar();
    $("#shardStatus").addEventListener("click", e => {
      if (!e.target.closest("#retryShards")) return;
      state.failedShards.clear();
      renderFeedList();
      ensureShardsForCurrentFilter();
    });
    $("#backFeed").addEventListener("click", () => {
      const row = $("#feedList .selected") || $("#feedSearch");
      row.focus({ preventScroll: true });
      row.scrollIntoView({ block: "center" });
    });
    $$(".nav-tab").forEach((button) => button.addEventListener("click", () => showView(button.dataset.view)));
    $$("[data-view-link]").forEach((link) =>
      link.addEventListener("click", (event) => {
        event.preventDefault();
        showView(link.dataset.viewLink);
      })
    );

    $("#dateChips").addEventListener("click", (event) => {
      const button = event.target.closest("[data-range]");
      if (!button) return;
      state.range = Number(button.dataset.range);
      state.limit = 40;
      syncFeedControls();
      renderFeed();
      ensureShardsForCurrentFilter();
    });
    $("#feedSearch").addEventListener(
      "input",
      debounce((event) => {
        state.query = event.target.value;
        state.limit = 40;
        renderFeed();
        ensureShardsForCurrentFilter();
      })
    );
    $("#feedSearch").addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.target.value = "";
        state.query = "";
        state.limit = 40;
        renderFeed();
        event.target.blur();
      }
    });
    $("#feedTrack").addEventListener("change", (event) => {
      state.track = event.target.value;
      state.limit = 40;
      refreshGameOptions();
      renderFeed();
    });
    $("#feedGame").addEventListener("change", (event) => {
      state.game = event.target.value;
      state.limit = 40;
      renderFeed();
    });
    $("#feedCategory").addEventListener("change", (event) => {
      state.category = event.target.value;
      state.limit = 40;
      renderFeed();
    });
    $("#feedReset").addEventListener("click", () => {
      state.range = 30;
      state.track = "all";
      state.game = "all";
      state.category = "all";
      state.query = "";
      state.limit = 40;
      syncFeedControls();
      renderFeed();
    });
    $("#feedMore").addEventListener("click", () => {
      state.limit += 40;
      renderFeedList();
    });
    $("#exportCsv").addEventListener("click", (event) => exportCsv(event.currentTarget));
    $("#feedList").addEventListener("click", (event) => {
      const row = event.target.closest("[data-gid]");
      if (!row) return;
      state.selectedGid = row.dataset.gid;
      $$("#feedList [data-gid]").forEach(el => {
        el.classList.toggle("selected", el === row);
        el.setAttribute("aria-pressed", String(el === row));
      });
      renderFeedDetail();
      renderFeedContext();
      focusArticle();
    });
    $("#feedDetail").addEventListener("click", (event) => {
      const dossierButton = event.target.closest("[data-open-dossier]");
      if (dossierButton) {
        state.dossierSlug = dossierButton.dataset.openDossier;
        showView("dossiers");
        return;
      }
      const exportButton = event.target.closest("[data-export-one]");
      if (exportButton) exportBrief([exportButton.dataset.exportOne], exportButton);
    });
    $("#feedContext").addEventListener("click", (event) => {
      const dossierButton = event.target.closest("[data-open-dossier]");
      if (dossierButton) {
        state.dossierSlug = dossierButton.dataset.openDossier;
        showView("dossiers");
        return;
      }
      const peer = event.target.closest("[data-compare]");
      if (peer) {
        const game = gameBySlug(peer.dataset.compare);
        Object.assign(state.calendar, { slug: game.slug, track: game.track, category: "all", days: 30, bin: -1 });
        showView("calendar");
        return;
      }
      const pick = event.target.closest("[data-pick-gid]");
      if (pick) jumpToGid(pick.dataset.pickGid);
    });
    $("#dossierList").addEventListener("change", (event) => {
      const checkbox = event.target.closest("[data-brief-slug]");
      if (!checkbox) return;
      if (checkbox.checked) state.briefSlugs.add(checkbox.dataset.briefSlug);
      else state.briefSlugs.delete(checkbox.dataset.briefSlug);
      updateBriefActions();
    });
    $("#dossierList").addEventListener("click", (event) => {
      if (event.target.closest("input[type='checkbox']")) return;
      const button = event.target.closest("[data-dossier-slug]");
      if (!button) return;
      state.dossierSlug = button.dataset.dossierSlug;
      renderDossierList();
      renderDossierDetail();
      if (window.innerWidth <= 860) $("#dossierDetail").scrollIntoView({ block: "start" });
    });
    $("#dossierDetail").addEventListener("click", (event) => {
      const newsButton = event.target.closest("[data-open-gid]");
      if (newsButton) {
        jumpToGid(newsButton.dataset.openGid);
        return;
      }
      const feedButton = event.target.closest("[data-open-feed-game]");
      if (feedButton) {
        openGameInFeed(feedButton.dataset.openFeedGame);
        return;
      }
      const exportButton = event.target.closest("[data-export-one]");
      if (exportButton) exportBrief([exportButton.dataset.exportOne], exportButton);
    });
    $("#exportBrief").addEventListener("click", (event) => {
      const slugs = state.briefSlugs.size ? [...state.briefSlugs] : [state.dossierSlug];
      exportBrief(slugs, event.currentTarget);
    });
    document.addEventListener("keydown", (event) => {
      if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return;
      const tag = (event.target.tagName || "").toLowerCase();
      if (["input", "textarea", "select"].includes(tag) || event.target.isContentEditable) return;
      if (state.view !== "feed") return;
      event.preventDefault();
      $("#feedSearch").focus();
      $("#feedSearch").select();
    });
    window.addEventListener("hashchange", () => showView(viewFromHash(), false));
  }

  async function init() {
    try {
      const loaded = await loadData();
      state.data = loaded.data;
      state.manifest = loaded.manifest;
      state.archive = loaded.archive;
      buildMaps();
      populateStaticControls();
      state.track = "all";
      state.game = "all";
      state.category = "all";
      syncFeedControls();
      $("#headerStatus").textContent = `数据基准 ${state.data.cadence_reference_date}，${state.data.stats.games} 款游戏，${fmtInt(state.data.stats.news_items)} 条公告`;
      $("#navStatus").textContent = "公告日期按 UTC 统计";
      $("#feedSub").textContent = `${state.data.stats.tracks} 条赛道，${state.data.stats.games} 款游戏，官方公告 ${state.data.stats.first_news_date || "—"} 至 ${state.data.stats.latest_news_date || "—"}`;
      if (Number(state.data.stats.freshness_days) > 2) $("#freshnessDot").classList.add("stale");
      attachEvents();
      state.ready = true;
      document.documentElement.dataset.ready = "1";
      showView(viewFromHash(), false);
    } catch (error) {
      $("#feedMain").innerHTML = `<div class="error-box">数据载入失败：${esc(error.message)}。请刷新页面或检查 data.json。</div>`;
      document.documentElement.dataset.ready = "error";
    }
  }

  init();
})();
