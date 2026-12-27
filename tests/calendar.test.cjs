const {test} = require("node:test");
const assert = require("node:assert/strict");
const {compare, filesForRange, offset} = require("../gamepulse/web/assets/calendar.js");

test("equal windows, inclusive endpoints and no leakage across tracks/categories", () => {
  const end = "2024-03-01";
  for (const span of [7, 30]) {
    const items = [-1, 0, 1, span-1, span, 2*span-1, 2*span].map(delta =>
      ({date: offset(end,-delta), category: "活动", slug:"a"}));
    items.push({slug:"x", category:"活动", date:end}, {slug:"a",category:"其他",date:end});
    const {bins, rows, priorEnd, start} = compare([{slug:"b"},{slug:"a"}], items, end, span, "活动");
    assert.equal(offset(priorEnd,1), start);
    assert.equal(rows[0].total, 3);
    assert.equal(rows[0].previous, 2);
    assert.equal(rows[1].total, 0);
    assert.equal(rows[0].cells.flat().length, 3);
    assert.equal(bins[0].start,start);
    assert.equal(bins.at(-1).end,end);
    bins.slice(1).forEach((b,i)=>assert.equal(offset(bins[i].end,1),b.start));
  }
});
test("search within 90 days needs no yearly files, including New Year", () => {
  const files = ["2026","2025","2024","unknown"].map(year=>({year,file:year+".json"}));
  const needed = d=>filesForRange(files,"2026-01-10",d,"2025-10-13");
  for (const d of [7,30,90]) assert.deepEqual(needed(d), []);
  assert.deepEqual(needed(365),["2026.json","2025.json"]);
  assert.equal(needed(0).length,4);
});
test("published archive matches dashboard and both calendar windows for every title", () => {
  const data = require("../docs/data.json");
  const recent = require("../docs/data/news-shards/recent.json").items;
  const rows = compare(data.games, recent, data.cadence_reference_date, 30, "all").rows;
  for (const row of rows) {
    assert.equal(row.total, row.game.cadence.last_30d);
    const all = require("../docs/data/news/"+row.game.slug+".json").items;
    const start = offset(data.cadence_reference_date,-59);
    const priorEnd = offset(data.cadence_reference_date,-30);
    assert.equal(row.previous, all.filter(r=>r.date>=start && r.date<=priorEnd).length);
  }
});
