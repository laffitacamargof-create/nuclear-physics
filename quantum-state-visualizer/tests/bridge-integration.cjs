const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  const operatorRequests = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => { if (request.method() === "POST" && request.url().includes("/visualization/operator")) operatorRequests.push(request.url()); });
  page.on("console", message => { if (message.type() === "error" && !/status of (?:422 \(Unprocessable Entity\)|404 \(Not Found\))/.test(message.text())) errors.push(message.text()); });
  try {
    await page.goto("http://127.0.0.1:3000/quantum-state-visualizer/tests/bridge-integration.html", { waitUntil: "networkidle" });
    await page.waitForFunction(() => Boolean(window.QuantumAppVisualBridge && document.querySelector("iframe")?.contentWindow?.QuantumStateVisualizer));
    const result = await page.evaluate(async () => {
      const payload = {
        n_modes: 2,
        graph_type: "mode",
        initial_state: [0, Math.SQRT1_2, Math.SQRT1_2, 0],
        hamiltonian: [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
        times: [0, 0.1],
        x_observable: "momentum",
        y_observable: "energy",
        mode_momenta: [-1, 1]
      };
      const response = await window.QuantumAppVisualBridge.requestLaffita("evolve", payload);
      return {
        run_id: response.run_id,
        graph_type: response.graph_type,
        frame_count: response.frame_count,
        node_count: response.nodes.length,
        frame_nodes: response.frames.map(frame => frame.nodes.length),
        bridgeOrigin: document.querySelector("iframe").contentWindow.location.origin
      };
    });
    assert.match(result.run_id, /^[0-9a-f]{24}$/);
    assert.equal(result.graph_type, "mode");
    assert.equal(result.frame_count, 2);
    assert.equal(result.node_count, 2);
    assert.deepEqual(result.frame_nodes, [2, 2]);

    const concurrentIds = await page.evaluate(async () => {
      const payload = {
        n_modes: 2,
        graph_type: "mode",
        initial_state: [0, Math.SQRT1_2, Math.SQRT1_2, 0],
        hamiltonian: [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]],
        times: [0, 0.1],
        x_observable: "momentum",
        y_observable: "energy",
        mode_momenta: [-1, 1]
      };
      const results = await Promise.all(Array.from({ length: 6 }, () =>
        window.QuantumAppVisualBridge.requestLaffita("evolve", payload)
      ));
      return results.map(item => item.run_id);
    });
    assert.equal(concurrentIds.length, 6);
    assert.equal(new Set(concurrentIds).size, 6, "parallel browser requests must receive independent run identities");

    const child = page.frameLocator("#quantumStateVisualizerFrame");
    await child.locator("#connectionStatus").waitFor();
    await page.waitForFunction(() => {
      const frame = document.querySelector("iframe");
      return frame.contentDocument.querySelector("#connectionStatus").textContent.includes("2 modos");
    });
    const rendered = await child.locator("#connectionStatus").innerText();
    assert.match(rendered, /2 modos/, "actual HTTP response must update the iframe visualizer");

    const invalidTransport = await page.evaluate(async () => {
      try {
        await window.QuantumAppVisualBridge.requestLaffita("evolve", { n_modes: 2 });
        return null;
      } catch (error) {
        return error.message;
      }
    });
    assert.match(invalidTransport, /missing_laffita_input|422/);

    const transportFailures = await page.evaluate(async () => {
      const originalPyq = window.pyq;
      const originalFetch = window.fetch;
      const payload = { n_modes: 2 };
      const capture = async () => {
        try { await window.QuantumAppVisualBridge.requestLaffita("evolve", payload); return ""; }
        catch (error) { return String(error?.message || error); }
      };
      try {
        window.QuantumAppVisualBridge.configure({ requestTimeoutMs: 25 });
        window.pyq = () => new Promise(() => {});
        const timeout = await capture();
        window.pyq = undefined;
        window.fetch = async () => { throw new TypeError("simulated network disconnect"); };
        const network = await capture();
        window.fetch = async () => new Response("not-json", { status: 200 });
        const malformedSuccess = await capture();
        window.fetch = async () => new Response("upstream unavailable", { status: 502, statusText: "Bad Gateway" });
        const malformedFailure = await capture();
        return { timeout, network, malformedSuccess, malformedFailure };
      } finally {
        window.pyq = originalPyq;
        window.fetch = originalFetch;
        window.QuantumAppVisualBridge.configure({ requestTimeoutMs: 30000 });
      }
    });
    assert.match(transportFailures.timeout, /Tiempo de espera agotado/);
    assert.match(transportFailures.network, /simulated network disconnect/);
    assert.match(transportFailures.malformedSuccess, /JSON inválida/);
    assert.match(transportFailures.malformedFailure, /502 Bad Gateway/);
    const retainedGraph = await child.locator("#connectionStatus").innerText();
    assert.match(retainedGraph, /2 modos/, "a handled HTTP validation error must not erase the last valid graph");

    const invalidOperation = await page.evaluate(async () => {
      try {
        await window.QuantumAppVisualBridge.requestLaffita("delete-everything", {});
        return null;
      } catch (error) {
        return error.message;
      }
    });
    assert.match(invalidOperation, /no permitida/);

    const vqe = await page.evaluate(async () => {
      const payloadResponse = await fetch("/quantum-state-visualizer/tests/vqe-smoke-request.json");
      if (!payloadResponse.ok) throw new Error("VQE fixture unavailable: " + payloadResponse.status);
      const payload = await payloadResponse.json();
      const pack = await window.pyq("POST", "/runs", payload, null);
      return {
        run_id: pack.run_id,
        status: pack.snapshot.status,
        task_id: pack.snapshot.result?.task_id,
        run_mode: pack.snapshot.result?.run_mode,
        visualization: pack.snapshot.visualization
      };
    });
    assert.match(vqe.run_id, /^run-[0-9a-f]{12}$/);
    assert.equal(vqe.status, "completed");
    assert.equal(vqe.task_id, "ground_state_energy");
    assert.equal(vqe.run_mode, "vqe");
    assert.equal(vqe.visualization.available, true, vqe.visualization.reason);
    assert.equal(vqe.visualization.run_id, vqe.run_id);
    assert.equal(vqe.visualization.graph_type, "mode");
    assert.equal(vqe.visualization.nodes.length, 2);
    await page.waitForFunction(() => {
      const frame = document.querySelector("iframe");
      return frame.contentDocument.querySelector("#connectionStatus").textContent.includes("2 modos");
    });
    const vqeRendered = await child.locator("#connectionStatus").innerText();
    assert.match(vqeRendered, /2 modos/, "completed VQE projection must be transferred into the visualizer iframe");

    const childFrame = page.frames().find(frame => frame.url().includes("/quantum-state-visualizer/index.html"));
    assert.ok(childFrame, "visualizer iframe must be available for operator message round-trips");
    await childFrame.evaluate(runId => {
      window.parent.postMessage({
        type: "QSV_OPERATOR_REQUEST",
        run_id: runId,
        operations: [{ type: "transfer", source_mode: 0, target_mode: 1 }]
      }, window.location.origin);
    }, vqe.run_id);
    await page.waitForFunction(() => {
      const frame = document.querySelector("iframe");
      return frame.contentDocument.querySelector("#operatorStatus").textContent.includes("Operadores aplicados: 1");
    });
    const operatorStatus = await child.locator("#operatorStatus").innerText();
    assert.match(operatorStatus, /Operadores aplicados: 1/);
    const operatorGraph = await child.locator("#connectionStatus").innerText();
    assert.match(operatorGraph, /2 modos/, "CAR operator result must refresh the same mode graph");

    await childFrame.evaluate(runId => {
      window.parent.postMessage({
        type: "QSV_OPERATOR_REQUEST",
        run_id: runId,
        operations: [{ type: "unsupported-operation" }]
      }, window.location.origin);
    }, vqe.run_id);
    await page.waitForFunction(() => {
      const frame = document.querySelector("iframe");
      return frame.contentDocument.querySelector("#operatorStatus").textContent.startsWith("Error:");
    });
    const retainedAfterOperatorError = await child.locator("#connectionStatus").innerText();
    assert.match(retainedAfterOperatorError, /2 modos/, "invalid operator response must preserve the last valid transformed graph");
    assert.equal(operatorRequests.length, 2, "valid and invalid iframe operator messages must each reach the API exactly once");

    await childFrame.evaluate(() => {
      window.parent.postMessage({
        type: "QSV_OPERATOR_REQUEST",
        run_id: "run-000000000000",
        operations: [{ type: "transfer", source_mode: 0, target_mode: 1 }]
      }, window.location.origin);
    });
    await page.waitForFunction(() => {
      const frame = document.querySelector("iframe");
      return frame.contentDocument.querySelector("#operatorStatus").textContent.includes("404 Not Found");
    });
    const retainedAfterWrongRun = await child.locator("#connectionStatus").innerText();
    assert.match(retainedAfterWrongRun, /2 modos/, "an operator request for another run must not replace the selected graph");
    assert.equal(operatorRequests.length, 3, "the wrong-run request must reach the API once and be rejected there");

    await page.evaluate(runId => {
      window.dispatchEvent(new MessageEvent("message", {
        data: {
          type: "QSV_OPERATOR_REQUEST",
          run_id: runId,
          operations: [{ type: "transfer", source_mode: 0, target_mode: 1 }]
        },
        origin: window.location.origin,
        source: window
      }));
    }, vqe.run_id);
    await page.waitForTimeout(200);
    assert.equal(operatorRequests.length, 3, "a forged operator message from the parent window must be ignored");
    const mainPage = await browser.newPage({ viewport: { width: 1365, height: 900 } });
    const mainPageErrors = [];
    mainPage.on("pageerror", error => mainPageErrors.push(error.message));
    await mainPage.goto("http://127.0.0.1:3000/index.html?api=http://127.0.0.1:8000", { waitUntil: "domcontentloaded" });
    await mainPage.waitForFunction(() => Boolean(window.QuantumAppVisualBridge && document.getElementById("quantumStateVisualizerFrame")));
    await mainPage.waitForFunction(() => {
      const frame = document.getElementById("quantumStateVisualizerFrame");
      return Boolean(frame?.contentDocument?.querySelector("#connectionStatus"));
    });
    const mainDashboardTransfer = await mainPage.evaluate(async runId => {
      const snapshot = await apiJson("/runs/" + encodeURIComponent(runId));
      state.runId = runId;
      state.snapshot = snapshot;
      renderSnapshot();
      return { run_id: snapshot.run_id, status: snapshot.status, projection: snapshot.visualization?.available };
    }, vqe.run_id);
    assert.equal(mainDashboardTransfer.status, "completed");
    assert.equal(mainDashboardTransfer.projection, true);
    await mainPage.waitForFunction(() => document.getElementById("rflBridgeStatus").textContent.includes("physical projection available"));
    const mainDashboardEngineCall = await mainPage.evaluate(async () => window.QuantumAppVisualBridge.requestLaffita("evolve", {
      n_modes: 2,
      graph_type: "mode",
      initial_state: [0, Math.SQRT1_2, Math.SQRT1_2, 0],
      hamiltonian: [[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]],
      times: [0, 0.1],
      x_observable: "momentum",
      y_observable: "energy",
      mode_momenta: [-1, 1]
    }));
    assert.match(mainDashboardEngineCall.run_id, /^[0-9a-f]{24}$/);
    assert.deepEqual(mainPageErrors, [], "main Quantum App page must not emit uncaught browser errors");
    await mainPage.close();
    const studioPage = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const studioErrors = [];
    studioPage.on("pageerror", error => studioErrors.push(error.message));
    await studioPage.goto("http://127.0.0.1:3000/quantum_app_studio.html?api=http://127.0.0.1:8000", { waitUntil: "domcontentloaded" });
    await studioPage.waitForFunction(() => Boolean(window.QuantumAppVisualBridge && document.getElementById("quantumStateVisualizerFrame")?.contentDocument?.querySelector("#connectionStatus")));
    await studioPage.evaluate(async run => { runId = run; await syncVisualizerRun(); }, vqe.run_id);
    await studioPage.waitForFunction(() => document.querySelector("#log").textContent.includes("Visualizer connected to run"));
    await studioPage.waitForFunction(() => document.getElementById("quantumStateVisualizerFrame").contentDocument.querySelector("#connectionStatus").textContent.includes("2 modos"));
    assert.deepEqual(studioErrors, [], "standalone Quantum App Studio must not emit uncaught browser errors");
    await studioPage.close();
    assert.deepEqual(errors, [], "bridge and iframe must not emit uncaught browser errors");
    process.stdout.write("RFL integration passed: live API, concurrent requests, real JW VQE, cached projection, iframe transfer, CAR operator round-trip and handled operator rejection.\\n");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
