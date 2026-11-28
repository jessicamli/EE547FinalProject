"use strict";

(() => {
  const taskPanel = document.querySelector("#matching-task");
  let timer;
  let currentJobId;

  async function requestJSON(url, options = {}) {
    const response = await fetch(url, options);
    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        typeof data.detail === "string"
          ? data.detail
          : `Request failed (HTTP ${response.status}).`
      );
    }

    return data;
  }

  function rememberJob(jobId) {
    currentJobId = jobId;

    const url = new URL(window.location.href);
    url.searchParams.set("job_id", jobId);
    window.history.replaceState(null, "", url);
  }

  function showTask(task) {
    taskPanel.hidden = false;
    taskPanel.replaceChildren();

    const title = document.createElement("h2");
    title.textContent = "Recall matching";

    const labels = {
      queued: "Queued — waiting for the matching worker.",
      processing: "Processing — comparing your product with recalls.",
      retrying: "The previous attempt failed. Waiting for a retry.",
      succeeded: "Matching completed.",
      failed: "Matching failed after repeated attempts.",
      submission_unknown: "Queue submission could not be confirmed.",
    };

    const status = document.createElement("p");
    status.setAttribute("role", "status");
    status.textContent = labels[task.status] || task.status;

    const id = document.createElement("p");
    id.textContent = `Job ID: ${task.job_id}`;

    taskPanel.append(title, status, id);

    if (task.error_message) {
      const error = document.createElement("p");
      error.textContent = task.error_message;
      taskPanel.append(error);
    }

    if (task.status === "succeeded") {
      const link = document.createElement("a");
      link.textContent = "View matching results";
      link.href =
        `matches.html?run_id=${encodeURIComponent(task.run_id)}`;
      taskPanel.append(link);
    }

    if (["queued", "submission_unknown"].includes(task.status)) {
      const retry = document.createElement("button");
      retry.type = "button";
      retry.textContent = "Resend same task";

      retry.addEventListener("click", async () => {
        retry.disabled = true;

        try {
          await requestJSON(
            `/matching-jobs/${task.job_id}/retry-submission`,
            { method: "POST" }
          );
          trackJob(task.job_id);
        } catch (error) {
          status.textContent = error.message;
          retry.disabled = false;
        }
      });

      taskPanel.append(retry);
    }
  }

  async function trackJob(jobId) {
    clearTimeout(timer);
    rememberJob(jobId);

    try {
      const task = await requestJSON(`/matching-jobs/${jobId}`);

      if (currentJobId !== jobId) {
        return;
      }

      showTask(task);

      if (!["succeeded", "failed"].includes(task.status)) {
        timer = setTimeout(() => trackJob(jobId), 3000);
      }
    } catch (error) {
      taskPanel.hidden = false;
      taskPanel.replaceChildren();

      const message = document.createElement("p");
      message.textContent =
        `${error.message} You can retry checking this task.`;

      const retry = document.createElement("button");
      retry.type = "button";
      retry.textContent = "Check task again";
      retry.addEventListener("click", () => trackJob(jobId));

      taskPanel.append(message, retry);
    }
  }

  window.attachMatchingForm = (container, product) => {
    const form = document.createElement("form");
    form.className = "matching-submit-form";

    const heading = document.createElement("h3");
    heading.textContent = "Confirm details and check recalls";
    form.append(heading);

    const inputs = {};

    for (const [name, label, maximum] of [
      ["product_name", "Product name", 500],
      ["brand", "Brand", 300],
      ["package_size", "Package size", 200],
      ["lot_code", "Lot code (optional)", 300],
    ]) {
      const fieldLabel = document.createElement("label");
      const input = document.createElement("input");

      input.id = `matching-${name}`;
      input.name = name;
      input.type = "text";
      input.maxLength = maximum;
      input.value = product[name] || "";
      input.required = name === "product_name";

      fieldLabel.htmlFor = input.id;
      fieldLabel.textContent = label;

      inputs[name] = input;
      form.append(fieldLabel, input);
    }

    const confirmationLabel = document.createElement("label");
    const confirmation = document.createElement("input");
    confirmation.type = "checkbox";
    confirmation.required = true;

    confirmationLabel.append(
      confirmation,
      " I checked these details against my package."
    );

    const button = document.createElement("button");
    button.type = "submit";
    button.textContent = "Check recalls";

    const message = document.createElement("p");
    message.setAttribute("role", "status");

    form.append(confirmationLabel, button, message);

    // Keep this ID when retrying an uncertain submission.
    let requestBody = null;

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      button.disabled = true;

      if (!requestBody) {
        if (!inputs.product_name.value.trim()) {
          message.textContent = "Please enter a product name.";
          button.disabled = false;
          return;
        }

        requestBody = {
          job_id: crypto.randomUUID().replaceAll("-", ""),
        };

        for (const [name, input] of Object.entries(inputs)) {
          requestBody[name] = input.value.trim() || null;
          input.disabled = true;
        }

        confirmation.disabled = true;
      }

      rememberJob(requestBody.job_id);
      message.textContent = "Submitting matching task...";

      try {
        await requestJSON("/matching-jobs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(requestBody),
        });

        message.textContent =
          "Task recorded. Check its progress below.";
        trackJob(requestBody.job_id);
      } catch (error) {
        message.textContent =
          `${error.message} Click again to retry the same task.`;

        button.textContent = "Retry same submission";
        button.disabled = false;
      }
    });

    container.append(form);
  };

  const savedJobId = new URLSearchParams(
    window.location.search
  ).get("job_id");

  if (savedJobId && /^[0-9a-f]{32}$/.test(savedJobId)) {
    trackJob(savedJobId);
  }
})();