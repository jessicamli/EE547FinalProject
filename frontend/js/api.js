"use strict"; // For reporting common mistakes as errors

// Shared helpers for talking to the FastAPI backend.
// Authentication (session cookies) will be added here later.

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