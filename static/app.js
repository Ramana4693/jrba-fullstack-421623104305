// app.js - booking page logic (plain JavaScript, relative API URLs only)
// AI-assisted (Claude), checked by me - see AI_Log
"use strict";

const $ = (id) => document.getElementById(id);
const state = { user: null, selectedHour: null, slotsToken: 0, quoteToken: 0 };

class ApiError extends Error {
  constructor(message, status, details) {
    super(message);
    this.status = status;
    this.details = details || null;
  }
}

// One helper for every call: JSON in, JSON out, clear errors for a bad status or no network
async function api(path, method, body) {
  const options = { method: method || "GET", headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch (e) {
    throw new ApiError("Cannot reach the server. Please check your connection and try again.", 0);
  }
  let data = null;
  try {
    data = await response.json();
  } catch (e) {
    data = null; // the server sent something that is not JSON
  }
  if (!response.ok) {
    const message = data && data.error ? data.error : "Something went wrong (status " + response.status + ")";
    throw new ApiError(message, response.status, data && data.details);
  }
  return data;
}

function describeError(err) {
  let text = err && err.message ? err.message : "Something went wrong";
  if (err && err.details) {
    text += ": " + Object.values(err.details).join("; ");
  }
  return text;
}

function showMessage(text, isError) {
  const box = $("message");
  box.textContent = text;
  box.className = isError ? "error" : "success";
}

// ------------------------------------------------------------- courts and slots
async function loadCourts() {
  try {
    const data = await api("/api/courts");
    const select = $("court-select");
    select.textContent = "";
    data.courts.forEach((court) => {
      const option = document.createElement("option");
      option.value = court.id;
      option.textContent = court.name + " – " + formatRupees(court.price_per_hour) + "/hour";
      select.appendChild(option);
    });
  } catch (err) {
    showMessage(describeError(err), true);
  }
}

async function loadSlots() {
  const box = $("slots");
  const courtId = $("court-select").value;
  const day = $("date-input").value;
  state.selectedHour = null;
  updateQuote();
  if (!courtId || !day) {
    box.textContent = "";
    return;
  }
  const token = ++state.slotsToken;
  box.textContent = "Loading…";
  try {
    const data = await api("/api/courts/" + encodeURIComponent(courtId) + "/slots?date=" + encodeURIComponent(day));
    if (token !== state.slotsToken) return; // a newer request replaced this one
    renderSlots(data.slots);
  } catch (err) {
    if (token !== state.slotsToken) return;
    box.textContent = "";
    showMessage(describeError(err), true);
  }
}

function renderSlots(slots) {
  const box = $("slots");
  box.textContent = "";
  slots.forEach((slot) => {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.hour = slot.hour;
    button.className = slot.available ? "available" : "booked";
    button.textContent = slotLabel(slot.hour);
    button.disabled = !slot.available;
    button.addEventListener("click", () => selectSlot(slot.hour));
    box.appendChild(button);
  });
}

function selectSlot(hour) {
  state.selectedHour = hour;
  document.querySelectorAll("#slots button").forEach((b) => {
    b.classList.toggle("selected", Number(b.dataset.hour) === hour);
  });
  updateQuote();
}

async function updateQuote() {
  const box = $("quote");
  if (state.selectedHour === null) {
    box.textContent = "Select a slot to see the price.";
    return;
  }
  const token = ++state.quoteToken;
  const url = buildQuoteUrl($("court-select").value, $("date-input").value, state.selectedHour, $("hours-select").value);
  box.textContent = "Loading…";
  try {
    const quote = await api(url);
    if (token === state.quoteToken) box.textContent = quoteSummary(quote);
  } catch (err) {
    if (token === state.quoteToken) box.textContent = describeError(err);
  }
}

// ----------------------------------------------------------------- login state
function showUser(user) {
  state.user = user;
  const loggedIn = user !== null;
  $("user-box").hidden = !loggedIn;
  $("login-form").hidden = loggedIn;
  $("register-form").hidden = loggedIn;
  $("bookings-card").hidden = !loggedIn;
  $("user-info").textContent = loggedIn ? "Logged in as " + user.name : "";
  if (loggedIn) {
    loadMyBookings();
  } else {
    $("my-bookings").textContent = "";
  }
}

async function checkLogin() {
  try {
    const data = await api("/api/auth/me");
    showUser(data.user);
  } catch (err) {
    showUser(null); // 401 just means nobody is logged in
  }
}

async function submitLogin(event) {
  event.preventDefault();
  try {
    const data = await api("/api/auth/login", "POST", {
      email: $("login-email").value,
      password: $("login-password").value,
    });
    $("login-password").value = "";
    showUser(data.user);
    showMessage("Welcome back, " + data.user.name + ".", false);
  } catch (err) {
    showMessage(describeError(err), true);
  }
}

async function submitRegister(event) {
  event.preventDefault();
  try {
    const data = await api("/api/auth/register", "POST", {
      name: $("reg-name").value,
      email: $("reg-email").value,
      password: $("reg-password").value,
    });
    $("register-form").reset();
    showUser(data.user);
    showMessage("Account created. You are logged in.", false);
  } catch (err) {
    showMessage(describeError(err), true);
  }
}

async function submitLogout() {
  try {
    await api("/api/auth/logout", "POST", {});
    showUser(null);
    showMessage("You have logged out.", false);
  } catch (err) {
    showMessage(describeError(err), true);
  }
}

// -------------------------------------------------------------------- bookings
async function bookSelected() {
  if (!state.user) {
    showMessage("Please log in or register to book.", true);
    return;
  }
  if (state.selectedHour === null) {
    showMessage("Please select a time slot first.", true);
    return;
  }
  try {
    // the browser sends NO amount - the server works out the price
    const booking = await api("/api/bookings", "POST", {
      court_id: Number($("court-select").value),
      date: $("date-input").value,
      start_hour: state.selectedHour,
      hours: Number($("hours-select").value),
    });
    showMessage("Booked! Booking #" + booking.id + " – " + formatRupees(booking.amount), false);
    await loadSlots();
    await loadMyBookings();
  } catch (err) {
    if (err.status === 401) showUser(null);
    showMessage(describeError(err), true);
  }
}

async function loadMyBookings() {
  const list = $("my-bookings");
  try {
    const data = await api("/api/bookings/mine");
    list.textContent = "";
    if (data.bookings.length === 0) {
      const empty = document.createElement("li");
      empty.textContent = "You have no bookings yet.";
      list.appendChild(empty);
    }
    data.bookings.forEach((b) => {
      const item = document.createElement("li");
      item.dataset.id = b.id;
      if (b.status === "cancelled") item.classList.add("cancelled");
      const text = document.createElement("span");
      text.textContent = "#" + b.id + " " + b.court_name + ", " + b.play_date + ", " +
        slotLabel(b.start_hour) + " (" + b.hours + " h) – " + formatRupees(b.amount) + " – " + b.status;
      item.appendChild(text);
      if (b.status === "booked") {
        const cancel = document.createElement("button");
        cancel.type = "button";
        cancel.className = "cancel-btn";
        cancel.textContent = "Cancel";
        cancel.addEventListener("click", () => cancelBooking(b.id));
        item.appendChild(cancel);
      }
      list.appendChild(item);
    });
  } catch (err) {
    if (err.status === 401) {
      showUser(null);
    } else {
      showMessage(describeError(err), true);
    }
  }
}

async function cancelBooking(id) {
  try {
    await api("/api/bookings/" + encodeURIComponent(id) + "/cancel", "POST", {});
    showMessage("Booking #" + id + " cancelled.", false);
    await loadSlots();
    await loadMyBookings();
  } catch (err) {
    showMessage(describeError(err), true);
  }
}

// ------------------------------------------------------------------------ start
async function init() {
  $("login-form").addEventListener("submit", submitLogin);
  $("register-form").addEventListener("submit", submitRegister);
  $("logout-btn").addEventListener("click", submitLogout);
  $("book-btn").addEventListener("click", bookSelected);
  $("court-select").addEventListener("change", loadSlots);
  $("date-input").addEventListener("change", loadSlots);
  $("hours-select").addEventListener("change", updateQuote);
  $("date-input").value = todayISO();
  await loadCourts();
  await loadSlots();
  await checkLogin();
}

document.addEventListener("DOMContentLoaded", init);
