/* Daily windows include their reference date. No local-time conversion for Steam UTC dates. */
const PulseCalendar = (() => {
  "use strict";
  const offset = (date, days) =>
    new Date(Date.parse(date + "T00:00:00Z") + days * 86400000).toISOString().slice(0, 10);

  function compare(games, items, end, span, category) {
    if (![7, 30].includes(span)) throw new RangeError("Expected 7 or 30 days");
    const step = span === 30 ? 3 : 1;
    const start = offset(end, 1 - span);
    const priorStart = offset(start, -span);
    const priorEnd = offset(start, -1);
    const bins = Array.from({ length: span / step }, (_, i) => ({
      start: offset(start, i * step), end: offset(start, (i + 1) * step - 1),
    }));
    const rows = games.map(game => ({
      game, total: 0, previous: 0, cells: bins.map(() => []),
    }));
    const byGame = new Map(rows.map(row => [row.game.slug, row]));
    for (const item of items) {
      const row = byGame.get(item.slug);
      if (!row || !item.date || item.date < priorStart || item.date > end) continue;
      if (category !== "all" && item.category !== category) continue;
      if (item.date < start) {
        row.previous++;
      } else {
        const bin = bins.findIndex(b => item.date >= b.start && item.date <= b.end);
        if (bin < 0) continue;
        row.cells[bin].push(item);
        row.total++;
      }
    }
    rows.sort((a, b) => b.total - a.total || b.previous - a.previous);
    return { start, end, priorStart, priorEnd, bins, rows, step };
  }

  function filesForRange(shards, end, days, recentStart) {
    if (!days) return shards.map(s => s.file);
    const start = offset(end, 1 - days);
    if (recentStart && start >= recentStart) return [];
    return shards.filter(s => s.year >= start.slice(0, 4) && s.year <= end.slice(0, 4)).map(s => s.file);
  }

  return { compare, filesForRange, offset };
})();
if (typeof module !== "undefined") module.exports = PulseCalendar;
