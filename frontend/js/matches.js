"use strict";

const form = document.querySelector("#lookup-form");
const runInput = document.querySelector("#run-id");
const loadButton = document.querySelector("#load-button");
const message = document.querySelector("#message");
const summary = document.querySelector("#summary");
const results = document.querySelector("#results");

const statusLabels = {
  mentioned: "Text found",
  match: "Lot code matched",
  conflict: "Lot code differs — review required",
  unknown: "Unable to determine",
  missing_user_brand: "Brand not provided",
  missing_user_size: "Package size not provided",
  missing_user_lot: "Lot code not provided",
  missing_recall_lot: "Recall lot information unavailable",
  needs_review: "Needs review",
  confirmed: "Confirmed match",
  rejected: "Rejected match",
  partial: "Partial name overlap",
  missing_user_name: "Product name not provided",
};

function displayValue(value) {
  if (value === null || value === undefined) {
    return "Not available";
  }

  const text = String(value).trim();

  if (["", "none", "null", "n/a"].includes(text.toLowerCase())) {
    return "Not available";
  }

  return text;
}

function createElement(tag, text, className) {
  const element = document.createElement(tag);

  if (text !== undefined) {
    element.textContent = text;
  }

  if (className) {
    element.className = className;
  }

  return element;
}

function addField(list, label, value) {
  list.append(
    createElement("dt", label),
    createElement("dd", displayValue(value))
  );
}

function formatScore(value) {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toFixed(4)
    : "Not available";
}

function describeEvidence(evidence) {
  if (!evidence) {
    return "Not available";
  }

  const label = statusLabels[evidence.status] || "Review required";
  return evidence.explanation
    ? `${label}. ${evidence.explanation}`
    : label;
}

function renderSummary(data) {
  const food = data.food_item || {};

  summary.append(
    createElement("h2", "Your product")
  );

  const fields = createElement("dl");

  addField(fields, "Product", food.product_name);
  addField(fields, "Brand", food.brand);
  addField(fields, "Package size", food.package_size);
  addField(fields, "Lot code", food.lot_code);
  addField(fields, "Candidates", data.match_count);
  addField(fields, "Recalls compared", data.search_scope?.compared_count);
  addField(fields, "Recall status filter", data.search_scope?.status);

  summary.append(
    fields,
    createElement(
      "p",
      "These are recall candidates requiring verification. " +
      "Similarity and ranking scores are not recall probabilities.",
      "notice"
    )
  );

  summary.hidden = false;
}

function renderMatch(match, runId, viewerRole) {
  const card = createElement("article", undefined, "match-card");

  card.append(
    createElement(
      "span",
      statusLabels[match.review_status] || "Review required",
      "badge"
    ),
    createElement(
      "h2",
      `#${match.rank} · ${displayValue(match.product_description)}`
    )
  );

  const fields = createElement("dl");

  addField(fields, "Recall number", match.recall_number);
  addField(fields, "Recalling firm", match.recalling_firm);
  addField(fields, "Recall reason", match.reason_for_recall);
  addField(fields, "Classification", match.classification);
  addField(fields, "Recall status", match.status);
  addField(fields, "Recall lot details", match.code_info);
  addField(fields, "Text similarity", formatScore(match.similarity_score));
  addField(fields, "Ranking score", formatScore(match.ranking_score));

  addField(
    fields,
    "Product name evidence",
    describeEvidence(match.evidence?.product_name)
  );

  addField(
    fields,
    "Brand evidence",
    describeEvidence(match.evidence?.brand)
  );

  addField(
    fields,
    "Size evidence",
    describeEvidence(match.evidence?.package_size)
  );

  addField(
    fields,
    "Lot evidence",
    describeEvidence(match.evidence?.lot || match.lot_check)
  );

  card.append(fields);
    if (viewerRole === "admin") {
    const consumer = match.consumer_feedback;

    card.append(createElement("h3", "Consumer feedback"));

    const feedbackFields = createElement("dl");
    addField(feedbackFields, "Assessment", consumer?.status);
    addField(feedbackFields, "Explanation", consumer?.note);
    addField(feedbackFields, "Submitted at", consumer?.submitted_at);
    card.append(feedbackFields);

    addReviewForm(card, match, runId);
  } else {
    const reviewFields = createElement("dl");
    addField(reviewFields, "Administrator review notes", match.review_note);
    addField(reviewFields, "Reviewed at", match.reviewed_at);
    card.append(reviewFields);

    addFeedbackForm(card, match, runId);
  }
  results.append(card);
}

