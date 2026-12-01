"use strict"; // For reporting common mistakes as errors

// Shared helpers for talking to the FastAPI backend.
// Login cookie sent automatically 

// An error that carries the HTTP status so pages can react to it
class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

// Send a request and return the JSON body, or throw an ApiError
async function apiRequest(path, options = {}) {
  let response;

  // Step 1: send the request
  try {
    response = await fetch(path, {
      ...options,
      headers: { Accept: "application/json", ...(options.headers || {}) },
    });
  } catch (error) {
    throw new ApiError(
      "Cannot reach the server. Check that the backend is running.",
      0
    );
  }

  // Step 2: read the JSON body (error responses also send JSON)
  let data = null;
  try {
    data = await response.json();
  } catch (error) {
    data = null;
  }

  // Step 3: turn non-2xx responses into an error with the backend's message
  if (!response.ok) {
    const message =
      data && typeof data.detail === "string"
        ? data.detail
        : `Request failed (HTTP ${response.status}).`;
    throw new ApiError(message, response.status);
  }

  return data;
}

// Look up one barcode in Open Food Facts through our backend
function lookupProduct(barcode) {
  return apiRequest(`/products/${encodeURIComponent(barcode)}`);
}

// Send JSON to the backend (for POST requests with a body)
function sendJson(path, method, body) {
  return apiRequest(path, {
    method: method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body), // JS object -> JSON text
  });
}

// Accounts (see backend/app/api/auth.py)
// Each returns {id, email, role} for the logged-in user
function registerAccount(email, password) {
  return sendJson("/auth/register", "POST", { email: email, password: password });
}

function logIn(email, password) {
  return sendJson("/auth/login", "POST", { email: email, password: password });
}

function logOut() {
  return apiRequest("/auth/logout", { method: "POST" });
}

// Throws an ApiError if nobody is logged in
function getCurrentUser() {
  return apiRequest("/auth/me");
}

// Digital pantry (see backend/app/api/food_items.py)
// Returns a list of the current user's saved items
function getFoodItems() {
  return apiRequest("/food-items");
}

// item: {barcode, product_name, brand, package_size}
// Returns the saved item plus matching_job (the recall check started for it)
function addFoodItem(item) {
  return sendJson("/food-items", "POST", item);
}

// Edit a saved item and re-check recalls if matching fields changed
// fields: {product_name, brand, package_size, lot_code, best_by_date}
// Returns the updated item plus matching_job (null if nothing to re-check)
function updateFoodItem(itemId, fields) {
  return sendJson(`/food-items/${encodeURIComponent(itemId)}`, "PATCH", fields);
}

function deleteFoodItem(itemId) {
  return apiRequest(`/food-items/${encodeURIComponent(itemId)}`, { method: "DELETE" });
}
