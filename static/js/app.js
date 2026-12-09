// ==========================================================================
// Neflix — Stateless Personal Cookie-to-Link Generator (No Saving)
// ==========================================================================

const translations = {
  tabComputer: "Computer",
  tabPhone: "Phone",
  tabTv: "TV",
  openNetflix: "Open Netflix",
  generateLink: "Generate Link",
  generating: "Generating...",
  helperComputer: 'Paste your cookie, tap "Generate Link", then tap "Open Netflix" for Computer.',
  helperPhone: 'Paste your cookie, tap "Generate Link", then tap "Open Netflix" for Phone.',
  helperTv: 'Paste your cookie, tap "Generate Link", then tap "Open Netflix" for TV.',
  btnShowQr: "QR Code",
  qrScanHint: "Scan with phone camera to open on mobile",
  serverError: "Server connection error. Please try again."
};

const state = {
  currentDevice: "tv",
  urls: {
    computer: "",
    phone: "",
    tv: ""
  },
  qrs: {
    computer: "",
    phone: "",
    tv: ""
  },
  token: null,
  loading: false,
  qrOpen: false
};

// DOM Elements
let elTabComputer, elTabPhone, elTabTv;
let elCookieInput, elBtnPasteCookie, elBtnClearCookie;
let elBtnGenerateLink, elGenerateSpinner, elBtnGenerateLabel;
let elBtnOpenNetflix;
let elSimpleHelperNote;
let elBtnToggleQr, elQrDrawer, elQrDrawerImg;
let elSimpleAlertBox, elSimpleAlertMsg;

document.addEventListener("DOMContentLoaded", () => {
  cacheElements();
  setupDeviceTabs();
  setupActions();
  updateHelperNote();
});

function cacheElements() {
  elTabComputer = document.getElementById("tabComputer");
  elTabPhone = document.getElementById("tabPhone");
  elTabTv = document.getElementById("tabTv");

  elCookieInput = document.getElementById("cookieInput");
  elBtnPasteCookie = document.getElementById("btnPasteCookie");
  elBtnClearCookie = document.getElementById("btnClearCookie");

  elBtnGenerateLink = document.getElementById("btnGenerateLink");
  elGenerateSpinner = document.getElementById("generateSpinner");
  elBtnGenerateLabel = document.getElementById("btnGenerateLabel");

  elBtnOpenNetflix = document.getElementById("btnOpenNetflix");
  elSimpleHelperNote = document.getElementById("simpleHelperNote");

  elBtnToggleQr = document.getElementById("btnToggleQr");
  elQrDrawer = document.getElementById("qrDrawer");
  elQrDrawerImg = document.getElementById("qrDrawerImg");

  elSimpleAlertBox = document.getElementById("simpleAlertBox");
  elSimpleAlertMsg = document.getElementById("simpleAlertMsg");
}

function t(key) {
  return translations[key] || key;
}

async function generateFromCookie() {
  if (state.loading) return;
  const rawCookie = elCookieInput ? elCookieInput.value.trim() : "";

  if (!rawCookie) {
    showAlert("Please paste your Netflix cookie first.");
    if (elCookieInput) elCookieInput.focus();
    return;
  }

  state.loading = true;
  hideAlert();
  setLoadingState(true);

  try {
    const response = await fetch("/api/generate", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        cookie: rawCookie
      })
    });

    const data = await response.json();

    if (data.success) {
      state.token = data.token;
      state.urls.computer = data.browse_url || data.login_url;
      state.urls.phone = data.unsupported_url || data.login_url;
      state.urls.tv = data.tv_activation_url || data.login_url;

      state.qrs.computer = data.login_qr || "";
      state.qrs.phone = data.unsupported_qr || data.login_qr || "";
      state.qrs.tv = data.tv_qr || data.login_qr || "";

      setReadyState();
      showToast("Link generated! Tap Open Netflix.", "success");
    } else {
      setDisabledState();
      showAlert(data.error || t("serverError"));
    }
  } catch (err) {
    console.error("Generation failed:", err);
    setDisabledState();
    showAlert(t("serverError"));
  } finally {
    state.loading = false;
    setLoadingState(false);
  }
}

