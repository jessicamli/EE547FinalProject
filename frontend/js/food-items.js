"use strict";

// Connect the barcode inputs on index.html to the product lookup & show/add to/delete from digital list
// Find the page elements we need
// document.querySelector("#id") finds the element with that id in index.html.

// Scan section
const photoInput = document.querySelector("#photo-input"); // Hidden file input
const photoPreview = document.querySelector("#photo-preview"); // <img> for the photo
const cameraButton = document.querySelector("#camera-button"); // "Scan with camera"
const stopCameraButton = document.querySelector("#stop-camera-button"); // "Stop camera"
const cameraPreview = document.querySelector("#camera-preview"); // <video> for the feed
const scanMessage = document.querySelector("#scan-message"); // Scan status text

// Typed barcode form and results
const barcodeForm = document.querySelector("#barcode-form");
const barcodeInput = document.querySelector("#barcode-input");
const lookupButton = document.querySelector("#lookup-button");
const lookupMessage = document.querySelector("#message"); // lookup status text
const productResult = document.querySelector("#product-result"); // product details panel

// Manual entry (for products Open Food Facts doesn't have)
const manualButton = document.querySelector("#manual-button"); // "Enter details manually"
const manualEntry = document.querySelector("#manual-entry"); // the manual entry panel
const manualForm = document.querySelector("#manual-form");
const manualBarcode = document.querySelector("#manual-barcode");
const manualName = document.querySelector("#manual-name");
const manualBrand = document.querySelector("#manual-brand");
const manualSize = document.querySelector("#manual-size");
const manualSaveButton = document.querySelector("#manual-save-button");
const manualCancelButton = document.querySelector("#manual-cancel-button");
const manualMessage = document.querySelector("#manual-message");

// Logged-in user and pantry
const userEmail = document.querySelector("#user-email"); // "Logged in as ..."
const logoutButton = document.querySelector("#logout-button");
const pantryMessage = document.querySelector("#pantry-message"); // pantry status text
const pantryList = document.querySelector("#pantry-list"); // <ul> of saved items

// The current user's saved items (filled by loadPantry)
let pantryItems = [];

// Message to show under an item after it is saved or edited, by item id
let itemNotices = {};

// Display helpers
// Show "Not available" for missing values (null, undefined, or empty text).
function showValue(value) {
  if (value === null || value === undefined || String(value).trim() === "") {
    return "Not available";
  }
  return String(value);
}

// Create an element (ex. makeElement("h2", "Nutella") -> <h2>Nutella</h2>)
function makeElement(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) {
    element.textContent = text;
  }
  if (className) {
    element.className = className;
  }
  return element;
}

// Add one label/value pair to a <dl> list:
// <dt>Brand</dt><dd>Ferrero</dd>
function addRow(list, label, value) {
  list.append(makeElement("dt", label), makeElement("dd", showValue(value)));
}

// Set a status message. isError turns the text red (the "error" class in styles.css).
function setMessage(element, text, isError) {
  element.textContent = text;
  element.className = isError ? "error" : "";
}

// Showing product
function renderProduct(data) {
  const product = data.product;
  productResult.replaceChildren(); // Clear prev. result

  // Step 1: title and product photo (if Open Food Facts has one)
  productResult.append(
    makeElement("h2", showValue(product.product_name))
  );

  if (product.image_url) {
    const image = makeElement("img", undefined, "product-image");
    image.src = product.image_url;
    image.alt = `Package of ${showValue(product.product_name)}`; // Text for screen readers
    productResult.append(image);
  }

  // Step 2: the fields recall matching will use, extra details
  const fields = makeElement("dl");
  addRow(fields, "Barcode", `${data.barcode} (${data.barcode_type})`);
  addRow(fields, "Brand", product.brand);
  addRow(fields, "Package size", product.package_size);
  addRow(fields, "Categories", product.categories);
  addRow(fields, "Ingredients", product.ingredients);
  addRow(fields, "Allergens", product.allergens);
  addRow(fields, "Countries sold", product.countries);
  productResult.append(fields);

  // Step 3: "Add to my pantry" button (disabled if already saved)
  const addButton = makeElement("button", "Add to my pantry");
  addButton.type = "button";
  const addMessage = makeElement("p");
  addMessage.setAttribute("role", "status");

  if (isInPantry(data.barcode)) {
    addButton.textContent = "Already in your pantry";
    addButton.disabled = true;
  }

  addButton.addEventListener("click", () => addToPantry(data, addButton, addMessage));
  productResult.append(addButton, addMessage);

  // Step 4: add source and link to the full record
  const source = makeElement("p", "Source: ", "notice");
  const link = makeElement("a", "Open Food Facts");
  link.href = data.source_url;
  link.target = "_blank"; // open in a new tab
  link.rel = "noopener"; // security: the new tab cannot control this page
  source.append(link);
  source.append(
    ". Product details are added by volunteers and may be incomplete. " +
    "Check them against your package."
  );
  productResult.append(source);

  // Confirm details and check recalls form (matching-submit.js)
  window.attachMatchingForm(productResult, product);

  productResult.hidden = false; // Show panel
}

