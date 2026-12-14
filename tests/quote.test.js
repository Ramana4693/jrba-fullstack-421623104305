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
