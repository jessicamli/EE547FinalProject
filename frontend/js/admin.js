"use strict";

const viewInput = document.querySelector("#feedback-view");
const refreshButton = document.querySelector("#refresh-button");
const previousButton = document.querySelector("#previous-button");
const nextButton = document.querySelector("#next-button");
const message = document.querySelector("#admin-message");
const list = document.querySelector("#feedback-list");

const pageSize = 20;
let offset = 0;
let loading = false;

function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function field(container, label, value) {
  container.append(
    element("dt", label),
    element("dd", value == null || value === "" ? "Not available" : String(value))
  );
}

function renderItem(item) {
  const card = element("article");
  card.className = "match-card";

  const food = item.food_item || {};
  const feedback = item.consumer_feedback || {};

  card.append(element("h2", food.product_name || "Product"));

  const fields = element("dl");
  field(fields, "Brand", food.brand);
  field(fields, "Package size", food.package_size);
  field(fields, "Product lot", food.lot_code);
  field(fields, "Recall number", item.recall_number);
  field(fields, "Recall description", item.product_description);
  field(fields, "Consumer assessment", feedback.status);
  field(fields, "Consumer explanation", feedback.note);
  field(fields, "Submitted at", feedback.submitted_at);
  field(fields, "Review status", item.review_status);
  field(fields, "Review notes", item.review_note);

  const link = element("a", "Open results and review");
  link.href = `./matches.html?run_id=${encodeURIComponent(item.run_id)}`;

  card.append(fields, link);
  list.append(card);
}

async function loadFeedback() {
  if (loading) return;
  loading = true;

  refreshButton.disabled = true;
  viewInput.disabled = true;
  previousButton.disabled = true;
  nextButton.disabled = true;
  list.replaceChildren();
  message.className = "";
  message.textContent = "Loading feedback...";

  try {
    const params = new URLSearchParams({
      view: viewInput.value,
      limit: String(pageSize),
      offset: String(offset),
    });

    const response = await fetch(`/matching-runs/admin/feedback?${params}`, {
      headers: { Accept: "application/json" },
    });

    const data = await response.json().catch(() => null);

    if (response.status === 401) {
      throw new Error("Please log in with an administrator account first.");
    }

    if (response.status === 403) {
      throw new Error("This page is available to administrators only.");
    }

    if (!response.ok) {
      throw new Error(
        typeof data?.detail === "string"
          ? data.detail
          : `Unable to load feedback (HTTP ${response.status}).`
      );
    }

    if (!Array.isArray(data?.items)) {
      throw new Error("The server returned an unexpected response.");
    }

    data.items.forEach(renderItem);

    message.textContent = data.items.length
      ? `Showing ${offset + 1}–${offset + data.items.length}.`
      : "No feedback in this view.";

    previousButton.disabled = offset === 0;
    nextButton.disabled = !data.has_more;
  } catch (error) {
    message.className = "error";
    message.textContent = error.message;
  } finally {
    refreshButton.disabled = false;
    viewInput.disabled = false;
    loading = false;
  }
}

refreshButton.addEventListener("click", () => {
  offset = 0;
  loadFeedback();
});

viewInput.addEventListener("change", () => {
  offset = 0;
  loadFeedback();
});

previousButton.addEventListener("click", () => {
  offset = Math.max(0, offset - pageSize);
  loadFeedback();
});

nextButton.addEventListener("click", () => {
  offset += pageSize;
  loadFeedback();
});

loadFeedback();