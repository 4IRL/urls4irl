import "bootstrap/dist/css/bootstrap.min.css";
import "./styles/base.css";
import "./styles/share.css";
import "./lib/security-check.js";
import { $ } from "./lib/globals.js";
import { setupCSRF } from "./lib/csrf.js";
import { initCookieBanner } from "./lib/cookie-banner.js";
import { initShare } from "./share/init.js";

// Standalone share screen (/share/add). Builds the picker, form and save flow from
// the server-rendered shell. 429s are handled inline, never by replacing the page.
$(document).ready(() => {
  setupCSRF({ replacePageOn429: false });
  initCookieBanner();
  initShare();
});
