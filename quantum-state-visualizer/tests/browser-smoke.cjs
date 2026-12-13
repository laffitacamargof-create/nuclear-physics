const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const pageErrors = [];
  page.on("pageerror", error => pageErrors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") pageErrors.push(message.text());
  });

  try {
    await page.goto("http://127.0.0.1:8765/quantum-state-visualizer/index.html", {
      waitUntil: "networkidle"
    });
    await page.waitForFunction(() => Boolean(window.QuantumStateVisualizer));
    assert.match(await page.locator("#connectionStatus").innerText(), /Vacío de Fock/);
    assert.match(await page.locator("#basisCaption").innerText(), /Seis modos independientes/);

    const paletteOptions = await page.locator("#nodePaletteSelect option").count();
    assert.equal(paletteOptions, 5, "all five node palettes must be available");

    const payload = await page.evaluate(() => {
      const nodes = Array.from({ length: 8 }, (_, index) => ({
        id: "mode:" + index,
        label: "m" + index,
        o1: index - 3.5,
        o2: (index % 3) - 1,
        amplitude: { modulus: 0.35 + index * 0.02 },
        probability: 0.12,
        metadata: { mode_index: index, vertex_semantics: "independent_fermionic_field_mode" }
      }));
      const couplings = Array.from({ length: 7 }, (_, index) => ({
        source: "mode:" + index,
        target: "mode:" + (index + 1),
        value: { real: 0.15, imag: index % 2 ? 0.04 : -0.04 },
        directed: true,
        active: true
      }));
      const spaces = [
        { id: "momentum", label: "Momento", unit: "MeV/c", available: true },
        { id: "energy", label: "Energía", unit: "MeV", available: true }
      ];
      return {
        schema_version: "qsv-physics/1.1",
        run_id: "browser-stress-8-mode",
        available: true,
        n_qubits: 8,
        n_modes: 8,
        modelId: "fermion.general_spin_orbital",
        taskId: "ground_state_energy",
        presetId: "four_modes_two_particles",
        stateKind: "ground",
        energy: -1.25,
        energyUnit: "MeV",
        basisLabel: "Eight-mode stress fixture",
        graph_type: "mode",
        vertex_semantics: "independent_fermionic_field_modes",
        default_state_space: "mode:mode",
        state_observable_spaces: spaces,
        coordinate_spaces: { x: spaces, y: spaces, default_x: "momentum", default_y: "energy" },
        nodes,
        couplings,
        collective_overlaps: [
          { id: "cut-a", mode_indices: [0, 1, 2, 3], entangled_across_declared_cut: true, collective_position: { x: 0.1, y: 0.2, z: 0.6 } },
          { id: "cut-b", mode_indices: [2, 3, 4, 5], entangled_across_declared_cut: true, collective_position: { x: 0.3, y: 0.1, z: 0.7 } }
        ],
        fermionic_mode_geometry: {
          mode_count: 8,
          default_representation: "mode",
          representations: [{ id: "mode", label: "Canonical fermionic modes", nodes, couplings, cycles: [] }]
        },
        state_representations: []
      };
    });

    await page.evaluate(data => window.QuantumStateVisualizer.setData(data), payload);
    await page.waitForFunction(() => document.querySelector("#connectionStatus").textContent.includes("8 modos"));
    assert.equal(await page.locator("#axisXSelect option").count(), 2);
    assert.equal(await page.locator("#axisYSelect option").count(), 2);

    const canvasState = await page.locator("#stateCanvas").evaluate(canvas => {
      const context = canvas.getContext("2d");
      const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
      let nonTransparent = 0;
      for (let index = 3; index < pixels.length; index += 4) if (pixels[index] > 0) nonTransparent++;
      return { width: canvas.width, height: canvas.height, nonTransparent };
    });
    assert.ok(canvasState.width > 0 && canvasState.height > 0);
    assert.ok(canvasState.nonTransparent > 1000, "canvas must render visible graph content");

    await page.locator("#nodePaletteSelect").selectOption("warm");
    await page.locator("#nodePaletteSelect").selectOption("cool");

    await page.locator("#axisXSelect").selectOption("energy");
    await page.locator("#axisXSelect").dispatchEvent("change");
    await page.evaluate(data => window.QuantumStateVisualizer.setData(data), payload);
    assert.equal(await page.locator("#axisXSelect").inputValue(), "energy", "selected physical axis must survive a result refresh");

    const invalidQubits = await page.evaluate(data => {
      try {
        window.QuantumStateVisualizer.setData({ ...data, run_id: "invalid-nine-modes", n_qubits: 9 });
        return null;
      } catch (error) {
        return error.message;
      }
    }, payload);
    assert.match(invalidQubits, /1 a 8 qubits/);

    const tooManyNodes = await page.evaluate(data => {
      try {
        window.QuantumStateVisualizer.setData({
          ...data,
          run_id: "invalid-257-nodes",
          nodes: Array.from({ length: 257 }, (_, index) => ({ id: "n" + index, o1: 0, o2: 0, amplitude: 0 }))
        });
        return null;
      } catch (error) {
        return error.message;
      }
    }, payload);
    assert.match(tooManyNodes, /256/);
    await page.setViewportSize({ width: 390, height: 844 });
    const mobileLayout = await page.evaluate(() => ({
      width: window.innerWidth,
      documentWidth: document.documentElement.scrollWidth,
      canvasWidth: document.querySelector("#stateCanvas").clientWidth
    }));
    assert.ok(mobileLayout.documentWidth <= mobileLayout.width + 1, "mobile layout must not overflow horizontally");
    assert.ok(mobileLayout.canvasWidth > 0, "mobile canvas must remain visible");

    await page.emulateMedia({ media: "print" });
    const printLayout = await page.evaluate(() => ({
      printMedia: matchMedia("print").matches,
      toolbarDisplay: getComputedStyle(document.querySelector(".toolbar")).display,
      canvasHeight: getComputedStyle(document.querySelector(".canvas-wrap")).height
    }));
    assert.equal(printLayout.printMedia, true);
    assert.equal(printLayout.toolbarDisplay, "none", "PDF print layout must hide input controls");
    assert.match(printLayout.canvasHeight, /mm$/, "PDF canvas must use print-sized dimensions");
    await page.emulateMedia({ media: "screen" });

    assert.deepEqual(pageErrors, [], "browser must not emit uncaught JavaScript or console errors");
    process.stdout.write("Browser smoke passed: vacuum, 8-mode graph, overlapping cuts, palette switching, axis persistence, 9-qubit/257-node rejection, mobile layout and PDF print CSS.\n");
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