// Login check
// Send the user to the login page (not logged in, or session expired)
function goToLogin() {
  window.location.href = "login.html";
}

// Pantry
// The backend saves UPC-A (12 digits) as 13 digits with a leading 0,
// so compare barcodes the same way here
function standardBarcode(barcode) {
  return barcode.length === 12 ? "0" + barcode : barcode;
}

// True if this barcode is already in the user's pantry
function isInPantry(barcode) {
  const code = standardBarcode(barcode);
  return pantryItems.some((item) => item.barcode === code);
}

// Turn the matching job returned after saving/editing into a message
function matchingNotice(job, savedText) {
  if (!job) {
    return savedText;
  }
  if (job.status === "submission_unknown") {
    return `${savedText} The recall check could not be sent to the queue yet. ` +
      "Click \"View saved matches\" to resend it.";
  }
  return `${savedText} Recall check started. ` +
    "Click \"View saved matches\" to follow it.";
}
 
// Make one labelled text input for the edit form
function makeEditField(form, label, value, type, idPrefix) {
  const input = makeElement("input");
  input.type = type;
  input.id = `${idPrefix}-${label.toLowerCase().replace(/[^a-z]+/g, "-")}`;
  input.value = value || "";
 
  const fieldLabel = makeElement("label", label);
  fieldLabel.htmlFor = input.id; // Clicking the label focuses the input
 
  form.append(fieldLabel, input);
  return input;
}
 
// Build the hidden "Edit" form for one pantry item
function makeEditForm(item) {
  const form = makeElement("form", undefined, "edit-item-form");
  form.hidden = true; // Shown when "Edit" is clicked
  const idPrefix = `edit-${item.id}`;
 
  // Step 1: one input per editable field, filled with the saved values
  const nameInput = makeEditField(form, "Product name", item.product_name, "text", idPrefix);
  nameInput.required = true; // Matching needs a name
  const brandInput = makeEditField(form, "Brand", item.brand, "text", idPrefix);
  const sizeInput = makeEditField(form, "Package size", item.package_size, "text", idPrefix);
  const lotInput = makeEditField(form, "Lot code", item.lot_code, "text", idPrefix);
 
  // Same length limits as the backend (schemas.py FoodItemUpdate)
  nameInput.maxLength = 500;
  brandInput.maxLength = 300;
  sizeInput.maxLength = 200;
  lotInput.maxLength = 300;
  form.append(makeElement("p", "Printed on the package, often near the best-by date.", "hint"));
  const bestByInput = makeEditField(form, "Best-by date", item.best_by_date, "date", idPrefix);
 
  // Step 2: Save / Cancel buttons and a status line
  const buttons = makeElement("div", undefined, "button-row");
  const saveButton = makeElement("button", "Save changes");
  saveButton.type = "submit";
  const cancelButton = makeElement("button", "Cancel", "secondary");
  cancelButton.type = "button";
  buttons.append(saveButton, cancelButton);
 
  const formMessage = makeElement("p");
  formMessage.setAttribute("role", "status");
  form.append(buttons, formMessage);
 
  // Cancel: hide the form (the next redraw resets the values)
  cancelButton.addEventListener("click", () => {
    form.hidden = true;
  });
 
  // Step 3: send the changes; the backend re-checks recalls if needed
  form.addEventListener("submit", async (event) => {
    event.preventDefault(); // Stop the page from reloading
    saveButton.disabled = true;
    setMessage(formMessage, "Saving...", false);
 
    try {
      const result = await updateFoodItem(item.id, {
        product_name: nameInput.value,
        brand: brandInput.value,
        package_size: sizeInput.value,
        lot_code: lotInput.value,
        best_by_date: bestByInput.value || null, // Empty date box -> no date
      });
 
      // matching_job is null when no matching field changed
      itemNotices[item.id] = result.matching_job
        ? matchingNotice(result.matching_job, "Changes saved.")
        : "Changes saved. Nothing used for recall matching changed, so no new check was needed.";
      await loadPantry(); // Redraw the list with the new values
    } catch (error) {
      if (error.status === 401) {
        goToLogin();
        return;
      }
      setMessage(formMessage, error.message, true);
      saveButton.disabled = false;
    }
  });
 
  return form;
}

