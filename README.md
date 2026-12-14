# Aadukalam Sports Arena – court booking app

**Live app:** https://REPLACE-WITH-YOUR-RENDER-LINK.onrender.com
(free hosting sleeps after ~15 minutes – the first visit can take about a minute; test bookings disappear when it restarts)

Customers register, log in, pick a court and a date, see free hours, get a price quote and book or cancel.
Staff can list every booking for a day. Built with Flask + sqlite3 (no ORM) and plain HTML/CSS/JavaScript.

## Run it on your computer

```
python -m venv .venv
.venv\Scripts\activate            # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python app.py                     # http://127.0.0.1:5000
python -m pytest                  # Python tests
node --test tests/quote.test.js   # JavaScript tests
```
The database `arena.db` is built automatically from `schema.sql` + `seed.sql` the first time the app starts
(delete the file to reset). Demo logins: `arun@example.com` / `Arun@2026`, staff `nandhini@aadukalam.in` / `Staff@2026`.

## Environment variables

| Name | Default | Meaning |
|------|---------|---------|
| `APP_ENV` | `development` | `production` turns on Secure cookies and refuses the default secret key |
| `SECRET_KEY` | `dev-only-secret` | Signs the login cookie. **Required in production** – set it on the host, never commit it |
| `DATABASE_PATH` | `arena.db` | Where the SQLite file lives |

## API endpoints

| Method and path | Login | What it does |
|-----------------|-------|--------------|
| GET `/api/health` | – | `{"status": "ok", "env": ...}` |
| GET `/api/courts?sport=` | – | Active courts (optional sport filter) |
| GET `/api/courts/<id>` | – | One active court |
| GET `/api/courts/<id>/slots?date=` | – | 16 hourly slots (6–21) with `available` |
| GET `/api/quote?court_id=&date=&start_hour=&hours=` | – | Price lines, subtotal, GST and total |
| POST `/api/auth/register` | – | Create a customer and log in |
| POST `/api/auth/login` | – | Log in |
| POST `/api/auth/logout` | – | Log out |
| GET `/api/auth/me` | yes | Current user |
| POST `/api/bookings` | yes | Book a slot (price calculated by the server) |
| GET `/api/bookings/mine` | yes | My bookings |
| POST `/api/bookings/<id>/cancel` | yes | Cancel (owner or staff) |
| GET `/api/admin/bookings?date=` | staff | All bookings on a date |

Bugs fixed in the quote feature are listed in [BUGS.md](BUGS.md).