async function loadResults(runId) {
  summary.hidden = true;
  summary.replaceChildren();
  results.replaceChildren();
  message.className = "";

  if (!/^[0-9a-f]{32}$/.test(runId)) {
    message.textContent = "Please enter a valid 32-character Run ID.";
    message.className = "error";
    return;
  }

  loadButton.disabled = true;
  message.textContent = "Loading saved results...";

  try {
    const response = await fetch(
      `/matching-runs/${encodeURIComponent(runId)}/matches`,
      { headers: { Accept: "application/json" } }
    );

    if (!response.ok) {
      if (response.status === 404) {
        throw new Error("Run ID not found. Check the ID and try again.");
      }

      throw new Error(`Unable to load results (HTTP ${response.status}).`);
    }

    const data = await response.json();

    if (!Array.isArray(data.matches)) {
      throw new Error("The server returned an unexpected response.");
    }

    renderSummary(data);
    data.matches.forEach((match) =>
      renderMatch(match, data.run_id, data.viewer_role)
    );

    message.textContent = data.matches.length
      ? `Loaded ${data.matches.length} recall candidates.`
      : "This run has no saved candidates. This does not establish product safety.";

    const url = new URL(window.location.href);
    url.searchParams.set("run_id", runId);
    window.history.replaceState(null, "", url);
  } catch (error) {
    summary.hidden = true;
    summary.replaceChildren();
    results.replaceChildren();

    message.textContent =
      error instanceof TypeError
        ? "Cannot reach the server. Check that the backend is running."
        : error.message;

    message.className = "error";
  } finally {
    loadButton.disabled = false;
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  loadResults(runInput.value.trim());
});

const initialRunId = new URLSearchParams(window.location.search).get("run_id");

if (initialRunId) {
  runInput.value = initialRunId;
  loadResults(initialRunId.trim());
}

function addReviewForm(card, match, runId) {
  const reviewForm = createElement("form", undefined, "review-form");

  const statusId = `review-status-${match.match_id}`;
  const noteId = `review-note-${match.match_id}`;

  const heading = createElement("h3", "Manual review");

  const statusLabel = createElement("label", "Review status");
  statusLabel.htmlFor = statusId;

  const select = createElement("select");
  select.id = statusId;

  const options = [
    ["needs_review", "Needs review"],
    ["confirmed", "Confirmed match"],
    ["rejected", "Rejected match"],
  ];

  for (const [value, label] of options) {
    const option = createElement("option", label);
    option.value = value;
    select.append(option);
  }

  select.value = match.review_status || "needs_review";

  const noteLabel = createElement("label", "Review notes");
  noteLabel.htmlFor = noteId;

  const notes = createElement("textarea");
  notes.id = noteId;
  notes.rows = 3;
  notes.maxLength = 2000;
  notes.placeholder =
    "Explain your decision using the product and recall details.";
  notes.value = match.review_note || "";

  const button = createElement("button", "Save review");
  button.type = "submit";

  const feedback = createElement("p");
  feedback.setAttribute("role", "status");
  feedback.setAttribute("aria-live", "polite");

  if (match.reviewed_at) {
    feedback.textContent =
      `Last saved: ${new Date(match.reviewed_at).toLocaleString()}`;
  }

  reviewForm.append(
    heading,
    statusLabel,
    select,
    noteLabel,
    notes,
    button,
    feedback
  );

  reviewForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const reviewStatus = select.value;
    const reviewNote = notes.value.trim();

    feedback.className = "";

    if (reviewStatus !== "needs_review" && !reviewNote) {
      feedback.textContent =
        "Please explain why this candidate is confirmed or rejected.";
      feedback.className = "error";
      notes.focus();
      return;
    }

    button.disabled = true;
    select.disabled = true;
    notes.disabled = true;
    feedback.textContent = "Saving...";

    try {
      const response = await fetch(
        `/matching-runs/${encodeURIComponent(runId)}` +
        `/matches/${match.match_id}/review`,
        {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify({
            review_status: reviewStatus,
            review_note: reviewNote,
          }),
        }
      );

      if (!response.ok) {
        throw new Error(
          `Unable to save review (HTTP ${response.status}).`
        );
      }

      const saved = await response.json();

      match.review_status = saved.review_status;
      match.review_note = saved.review_note;
      match.reviewed_at = saved.reviewed_at;

      card.querySelector(".badge").textContent =
        statusLabels[saved.review_status] || "Review required";

      feedback.textContent =
        `Saved: ${new Date(saved.reviewed_at).toLocaleString()}`;
    } catch (error) {
      feedback.textContent =
        `${error.message} Reload the results to check whether it was saved.`;
      feedback.className = "error";
    } finally {
      button.disabled = false;
      select.disabled = false;
      notes.disabled = false;
    }
  });

  card.append(reviewForm);
}

