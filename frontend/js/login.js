"use strict";

// Log in and create-account forms on login.html
// After either one works, the backend sets the session cookie and we go to the pantry page

// Find the page elements we need
const loginForm = document.querySelector("#login-form");
const loginEmail = document.querySelector("#login-email");
const loginPassword = document.querySelector("#login-password");
const loginButton = document.querySelector("#login-button");
const loginMessage = document.querySelector("#login-message");

const registerForm = document.querySelector("#register-form");
const registerEmail = document.querySelector("#register-email");
const registerPassword = document.querySelector("#register-password");
const registerConfirm = document.querySelector("#register-confirm");
const registerButton = document.querySelector("#register-button");
const registerMessage = document.querySelector("#register-message");

// Set a status message. isError turns the text red
function showMessage(element, text, isError) {
  element.textContent = text;
  element.className = isError ? "error" : "";
}

// Go to the main (pantry) page
function goToPantry() {
  window.location.href = "index.html";
}

// Log in: runs on Enter or clicking "Log in"
loginForm.addEventListener("submit", async (event) => {
  event.preventDefault(); // Stop the browser from reloading the page
  loginButton.disabled = true; // Stop double submits
  showMessage(loginMessage, "Logging in...", false);

  try {
    await logIn(loginEmail.value, loginPassword.value);
    goToPantry();
  } catch (error) {
    // e.g. "Email or password is incorrect."
    showMessage(loginMessage, error.message, true);
    loginPassword.value = ""; // Clear the password so they retype it
  } finally {
    loginButton.disabled = false;
  }
});

// Create account: runs on Enter or clicking "Create account"
registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  // Check the two passwords match before asking the backend
  if (registerPassword.value !== registerConfirm.value) {
    showMessage(registerMessage, "The passwords do not match.", true);
    registerConfirm.focus();
    return;
  }

  // Ccreate the account (the backend also logs the user in)
  registerButton.disabled = true;
  showMessage(registerMessage, "Creating account...", false);

  try {
    await registerAccount(registerEmail.value, registerPassword.value);
    goToPantry();
  } catch (error) {
    showMessage(registerMessage, error.message, true);
  } finally {
    registerButton.disabled = false;
  }
});

// When the page opens: if the user is already logged in, skip this page
async function checkAlreadyLoggedIn() {
  try {
    await getCurrentUser();
    goToPantry();
  } catch (error) {
    // 401 means not logged in, so stay on this page
  }
}

checkAlreadyLoggedIn();
