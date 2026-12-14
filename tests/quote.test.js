process.env.TZ = "Asia/Kolkata";   // the arena is in India - set this before any Date is used
const test = require("node:test");
const assert = require("node:assert");
const q = require("../static/quote.js");

test("slotLabel shows 12 PM for noon", () => {
  assert.strictEqual(q.slotLabel(12), "12 PM");
});

test("slotLabel shows AM and PM correctly", () => {
  assert.strictEqual(q.slotLabel(6), "6 AM");
  assert.strictEqual(q.slotLabel(18), "6 PM");
});

test("formatRupees uses Indian grouping", () => {
  assert.strictEqual(q.formatRupees(3540), "₹3,540");
  assert.strictEqual(q.formatRupees(125000), "₹1,25,000");
});

test("buildQuoteUrl uses the contract names court_id, date, start_hour, hours", () => {
  assert.strictEqual(
    q.buildQuoteUrl(1, "2026-12-12", 18, 2),
    "/api/quote?court_id=1&date=2026-12-12&start_hour=18&hours=2");
});

test("quoteSummary reads the total field from the API response", () => {
  const quote = { subtotal: 3200, gst: 576, total: 3776, lines: [{}, {}] };
  assert.strictEqual(q.quoteSummary(quote), "2 hours: ₹3,200 + GST ₹576 = ₹3,776");
  assert.strictEqual(q.quoteSummary({ subtotal: 375, gst: 68, total: 443, lines: [{}] }),
    "1 hour: ₹375 + GST ₹68 = ₹443");
});

test("todayISO gives the date in India (IST), not the UTC date", () => {
  assert.strictEqual(q.todayISO(new Date("2026-12-12T20:00:00Z")), "2026-12-13"); // 1:30 AM IST
  assert.strictEqual(q.todayISO(new Date("2026-12-12T10:00:00Z")), "2026-12-12");
});
