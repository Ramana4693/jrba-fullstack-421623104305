import os

os.environ["DATABASE_PATH"] = "test_arena.db"   # tests use their own database
import pytest

import app as arena
import pricing


@pytest.fixture
def client():
    arena.init_db()                              # fresh tables + seed data for every test
    return arena.app.test_client()


def login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_quote_weekday_morning():
    assert pricing.quote(400, "2026-12-14", 7, 1)["total"] == 472


def test_courts_list_and_sport_filter(client):
    data = client.get("/api/courts").get_json()
    assert data["count"] == 5
    assert [c["id"] for c in data["courts"]] == [1, 2, 3, 4, 5]
    assert client.get("/api/courts?sport=badminton").get_json()["count"] == 2


def test_inactive_or_missing_court_is_404(client):
    response = client.get("/api/courts/6")
    assert response.status_code == 404
    assert response.get_json() == {"error": "Court not found"}
    assert client.get("/api/courts/1").get_json()["name"] == "Turf A (5-a-side)"


def test_slots_show_booked_hours_and_cancelled_are_free(client):
    slots = client.get("/api/courts/1/slots?date=2026-12-12").get_json()["slots"]
    assert len(slots) == 16
    assert [s["hour"] for s in slots if not s["available"]] == [18, 19, 20]
    free = client.get("/api/courts/2/slots?date=2026-12-13").get_json()["slots"]
    assert all(s["available"] for s in free)


def test_slots_bad_date_is_400(client):
    response = client.get("/api/courts/1/slots?date=2026-02-30")
    assert response.status_code == 400
    assert "date" in response.get_json()["details"]
    assert client.get("/api/courts/1/slots").status_code == 400


def test_unknown_url_and_wrong_method_return_json(client):
    assert client.get("/api/nothing").get_json() == {"error": "Not found"}
    response = client.delete("/api/courts")
    assert response.status_code == 405
    assert response.get_json() == {"error": "Method not allowed"}


def test_register_makes_customer_and_hides_hash(client):
    response = client.post("/api/auth/register", json={
        "name": "Test User", "email": "Test@Example.com", "password": "abcdefg1", "role": "staff"})
    assert response.status_code == 201
    user = response.get_json()["user"]
    assert user["role"] == "customer" and user["email"] == "test@example.com"
    assert "password_hash" not in user
    again = client.post("/api/auth/register", json={
        "name": "Other", "email": "test@example.com", "password": "abcdefg1"})
    assert again.status_code == 409


def test_login_wrong_email_and_wrong_password_look_the_same(client):
    wrong_pass = login(client, "arun@example.com", "wrong")
    wrong_mail = login(client, "nobody@example.com", "Arun@2026")
    assert wrong_pass.status_code == wrong_mail.status_code == 401
    assert wrong_pass.get_json() == wrong_mail.get_json()


def test_booking_needs_login(client):
    response = client.post("/api/bookings", json={
        "court_id": 3, "date": "2026-12-16", "start_hour": 10, "hours": 1})
    assert response.status_code == 401


def test_server_ignores_amount_sent_by_browser(client):
    login(client, "arun@example.com", "Arun@2026")
    response = client.post("/api/bookings", json={
        "court_id": 1, "date": "2026-12-12", "start_hour": 16, "hours": 2, "amount": 1})
    assert response.status_code == 201
    assert response.get_json()["amount"] == 3068


def test_overlapping_booking_is_409(client):
    login(client, "arun@example.com", "Arun@2026")
    for start, hours in [(19, 1), (16, 3)]:
        response = client.post("/api/bookings", json={
            "court_id": 1, "date": "2026-12-12", "start_hour": start, "hours": hours})
        assert response.status_code == 409
        assert response.get_json() == {"error": "Slot already booked"}


def test_booking_validation_lists_every_wrong_field(client):
    login(client, "arun@example.com", "Arun@2026")
    response = client.post("/api/bookings", json={
        "court_id": "1", "date": "12-12-2026", "start_hour": 5, "hours": 4})
    assert response.status_code == 400
    assert set(response.get_json()["details"]) == {"court_id", "date", "start_hour", "hours"}


def test_admin_list_is_staff_only(client):
    assert client.get("/api/admin/bookings?date=2026-12-12").status_code == 401
    login(client, "arun@example.com", "Arun@2026")
    assert client.get("/api/admin/bookings?date=2026-12-12").status_code == 403
    login(client, "nandhini@aadukalam.in", "Staff@2026")
    data = client.get("/api/admin/bookings?date=2026-12-12").get_json()
    assert data["count"] == 4 and "customer_name" in data["bookings"][0]


def test_quote_endpoint_weekday_morning(client):
    data = client.get("/api/quote?court_id=4&date=2026-12-14&start_hour=7&hours=1").get_json()
    assert data["total"] == 472 and data["lines"] == [{"hour": 7, "rate": 400}]


def test_peak_hours_start_at_18_00():
    assert pricing.is_peak(18) is True
    assert pricing.is_peak(17) is False
    assert pricing.quote(400, "2026-12-14", 18, 1)["lines"][0]["rate"] == 500


def test_quote_endpoint_matches_the_contract_example(client):
    data = client.get("/api/quote?court_id=1&date=2026-12-12&start_hour=18&hours=2").get_json()
    assert data == {"court_id": 1, "date": "2026-12-12", "start_hour": 18, "hours": 2,
                    "lines": [{"hour": 18, "rate": 1600}, {"hour": 19, "rate": 1600}],
                    "subtotal": 3200, "gst": 576, "total": 3776}


def test_nine_pm_slot_can_be_booked_but_not_past_closing(client):
    assert pricing.check_slot(21, 1) is None
    assert pricing.check_slot(19, 3) is None
    assert pricing.check_slot(20, 3) == "Arena closes at 22:00"
    data = client.get("/api/quote?court_id=4&date=2026-12-15&start_hour=21&hours=1").get_json()
    assert data["total"] == 590
    late = client.get("/api/quote?court_id=3&date=2026-12-14&start_hour=20&hours=3")
    assert late.status_code == 400 and late.get_json()["details"] == {"slot": "Arena closes at 22:00"}


def test_gst_rounds_half_rupee_up():
    result = pricing.quote(300, "2026-12-14", 19, 1)      # Cricket Net, Monday 7 PM
    assert (result["subtotal"], result["gst"], result["total"]) == (375, 68, 443)
    assert pricing.quote(400, "2026-12-14", 17, 2)["total"] == 1062
