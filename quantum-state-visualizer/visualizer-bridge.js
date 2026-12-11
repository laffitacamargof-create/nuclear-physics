/* Quantum App visual bridge.
 * Loaded by the existing ecosystem HTML connector/host page.
 * It fetches the canonical run snapshot from the Python API and forwards it
 * unchanged to the independent visualizer iframe. It never runs physics.
 */
(() => {
  "use strict";
  const DEFAULT_API = "https://qcol-quantum-app-studio-connector.onrender.com";
  let apiBase = window.QCOL_API_BASE || localStorage.getItem("qcol_api_base") || DEFAULT_API;
  let visualizerFrame = null;
  const pending = new Map();

  function configure(options = {}) {
    if (options.apiBase) apiBase = String(options.apiBase).replace(/\/$/, "");
    if (options.frame) visualizerFrame = options.frame;
    return { apiBase, frameReady: Boolean(visualizerFrame?.contentWindow) };
  }

  async function loadRun(runId) {
    if (!runId) throw new Error("run_id es obligatorio.");
    const response = await fetch(apiBase + "/runs/" + encodeURIComponent(runId), { cache: "no-store" });
    if (!response.ok) throw new Error("No se pudo recuperar el run " + runId + ": HTTP " + response.status);
    const snapshot = await response.json();
    if (snapshot.run_id !== runId) throw new Error("El backend devolvió un run_id diferente; se cancela la transferencia.");
    return snapshot;
  }

  async function ingestRun(runId, frame) {
    if (frame) visualizerFrame = frame;
    if (!visualizerFrame?.contentWindow) throw new Error("El iframe del motor visual no está configurado.");
    const snapshot = await loadRun(runId);
    const targetOrigin = new URL(visualizerFrame.src, location.href).origin;
    visualizerFrame.contentWindow.postMessage({ type: "QCOL_STATE_DATA", payload: snapshot }, targetOrigin);
    return { run_id: snapshot.run_id, status: snapshot.status, transferred: true };
  }

  window.QuantumAppVisualBridge = { configure, loadRun, ingestRun };
  window.addEventListener("message", event => {
    if (event.origin !== location.origin) return;
    const data = event.data || {};
    if (data.type === "QCOL_RUN_COMPLETED" && data.run_id) {
      ingestRun(String(data.run_id)).catch(error => {
        window.dispatchEvent(new CustomEvent("qsv:bridge-error", { detail: { run_id: data.run_id, message: error.message } }));
      });
    }
  });
})();