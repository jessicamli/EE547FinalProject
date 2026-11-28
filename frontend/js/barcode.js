"use strict"; 

// Barcode validation and in-browser decoding with ZXing.
// Only the decoded digits are sent to the backend, never the photo.

// Remove spaces and dashes
function cleanBarcode(text) {
  return text.replace(/[\s-]/g, "");
}

// Check the last digit with the GS1 rule used by both UPC-A and EAN-13
function hasValidCheckDigit(barcode) {
  const digits = barcode.split("").map(Number); // Turn string into numbers
  const checkDigit = digits.pop(); 

  let total = 0;
  // Walk from right to left so the weights go 3, 1, 3, 1, ...
  digits.reverse().forEach((digit, position) => {
    total += position % 2 === 0 ? digit * 3 : digit;
  });

  return checkDigit === (10 - (total % 10)) % 10;
}

// Return an error message, or null if the barcode looks valid
function validateBarcode(barcode) {
  if (!/^\d+$/.test(barcode)) {
    return "The barcode can only contain digits.";
  }
  if (barcode.length !== 12 && barcode.length !== 13) {
    return "Enter a 12-digit UPC-A or 13-digit EAN-13 barcode.";
  }
  if (!hasValidCheckDigit(barcode)) {
    return "The last digit does not match. Please check the barcode.";
  }
  return null;
}

// Build a ZXing reader that only looks for UPC-A and EAN-13 barcodes
function createBarcodeReader() {
  if (typeof ZXing === "undefined") { // If ZXing fails to load
    throw new Error("The barcode scanner did not load. Type the barcode instead.");
  }

  const hints = new Map(); // Settings to tell ZXing how to search
  hints.set(ZXing.DecodeHintType.POSSIBLE_FORMATS, [ // Only look for these two formats!
    ZXing.BarcodeFormat.UPC_A,
    ZXing.BarcodeFormat.EAN_13,
  ]);
  // Spend more effort on blurry or tilted photos
  hints.set(ZXing.DecodeHintType.TRY_HARDER, true);
  return new ZXing.BrowserMultiFormatReader(hints);
}

// Decode a barcode from a photo file. Resolves with the digits.
async function decodeBarcodePhoto(file, previewImage) {
  const reader = createBarcodeReader();

  // Show the photo so the user knows which image was read
  const imageUrl = URL.createObjectURL(file);
  previewImage.src = imageUrl;
  previewImage.hidden = false;

  try {
    const result = await reader.decodeFromImageUrl(imageUrl);
    return result.getText();
  } catch (error) {
    throw new Error(
      "No UPC-A or EAN-13 barcode found. Try a closer, well-lit photo, or type the digits."
    );
  } finally {
    reader.reset();
  }
}

// Live camera reader
let cameraReader = null;

// Scan live from the camera and call onFound(digits) once a barcode is read
async function startCameraScan(videoElement, onFound) {
  stopCameraScan();
  cameraReader = createBarcodeReader();
  videoElement.hidden = false;

  // Passing null for the device lets the browser choose (back camera on most phones)
  await cameraReader.decodeFromVideoDevice(null, videoElement, (result) => {
    // The callback runs on every frame; result is empty until a barcode is found
    if (result) {
      const digits = result.getText();
      stopCameraScan();
      onFound(digits);
    }
  });
}

// Turn off the camera and hide the preview
function stopCameraScan() {
  if (cameraReader) {
    cameraReader.reset();
    cameraReader = null;
  }
  const video = document.querySelector("#camera-preview");
  if (video) {
    video.hidden = true;
  }
}