// Get the user's items from the backend and show them
async function loadPantry() {
  try {
    pantryItems = await getFoodItems();
    renderPantry();
  } catch (error) {
    if (error.status === 401) {
      goToLogin();
      return;
    }
    setMessage(pantryMessage, error.message, true);
  }
}

// Draw the pantry list from pantryItems
function renderPantry() {
  pantryList.replaceChildren(); // Clear the old list

  if (pantryItems.length === 0) {
    setMessage(pantryMessage, "Your pantry is empty. Scan or type a barcode to add a product.", false);
    return;
  }

  setMessage(pantryMessage, `${pantryItems.length} product(s) saved.`, false);

  for (const item of pantryItems) {
    const row = makeElement("li", undefined, "pantry-item");

    // Left side: name, then brand / size / barcode / date added
    const details = makeElement("div");
    details.append(makeElement("strong", item.product_name || "Unnamed product"));

    const extras = [
      item.brand,
      item.package_size,
      item.lot_code ? `Lot ${item.lot_code}` : null,
      item.best_by_date ? `Best by ${item.best_by_date}` : null,
      `Barcode ${item.barcode}`,
      `Added ${new Date(item.created_at).toLocaleDateString()}`,
    ].filter(Boolean); // Drop missing values
    details.append(makeElement("p", extras.join(" · "), "pantry-details"));

        // Actions for this saved product
    const actions = makeElement("div", undefined, "button-row");

    const checkButton = makeElement("button", "Check recalls");
    checkButton.type = "button";

    checkButton.addEventListener("click", () => {
      productResult.replaceChildren();

      productResult.append(
        makeElement("h2", item.product_name || "Saved product"),
        makeElement(
          "p",
          "Review this saved product's details before checking recalls."
        )
      );

      window.attachMatchingForm(productResult, item);

      productResult.hidden = false;
      productResult.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });

    const deleteButton = makeElement("button", "Delete", "secondary");
    deleteButton.type = "button";
    deleteButton.addEventListener("click", () =>
      removeFromPantry(item, deleteButton)
    );

    const resultsButton = makeElement("button", "View saved matches");
    resultsButton.type = "button";

    const resultsMessage = makeElement("p");
    resultsMessage.setAttribute("role", "status");
    resultsMessage.setAttribute("aria-live", "polite");

    resultsButton.addEventListener("click", () =>
      openSavedMatches(item, resultsButton, resultsMessage)
    );

    // Show the message from the last save/edit of this item, if any
    if (itemNotices[item.id]) {
      setMessage(resultsMessage, itemNotices[item.id], false);
    }
 
    // Edit: show/hide the form for changing details or adding a lot code
    const editForm = makeEditForm(item);
    const editButton = makeElement("button", "Edit", "secondary");
    editButton.type = "button";
    editButton.addEventListener("click", () => {
      editForm.hidden = !editForm.hidden;
    });
 
    details.append(resultsMessage, editForm);
    actions.append(checkButton, resultsButton, editButton, deleteButton);
    row.append(details, actions);
    pantryList.append(row);
  }
}

// Save the looked-up product to the pantry
async function addToPantry(data, button, message) {
  button.disabled = true;
  setMessage(message, "Saving...", false);

  try {
    // Only the shared food-item fields; lot code is asked for later if needed
    const saved = await addFoodItem({
      barcode: data.barcode,
      product_name: data.product.product_name,
      brand: data.product.brand,
      package_size: data.product.package_size,
    });
    button.textContent = "Added to your pantry";
    setMessage(message, "", false);

    // The backend starts a recall check right away (none if there is no product name)
    itemNotices[saved.id] = saved.matching_job
      ? matchingNotice(saved.matching_job, "Added.")
      : "Added. Add a product name with \"Edit\" so it can be checked against recalls.";
    
      await loadPantry(); // Refresh the list
  } catch (error) {
    if (error.status === 401) {
      goToLogin();
      return;
    }
    // e.g. 409 "This product is already in your pantry."
    setMessage(message, error.message, true);
    button.disabled = error.status === 409; // Keep disabled for duplicates
  }
}