function setLoadingState(isLoading) {
  if (elBtnGenerateLink) {
    elBtnGenerateLink.disabled = isLoading;
  }
  if (elGenerateSpinner) {
    elGenerateSpinner.classList.toggle("hidden", !isLoading);
  }
  if (elBtnGenerateLabel) {
    elBtnGenerateLabel.textContent = isLoading ? t("generating") : t("generateLink");
  }
}

function setReadyState() {
  const currentUrl = state.urls[state.currentDevice] || "#";
  if (elBtnOpenNetflix) {
    elBtnOpenNetflix.classList.remove("disabled");
    elBtnOpenNetflix.href = currentUrl;
  }
  updateHelperNote();
  updateQrDrawerImage();
}

function setDisabledState() {
  state.token = null;
  state.urls = { computer: "", phone: "", tv: "" };
  state.qrs = { computer: "", phone: "", tv: "" };
  if (elBtnOpenNetflix) {
    elBtnOpenNetflix.classList.add("disabled");
    elBtnOpenNetflix.removeAttribute("href");
  }
  updateQrDrawerImage();
}

function updateHelperNote() {
  if (!elSimpleHelperNote) return;
  let key = "helperTv";
  if (state.currentDevice === "computer") key = "helperComputer";
  else if (state.currentDevice === "phone") key = "helperPhone";
  elSimpleHelperNote.textContent = t(key);
}

function updateQrDrawerImage() {
  if (!elQrDrawerImg) return;
  const qr = state.qrs[state.currentDevice];
  const loadingBox = document.getElementById("qrLoadingBox");
  if (qr) {
    elQrDrawerImg.src = qr;
    elQrDrawerImg.classList.remove("hidden");
    if (loadingBox) loadingBox.classList.add("hidden");
  } else {
    elQrDrawerImg.classList.add("hidden");
    if (loadingBox) loadingBox.classList.remove("hidden");
  }
}

function setupDeviceTabs() {
  const tabs = [
    { el: elTabComputer, device: "computer" },
    { el: elTabPhone, device: "phone" },
    { el: elTabTv, device: "tv" }
  ];

  tabs.forEach(({ el, device }) => {
    if (!el) return;
    el.addEventListener("click", () => {
      if (state.currentDevice === device) return;
      selectDevice(device);
    });
  });
}

function selectDevice(device) {
  state.currentDevice = device;

  [elTabComputer, elTabPhone, elTabTv].forEach((tab) => {
    if (tab) tab.classList.remove("active");
  });

  if (device === "computer" && elTabComputer) elTabComputer.classList.add("active");
  if (device === "phone" && elTabPhone) elTabPhone.classList.add("active");
  if (device === "tv" && elTabTv) elTabTv.classList.add("active");

  const url = state.urls[device];
  if (url && elBtnOpenNetflix && !state.loading) {
    elBtnOpenNetflix.href = url;
  }

  updateHelperNote();
  updateQrDrawerImage();
}

function setupActions() {
  if (elBtnGenerateLink) {
    elBtnGenerateLink.addEventListener("click", generateFromCookie);
  }

  if (elBtnPasteCookie) {
    elBtnPasteCookie.addEventListener("click", async () => {
      try {
        const text = await navigator.clipboard.readText();
        if (text && elCookieInput) {
          elCookieInput.value = text.trim();
          elCookieInput.focus();
        }
      } catch {
        showToast("Please paste manually (Ctrl+V)", "warning");
      }
    });
  }

  if (elBtnClearCookie) {
    elBtnClearCookie.addEventListener("click", () => {
      if (elCookieInput) elCookieInput.value = "";
      hideAlert();
      setDisabledState();
    });
  }

  if (elBtnToggleQr) {
    elBtnToggleQr.addEventListener("click", () => {
      state.qrOpen = !state.qrOpen;
      if (elQrDrawer) {
        elQrDrawer.classList.toggle("hidden", !state.qrOpen);
        if (state.qrOpen) {
          updateQrDrawerImage();
        }
      }
    });
  }
}

function showAlert(message) {
  if (!elSimpleAlertBox || !elSimpleAlertMsg) return;
  elSimpleAlertMsg.textContent = message;
  elSimpleAlertBox.classList.remove("hidden");
}

function hideAlert() {
  if (!elSimpleAlertBox) return;
  elSimpleAlertBox.classList.add("hidden");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  if (!container) return;

  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateY(-8px)";
    toast.style.transition = "all 0.25s ease";
    setTimeout(() => toast.remove(), 250);
  }, 3000);
}
