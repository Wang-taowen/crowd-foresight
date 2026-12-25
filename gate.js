const GATE_HASH = "874d10de92b2d825da39498f3cac24b44f64eb2277a774ca126ad90a68d25d3c";
const GATE_KEY = "cf_gate_ok";

async function gateDigest(text) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, "0")).join("");
}

window.requireGate = function () {
  if (sessionStorage.getItem(GATE_KEY) === "1") return Promise.resolve();
  return new Promise((resolve) => {
    const overlay = document.getElementById("gateOverlay");
    const input = document.getElementById("gateInput");
    const btn = document.getElementById("gateBtn");
    const err = document.getElementById("gateError");
    overlay.style.display = "flex";
    input.focus();
    async function attempt() {
      if (await gateDigest(input.value) === GATE_HASH) {
        sessionStorage.setItem(GATE_KEY, "1");
        overlay.style.display = "none";
        resolve();
      } else {
        err.textContent = "口令不正确，请重试";
        input.value = "";
        input.focus();
      }
    }
    btn.onclick = attempt;
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") attempt(); });
  });
};
