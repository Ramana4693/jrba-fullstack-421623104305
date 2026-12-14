# Integration tests: a whole customer journey through the real Flask app (no mocks)
import os

os.environ["DATABASE_PATH"] = "test_arena.db"   # same test database as test_app.py
import pytest

import app as arena


@pytest.fixture
def client():
    arena.init_db()
    return arena.app.test_client()


def slot(client, court_id, date, hour):
    data = client.get(f"/api/courts/{court_id}/slots?date={date}").get_json()
    return next(s for s in data["slots"] if s["hour"] == hour)


def test_customer_journey(client):
    # register -> logged in straight away
    reg = client.post("/api/auth/register", json={
        "name": "Meena K", "email": "meena@example.com", "password": "Meena2026"})
    assert reg.status_code == 201

    # me
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.get_json()["user"]["email"] == "meena@example.com"

    # slots: 10 AM on court 3 is free
    assert slot(client, 3, "2026-12-16", 10)["available"] is True

    # book 2 hours (Wednesday, off-peak: 400 + 400 = 800, GST 144, total 944)
    booked = client.post("/api/bookings", json={
        "court_id": 3, "date": "2026-12-16", "start_hour": 10, "hours": 2})
    assert booked.status_code == 201
    booking = booked.get_json()
    assert booking["amount"] == 944 and booking["status"] == "booked"

    # both hours are now unavailable
    assert slot(client, 3, "2026-12-16", 10)["available"] is False
    assert slot(client, 3, "2026-12-16", 11)["available"] is False

    # my bookings lists it
    mine = client.get("/api/bookings/mine").get_json()
    assert mine["count"] == 1 and mine["bookings"][0]["id"] == booking["id"]

    # cancel -> the slot is free again
    cancelled = client.post(f"/api/bookings/{booking['id']}/cancel")
    assert cancelled.status_code == 200 and cancelled.get_json()["status"] == "cancelled"
    assert slot(client, 3, "2026-12-16", 10)["available"] is True

    # logout -> my bookings is 401
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/bookings/mine").status_code == 401


def test_customer_cannot_cancel_another_customers_booking(client):
    client.post("/api/auth/login", json={"email": "arun@example.com", "password": "Arun@2026"})
    response = client.post("/api/bookings/3/cancel")     # booking 3 belongs to Farhan
    assert response.status_code == 403
    assert response.get_json() == {"error": "Not your booking"}
    # and it is still booked
    client.post("/api/auth/login", json={"email": "farhan@example.com", "password": "Farhan@2026"})
    mine = client.get("/api/bookings/mine").get_json()["bookings"]
    assert next(b for b in mine if b["id"] == 3)["status"] == "booked"
