"use strict";

// Connect the barcode inputs on index.html to the product lookup
// EDITING NOTE: Saving and editing food items will be added here next!!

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

  // Step 3: add source and link to the full record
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

  window.attachMatchingForm(productResult, product);

  productResult.hidden = false;
}

// Looking up a barcode (typed, photo, or camera)
async function runLookup(rawText) { // async for waiting backend response
  // Step 1: clean and validate before calling the backend
  // Let user cbeck by also putting the cleaned digits in the input
  const barcode = cleanBarcode(rawText);
  barcodeInput.value = barcode;
  productResult.hidden = true; // Hide any old result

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