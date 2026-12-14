# Bugs fixed in the quote feature

The API contract is the source of truth: `GET /api/quote?court_id=&date=&start_hour=&hours=` returns
`lines`, `subtotal`, `gst` and `total`. I fixed the side that broke the contract and did not change the contract.

| # | Ticket | Side | Cause in the code | Fix | Test that proves it |
|---|--------|------|-------------------|-----|---------------------|
| 1 | T1 "Every quote says Validation failed" | client (breaks the contract) | `buildQuoteUrl` sent `start=` but the contract name is `start_hour`, so the server never saw a start hour and returned 400 | `static/quote.js`: parameter renamed to `start_hour` | `tests/quote.test.js` – "buildQuoteUrl uses the contract names…" |
| 2 | T2 "Total shows ₹NaN" | client (breaks the contract) | `quoteSummary` read `quote.total_amount`, which the API never sends (`undefined` → `NaN`) | `static/quote.js`: read `quote.total` | `tests/quote.test.js` – "quoteSummary reads the total field…" |
| 3 | T3 "6 PM weekday charged normal price" | server | `is_peak` used `hour > PEAK_FROM`, so 18:00 itself was not peak | `pricing.py`: `hour >= PEAK_FROM` | `tests/test_app.py` – `test_peak_hours_start_at_18_00`, `test_quote_endpoint_matches_the_contract_example` |
| 4 | T4 "Nobody can book the 9 PM slot" | server | `check_slot` used `start_hour + hours >= CLOSE_HOUR`, so a booking ending exactly at 22:00 was refused | `pricing.py`: `start_hour + hours > CLOSE_HOUR` | `tests/test_app.py` – `test_nine_pm_slot_can_be_booked_but_not_past_closing` |
| 5 | T5 "GST ₹67, accountant says ₹68" | server | `int(subtotal * 18 / 100)` cuts off decimals (67.5 → 67) instead of rounding .5 up | `pricing.py`: `(subtotal * GST_PERCENT + 50) // 100` (whole-number maths, no float error) | `tests/test_app.py` – `test_gst_rounds_half_rupee_up` |
| 6 | T6 "Date box shows yesterday after midnight" | client | `todayISO` used `toISOString()`, which is the UTC date; India is 5½ hours ahead | `static/quote.js`: add the IST offset (UTC+5:30) before taking the date, so it works on any device timezone | `tests/quote.test.js` – "todayISO gives the date in India (IST)…" |

Each fix is its own commit that starts with `Fix:` and contains the failing-then-passing test.