// Delete one item after the user confirms
async function removeFromPantry(item, button) {
  const name = item.product_name || "this product";
  if (!window.confirm(`Remove ${name} from your pantry?`)) {
    return; // User cancelled
  }

  button.disabled = true;
  try {
    await deleteFoodItem(item.id);
    await loadPantry(); // Refresh the list
  } catch (error) {
    if (error.status === 401) {
      goToLogin();
      return;
    }
    setMessage(pantryMessage, error.message, true);
    button.disabled = false;
  }
}

// Manual entry
// Open the manual entry form, with the barcode filled in if we have one
function showManualEntry(barcode) {
  productResult.hidden = true; // Hide any old lookup result
  manualBarcode.value = barcode || "";
  setMessage(manualMessage, "", false);
  manualEntry.hidden = false;
 
  // Put the cursor where the user needs to type next
  if (manualBarcode.value) {
    manualName.focus();
  } else {
    manualBarcode.focus();
  }
}
 
// Close and clear the manual entry form
function hideManualEntry() {
  manualForm.reset(); // Empty every input
  setMessage(manualMessage, "", false);
  manualEntry.hidden = true;
}
 
// Save the typed-in product to the pantry (same endpoint as a looked-up product)
async function saveManualItem() {
  // Step 1: check the barcode and name before calling the backend
  const barcode = cleanBarcode(manualBarcode.value);
  manualBarcode.value = barcode;
 
  const problem = validateBarcode(barcode);
  if (problem) {
    setMessage(manualMessage, problem, true);
    manualBarcode.focus();
    return;
  }
 
  if (manualName.value.trim() === "") {
    setMessage(manualMessage, "Enter the product name so it can be checked against recalls.", true);
    manualName.focus();
    return;
  }
 
  // Step 2: save it; the backend starts a recall check right away
  manualSaveButton.disabled = true;
  setMessage(manualMessage, "Saving...", false);
 
  try {
    const saved = await addFoodItem({
      barcode: barcode,
      product_name: manualName.value,
      brand: manualBrand.value,
      package_size: manualSize.value,
    });
 
    // Step 3: close the form and show the new item in the pantry
    itemNotices[saved.id] = matchingNotice(saved.matching_job, "Added.");
    hideManualEntry();
    setMessage(lookupMessage, `Saved ${saved.product_name} to your pantry.`, false);
    await loadPantry();
  } catch (error) {
    if (error.status === 401) {
      goToLogin();
      return;
    }
    // e.g. 409 "This product is already in your pantry."
    setMessage(manualMessage, error.message, true);
  } finally {
    manualSaveButton.disabled = false;
  }
}

// Looking up a barcode (typed, photo, or camera)
async function runLookup(rawText) { // async for waiting backend response
  // Step 1: clean and validate before calling the backend
  // Let user cbeck by also putting the cleaned digits in the input
  const barcode = cleanBarcode(rawText);
  barcodeInput.value = barcode;
  productResult.hidden = true; // Hide any old result
  manualEntry.hidden = true; // Hide the manual form from a previous lookup

  const problem = validateBarcode(barcode);
  if (problem) {
    setMessage(lookupMessage, problem, true);
    barcodeInput.focus(); // Put the cursor back in the box to fix it
    return; // Stop: do not call the backend
  }

  // Step 2: call the backend and show progress
  // Disabling the button stops users from sending the same lookup twice
  lookupButton.disabled = true;
  setMessage(lookupMessage, "Looking up product...", false);

  try {
    // Wait for GET /products/<barcode> (see api.js)
    const data = await lookupProduct(barcode);
    renderProduct(data);
    setMessage(lookupMessage, "Product found. Check that these details match your package.", false);
  } catch (error) {
    // Step 3: show the backend's message (not found, rate limited, etc.)
    // api.js already turned the response into a friendly error.message
    setMessage(lookupMessage, error.message, true);

    // Not in Open Food Facts or Open Food Facts is down
    // open the manual form so the user can still save the product
    if (error.status === 404 || error.status === 502 || error.status === 503) {
      showManualEntry(barcode);
    }

  } finally {
    // Runs on success or error: turn the button back on
    lookupButton.disabled = false;
  }
}

