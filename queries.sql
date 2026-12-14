-- Q1: active courts, most expensive first (ties by id)
SELECT id, name, sport, price_per_hour
FROM courts
WHERE is_active = 1
ORDER BY price_per_hour DESC, id;

-- Q2: booked bookings on 2026-12-12 with court and customer names
SELECT b.id, c.name AS court_name, u.name AS customer_name, b.start_hour, b.hours
FROM bookings b
JOIN courts c ON c.id = b.court_id
JOIN users u ON u.id = b.user_id
WHERE b.status = 'booked' AND b.play_date = '2026-12-12'
ORDER BY c.id, b.start_hour;

-- Q3: every active court with its booked count and revenue (the status test is in the ON clause so courts with no booked bookings stay in the result)
SELECT c.name AS court_name,
       COUNT(b.id) AS bookings,
       COALESCE(SUM(b.amount), 0) AS revenue
FROM courts c
LEFT JOIN bookings b ON b.court_id = c.id AND b.status = 'booked'
WHERE c.is_active = 1
GROUP BY c.id
ORDER BY revenue DESC;

-- Q4: customers with at least one booked booking, highest spender first
SELECT u.name, COUNT(b.id) AS bookings, SUM(b.amount) AS total_spent
FROM users u
JOIN bookings b ON b.user_id = u.id
WHERE b.status = 'booked' AND u.role = 'customer'
GROUP BY u.id
ORDER BY total_spent DESC;

-- Q5: clash check - booked bookings on court 1 on 2026-12-12 overlapping 19:00-21:00
-- (each one starts before the other ends)
SELECT id, start_hour, hours
FROM bookings
WHERE status = 'booked'
  AND court_id = 1
  AND play_date = '2026-12-12'
  AND start_hour < 21
  AND start_hour + hours > 19
ORDER BY start_hour;
