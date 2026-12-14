const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => { if (message.type() === "error" && !/status of 422 \(Unprocessable Entity\)/.test(message.text())) errors.push(message.text()); });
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
    assert.deepEqual(errors, [], "bridge and iframe must not emit uncaught browser errors");
    process.stdout.write("RFL integration passed: live Laffita HTTP route, concurrent bridge calls, handled 422, real JW VQE run, cached physical projection and iframe transfer.\\n");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