function addFeedbackForm(card, match, runId) {
  const feedbackForm = createElement("form", undefined, "review-form");
  const saved = match.consumer_feedback || {};

  const heading = createElement("h3", "Your feedback");
  const hint = createElement(
    "p",
    "Compare the candidate with your package. Your feedback is separate " +
      "from the administrator's review."
  );

  const statusId = `feedback-status-${match.match_id}`;
  const noteId = `feedback-note-${match.match_id}`;

  const statusLabel = createElement("label", "Your assessment");
  statusLabel.htmlFor = statusId;

  const select = createElement("select");
  select.id = statusId;

  for (const [value, label] of [
    ["unsure", "I'm not sure"],
    ["possible_match", "This may match my product"],
    ["not_match", "This does not match my product"],
  ]) {
    const option = createElement("option", label);
    option.value = value;
    select.append(option);
  }

  select.value = saved.status || "unsure";

  const noteLabel = createElement("label", "Explanation");
  noteLabel.htmlFor = noteId;

  const notes = createElement("textarea");
  notes.id = noteId;
  notes.rows = 3;
  notes.maxLength = 2000;
  notes.required = true;
  notes.placeholder =
    "Explain using the product name, brand, size, or lot code.";
  notes.value = saved.note || "";

  const button = createElement("button", "Submit feedback");
  button.type = "submit";

  const message = createElement("p");
  message.setAttribute("role", "status");
  message.setAttribute("aria-live", "polite");

  if (saved.submitted_at) {
    message.textContent =
      `Last submitted: ${new Date(saved.submitted_at).toLocaleString()}`;
  }

  feedbackForm.append(
    heading,
    hint,
    statusLabel,
    select,
    noteLabel,
    notes,
    button,
    message
  );

  feedbackForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const note = notes.value.trim();
    message.className = "";

    if (!note) {
      message.textContent = "Please explain your feedback.";
      message.className = "error";
      notes.focus();
      return;
    }

    button.disabled = true;
    select.disabled = true;
    notes.disabled = true;
    message.textContent = "Saving feedback...";

    try {
      const response = await fetch(
        `/matching-runs/${encodeURIComponent(runId)}` +
          `/matches/${match.match_id}/feedback`,
        {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify({
            feedback_status: select.value,
            feedback_note: note,
          }),
        }
      );

      const data = await response.json().catch(() => null);

      if (!response.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : `Unable to save feedback (HTTP ${response.status}).`
        );
      }

      match.consumer_feedback = data.consumer_feedback;

      message.textContent =
        `Feedback saved: ${
          new Date(data.consumer_feedback.submitted_at).toLocaleString()
        }`;
    } catch (error) {
      message.textContent =
        `${error.message} Reload the results to check whether it was saved.`;
      message.className = "error";
    } finally {
      button.disabled = false;
      select.disabled = false;
      notes.disabled = false;
    }
  });

  card.append(feedbackForm);
}