// Called by both photo and camera scans once ZXing finds the digits
function handleScannedBarcode(digits) {
  setMessage(scanMessage, `Scanned ${digits}. Check the digits below.`, false);
  // Camera is off now, so show "Scan with camera" again
  stopCameraButton.hidden = true;
  cameraButton.hidden = false;
  runLookup(digits);
}

// Based on user interaction
// Typed barcode: runs when the user presses Enter or clicks "Look up product"
barcodeForm.addEventListener("submit", (event) => {
  event.preventDefault();   // stop the browser from reloading the page
  runLookup(barcodeInput.value);
});

// Photo taken or chosen: "change" fires when a file is selected
photoInput.addEventListener("change", async () => {
  const file = photoInput.files[0];   // the first (only) selected file
  if (!file) {
    return; // User cancelled
  }

  // Turn off the live camera if it was running
  stopCameraScan();
  stopCameraButton.hidden = true;
  cameraButton.hidden = false;
  setMessage(scanMessage, "Reading barcode from photo...", false);

  try {
    // Decode in the browser (barcode.js), then look up the digits
    const digits = await decodeBarcodePhoto(file, photoPreview);
    handleScannedBarcode(digits);
  } catch (error) {
    // No barcode found, or ZXing did not load
    setMessage(scanMessage, error.message, true);
  } finally {
    // Clear the input so choosing the same photo again still triggers "change"
    photoInput.value = "";
  }
});

// Live camera scan: "Scan with camera" button
cameraButton.addEventListener("click", async () => {
  // Hide the old photo and swap the Scan button for the Stop button
  photoPreview.hidden = true;
  setMessage(scanMessage, "Point the camera at the barcode...", false);
  cameraButton.hidden = true;
  stopCameraButton.hidden = false;

  try {
    // Opens the camera; handleScannedBarcode runs once a barcode is read
    await startCameraScan(cameraPreview, handleScannedBarcode);
  } catch (error) {
    // Usually: permission denied, no camera, or the page is not on HTTPS/localhost
    // Put everything back to how it was and explain
    stopCameraScan();
    stopCameraButton.hidden = true;
    cameraButton.hidden = false;
    setMessage(
      scanMessage,
      "Could not open the camera. Allow camera access, or take a photo instead.",
      true
    );
  }
});

// "Stop camera" button: turn the camera off without looking anything up
stopCameraButton.addEventListener("click", () => {
  stopCameraScan();
  stopCameraButton.hidden = true;
  cameraButton.hidden = false;
  setMessage(scanMessage, "", false); // Clear the scan message
});

// Manual entry buttons
// "Enter details manually": open the form with whatever barcode was typed
manualButton.addEventListener("click", () => {
  showManualEntry(cleanBarcode(barcodeInput.value));
});
 
// Save / Cancel on the manual form
manualForm.addEventListener("submit", (event) => {
  event.preventDefault(); // Stop the page from reloading
  saveManualItem();
});
 
manualCancelButton.addEventListener("click", hideManualEntry);

// Log out: end the session, then go to the login page
logoutButton.addEventListener("click", async () => {
  logoutButton.disabled = true;
  try {
    await logOut();
  } catch (error) {
    // Even if this fails, leave the page; the session expires on its own
  }
  goToLogin();
});

// When the page opens: make sure someone is logged in, then load their pantry
async function startPage() {
  try {
    const user = await getCurrentUser();
    userEmail.textContent = `Logged in as ${user.email}`;
    await loadPantry();
  } catch (error) {
    if (error.status === 401) {
      goToLogin(); // Not logged in
      return;
    }
    setMessage(pantryMessage, error.message, true);
  }
}

