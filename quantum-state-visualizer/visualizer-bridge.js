/* Embedded Quantum App -> visualizer bridge.
 * Uses the existing compiler transport (QNP/pyCall/qapi). No REST server,
 * external API base, or second physics execution is introduced here.
 */
(() => {
  "use strict";
  let frame = null;
  let targetOrigin = null;
  let lastRunId = null;
  let lastPack = null;
  let requestTimeoutMs = 30000;
  let apiBase = "";

  function withTimeout(promise, operation) {
    let timer;
    const timeout = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error("Tiempo de espera agotado en la operación del motor: " + operation)), requestTimeoutMs);
    });
    return Promise.race([Promise.resolve(promise), timeout]).finally(() => clearTimeout(timer));
  }

  function configure(options = {}) {
    if (Object.prototype.hasOwnProperty.call(options, "apiBase")) { apiBase = String(options.apiBase || "").trim(); while (apiBase.endsWith("/")) apiBase = apiBase.slice(0, -1); }
    if (Number.isFinite(Number(options.requestTimeoutMs)) && Number(options.requestTimeoutMs) > 0) {
      requestTimeoutMs = Math.min(Number(options.requestTimeoutMs), 300000);
    }
    if (options.frame) frame = typeof options.frame === "string" ? document.querySelector(options.frame) : options.frame;
    if (options.origin) targetOrigin = String(options.origin);
    if (!targetOrigin && frame?.src) targetOrigin = new URL(frame.src, location.href).origin;
    if (frame && !frame.__qsvLoadHook) {
      frame.addEventListener("load", () => { if (lastPack) transfer(lastPack); });
      frame.__qsvLoadHook = true;
    }
    if (lastPack && frame?.contentWindow) transfer(lastPack);
    return { frameReady: Boolean(frame?.contentWindow), targetOrigin };
  }

  function transfer(pack) {
    if (!pack || typeof pack !== "object") throw new Error("El paquete de ejecución Python no es válido.");
    lastPack = pack;
    const runId = String(pack.run_id || pack.snapshot?.run_id || "");
    if (!runId || pack.snapshot?.run_id !== runId) throw new Error("run_id ausente o inconsistente; se cancela la transferencia.");
    if (!frame?.contentWindow) throw new Error("Configura el iframe del visualizador antes de transferir resultados.");

    const candidate = pack.visualization || pack.snapshot?.visualization;
    const projection = candidate && candidate.run_id === runId
      ? candidate
      : {
          schema_version: "qsv-physics/1.1", run_id: runId, available: false,
          status: pack.snapshot?.status || "unknown",
          reason: "El backend no incluyó la proyección física en el resultado ni en el snapshot.",
          backendSnapshot: pack.snapshot, nodes: [], couplings: []
        };

    frame.contentWindow.postMessage({ type: "QCOL_STATE_DATA", payload: projection },
      targetOrigin || new URL(frame.src, location.href).origin);
    lastRunId = runId;
    window.dispatchEvent(new CustomEvent("qsv:run-transferred", {
      detail: { run_id: runId, available: projection.available === true }
    }));
    return { run_id: runId, available: projection.available === true, transferred: true };
  }

  function apiEndpoint(path) {
    return apiBase ? apiBase + (String(path).startsWith("/") ? String(path) : "/" + path) : path;
  }

  async function postJson(path, payload) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), requestTimeoutMs);
    let response;
    try {
      response = await fetch(apiEndpoint(path), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal: controller.signal
      });
    } catch (error) {
      if (controller.signal.aborted) throw new Error("Tiempo de espera agotado en la solicitud al motor.");
      throw error;
    } finally {
      clearTimeout(timer);
    }
    let body;
    try { body = await response.json(); }
    catch (_) {
      if (!response.ok) throw new Error(response.status + " " + response.statusText);
      throw new Error("El backend devolvió una respuesta JSON inválida.");
    }
    if (!response.ok) throw new Error(body?.detail?.message || body?.detail || (response.status + " " + response.statusText));
    if (!body || typeof body !== "object" || Array.isArray(body)) throw new Error("El backend devolvió un objeto JSON inválido.");
    return body;
  }
  const laffitaRoutes = {
    evolve: "/laffita/evolve",
    "evolve-open": "/laffita/evolve-open",
    "apply-operators": "/laffita/apply-operators",
    "change-basis": "/laffita/change-basis",
    reconfigure: "/laffita/reconfigure",
    topology: "/laffita/topology",
    geometry: "/laffita/geometry",
    "quantum-geometry": "/laffita/quantum-geometry",
    "many-body": "/laffita/many-body",
    "compare-invariants": "/laffita/invariants/compare",
    equivalence: "/laffita/equivalence/compare"
  };

  async function requestLaffita(operation, payload) {
    const path = laffitaRoutes[String(operation)];
    if (!path) throw new Error("Operación del motor Laffita no permitida.");
    if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new Error("El payload del motor Laffita debe ser un objeto.");
    let result;
    if (typeof window.pyq === "function") result = await withTimeout(window.pyq("POST", path, payload, null), operation);
    else result = await postJson(path, payload);
    if (!result || typeof result !== "object" || Array.isArray(result)) throw new Error("El backend devolvió un objeto JSON inválido.");
    if (Array.isArray(result.nodes) && frame?.contentWindow) {
      frame.contentWindow.postMessage({ type: "QCOL_STATE_DATA", payload: result },
        targetOrigin || new URL(frame.src, location.href).origin);
    }
    window.dispatchEvent(new CustomEvent("qsv:laffita-completed", {
      detail: { operation: String(operation), result }
    }));
    return result;
  }

  function hookTransport() {
    if (typeof window.pyq !== "function" || window.pyq.__qsvWrapped) return false;
    const original = window.pyq;
    const wrapped = async function(method, path, body, ctx) {
      const result = await original.apply(this, arguments);
      if (String(method).toUpperCase() === "POST" && path === "/runs") {
        lastPack = result;
        window.dispatchEvent(new CustomEvent("qsv:python-run-completed", { detail: result }));
      }
      return result;
    };
    wrapped.__qsvWrapped = true;
    wrapped.__qsvOriginal = original;
    window.pyq = wrapped;
    return true;
  }

  window.addEventListener("message", async event => {
    const message = event.data;
    if(event.source===frame?.contentWindow&&message?.type==="QSV_READY"){if(lastPack){try{transfer(lastPack);}catch(_){}}return;}
    if (event.source !== frame?.contentWindow) return;
    if (targetOrigin && event.origin !== targetOrigin) return;
    if (message?.type === "QSV_LAFFITA_REQUEST") {
      try {
        const result = await requestLaffita(message.operation, message.payload);
        frame.contentWindow.postMessage({ type: "QSV_LAFFITA_RESULT", operation: message.operation, ok: true, result }, targetOrigin || event.origin);
      } catch (error) {
        frame.contentWindow.postMessage({
          type: "QSV_LAFFITA_RESULT", operation: message.operation,
          ok: false, error: String(error?.message || error)
        }, targetOrigin || event.origin);
      }
      return;
    }
    if (message?.type !== "QSV_OPERATOR_REQUEST") return;
    const runId = String(message.run_id || "");
    if (!runId || !Array.isArray(message.operations)) return;
    try {
      const path="/runs/"+encodeURIComponent(runId)+"/visualization/operator";let result;
      if(typeof window.pyq==="function")result=await withTimeout(window.pyq("POST",path,{operations:message.operations},null),"apply-operators");
      else result=await postJson(path,{operations:message.operations});
      if (!result || typeof result !== "object" || Array.isArray(result)) throw new Error("El backend devolvió un objeto JSON inválido.");
      frame.contentWindow.postMessage({ type: "QSV_OPERATOR_RESULT", payload: result }, targetOrigin || event.origin);
    } catch (error) {
      frame.contentWindow.postMessage({
        type: "QSV_OPERATOR_RESULT",
        error: String(error?.message || error)
      }, targetOrigin || event.origin);
    }
  });

  window.QuantumAppVisualBridge = {
    configure, transfer, hookTransport, requestLaffita,
    get lastRunId() { return lastRunId; }
  };
  const defaultFrame = document.getElementById("quantumStateVisualizerFrame");
  if (defaultFrame) configure({ frame: defaultFrame });
  hookTransport();
  window.addEventListener("qsv:python-run-completed", event => {
    if (!frame?.contentWindow) return;
    try { transfer(event.detail); }
    catch (error) {
      window.dispatchEvent(new CustomEvent("qsv:bridge-error", { detail: { message: error.message } }));
    }
  });
})();
