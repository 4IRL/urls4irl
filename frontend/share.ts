import "bootstrap/dist/css/bootstrap.min.css";
import "./styles/base.css";
import "./styles/share.css";
import "./lib/security-check.js";
import { $ } from "./lib/globals.js";
import { setupCSRF } from "./lib/csrf.js";
import { initCookieBanner } from "./lib/cookie-banner.js";

// Standalone share screen (/share/add). Imports no home modules: the picker, form
// and save flow are built here in later steps from the server-rendered shell.
$(document).ready(() => {
  setupCSRF();
  initCookieBanner();
});