startPage();
async function openSavedMatches(item, button, message) {
  button.disabled = true;
  setMessage(message, "Checking saved matching results...", false);

  try {
    const response = await fetch(
      `/food-items/${encodeURIComponent(item.id)}/matching-job`,
      {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      }
    );

    if (response.status === 401) {
      goToLogin();
      return;
    }

    const data = await response.json().catch(() => null);

    if (!response.ok) {
      throw new Error(
        typeof data?.detail === "string"
          ? data.detail
          : `Unable to check results (HTTP ${response.status}).`
      );
    }

    if (!data || !Object.prototype.hasOwnProperty.call(data, "job")) {
      throw new Error("The server returned an unexpected response.");
    }

    const job = data.job;

    if (!job) {
      setMessage(
        message,
        "No saved matching task for this item yet. " +
          "Automatic checks will appear after the next recall refresh.",
        false
      );
      return;
    }

    if (job.status === "succeeded" && job.run_id) {
      window.location.href =
        `matches.html?run_id=${encodeURIComponent(job.run_id)}`;
      return;
    }

    if (job.status === "failed") {
      throw new Error(
        job.error_message || "The latest matching task failed."
      );
    }

    // Reuse the existing job-status display and polling on the home page.
    window.location.href =
      `index.html?job_id=${encodeURIComponent(job.job_id)}`;
  } catch (error) {
    setMessage(
      message,
      error instanceof TypeError
        ? "Cannot reach the backend. Check that it is running."
        : error.message,
      true
    );
  } finally {
    button.disabled = false;
  }
}

// Browse and search the recall records stored in the database.
(() => {
  const form = document.querySelector("#recall-search-form");
  if (!form) return;

  const input = document.querySelector("#recall-search-input");
  const searchButton = document.querySelector("#recall-search-button");
  const message = document.querySelector("#recall-search-message");
  const results = document.querySelector("#recall-search-results");
  const previous = document.querySelector("#recall-previous");
  const next = document.querySelector("#recall-next");

  const pageSize = 5;
  let offset = 0;
  let activeTerm = "";
  let hasMore = false;
  let loading = false;

  function renderRecall(record) {
    const card = makeElement("article", undefined, "match-card");

    card.append(
      makeElement(
        "h3",
        record.product_description || "Recall notice"
      )
    );

    const fields = makeElement("dl");
    addRow(fields, "Recall number", record.recall_number);
    addRow(fields, "Recalling firm", record.recalling_firm);
    addRow(fields, "Recall reason", record.reason_for_recall);
    addRow(fields, "Recall status", record.status);
    addRow(fields, "Report date", record.report_date);
    card.append(fields);

    const details = makeElement("details");
    details.append(makeElement("summary", "More details"));

    const extraFields = makeElement("dl");
    addRow(extraFields, "Classification", record.classification);
    addRow(extraFields, "Recall initiation date", record.recall_initiation_date);
    addRow(extraFields, "Lot information", record.code_info);
    addRow(extraFields, "Distribution", record.distribution_pattern);
    addRow(extraFields, "Source", record.source);

    details.append(extraFields);
    card.append(details);
    return card;
  }

  async function loadRecalls(requestedOffset, term) {
    if (loading) return;
    loading = true;

    searchButton.disabled = true;
    input.disabled = true;
    previous.disabled = true;
    next.disabled = true;
    setMessage(message, "Loading recalls...", false);

    try {
      const params = new URLSearchParams({
        q: term,
        limit: String(pageSize),
        offset: String(requestedOffset),
      });

      const response = await fetch(`/recalls?${params}`, {
        headers: { Accept: "application/json" },
      });

      const data = await response.json().catch(() => null);

      if (!response.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : `Unable to load recalls (HTTP ${response.status}).`
        );
      }

      if (!Array.isArray(data?.items)) {
        throw new Error("The server returned an unexpected response.");
      }

      const cards = data.items.map(renderRecall);
      results.replaceChildren(...cards);

      offset = requestedOffset;
      activeTerm = term;
      hasMore = data.has_more === true;

      setMessage(
        message,
        data.items.length
          ? `Showing records ${offset + 1}–${offset + data.items.length}.`
          : "No recall notices found for this search.",
        false
      );
    } catch (error) {
      setMessage(
        message,
        error instanceof TypeError
          ? "Cannot reach the backend. Check that it is running."
          : error.message,
        true
      );
    } finally {
      loading = false;
      searchButton.disabled = false;
      input.disabled = false;
      previous.disabled = offset === 0;
      next.disabled = !hasMore;
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    loadRecalls(0, input.value.trim());
  });

  previous.addEventListener("click", () => {
    loadRecalls(Math.max(0, offset - pageSize), activeTerm);
  });

  next.addEventListener("click", () => {
    loadRecalls(offset + pageSize, activeTerm);
  });

  loadRecalls(0, "");
})();