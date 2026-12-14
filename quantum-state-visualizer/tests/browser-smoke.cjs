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
    const vacuumCanvas = page.locator("#stateCanvas");
    const vacuumBounds = await vacuumCanvas.boundingBox();
    const vacuumSelections = [];
    for (let index = 0; index < 6; index++) {
      await vacuumCanvas.click({
        position: { x: vacuumBounds.width / 2, y: vacuumBounds.height * 0.59 }
      });
      vacuumSelections.push(await page.locator("#nodeDetails").innerText());
    }
    assert.equal(new Set(vacuumSelections).size, 6, "overlapping vacuum modes must remain individually selectable");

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
        window.QuantumStateVisualizer.setData({
          ...data,
          run_id: "invalid-nine-qubits",
          graph_type: "fock",
          vertex_semantics: "complete_fermionic_fock_configurations",
          n_qubits: 9
        });
        return null;
      } catch (error) {
        return error.message;
      }
    }, payload);
    assert.match(invalidQubits, /1 a 8 qubits/);

    const invalidModes = await page.evaluate(data => {
      try {
        window.QuantumStateVisualizer.setData({
          ...data,
          run_id: "invalid-nine-modes",
          graph_type: "mode",
          vertex_semantics: "independent_fermionic_field_modes",
          n_qubits: undefined,
          n_modes: 9,
          mode_count: 9,
          nodes: Array.from({ length: 9 }, (_, index) => ({ id: "mode:" + index, o1: 0, o2: 0, amplitude: 0 }))
        });
        return null;
      } catch (error) {
        return error.message;
      }
    }, payload);
    assert.match(invalidModes, /1 a 8 modos/);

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

    const maximumPayload = await page.evaluate(data => ({
      ...data,
      run_id: "browser-stress-maximum-fock",
      graph_type: "fock",
      vertex_semantics: "complete_fermionic_fock_configurations",
      nodes: Array.from({ length: 256 }, (_, index) => ({
        id: "fock:" + index,
        label: "|" + index.toString(2).padStart(8, "0") + ">",
        o1: index % 16,
        o2: Math.floor(index / 16),
        amplitude: { real: 1 / 16, imag: 0 },
        probability: 1 / 256,
        occupation: Array.from({ length: 8 }, (_, mode) => mode).filter(mode => (index >> mode) & 1),
        particle_number: index.toString(2).replace(/0/g, "").length
      })),
      couplings: Array.from({ length: 1024 }, (_, index) => ({
        source: "fock:" + (index % 256),
        target: "fock:" + ((index % 256 + (index < 256 ? 1 : index < 512 ? 16 : index < 768 ? 32 : 64)) % 256),
        value: { real: 0.01, imag: 0 },
        active: true
      })),
      collective_overlaps: [],
      fermionic_mode_geometry: undefined,
      state_representations: []
    }), payload);
    await page.evaluate(data => window.QuantumStateVisualizer.setData(data), maximumPayload);
    await page.waitForFunction(() => document.querySelector("#connectionStatus").textContent.includes("256 configuraciones de Fock"));
    const maximumCanvas = await page.locator("#stateCanvas").evaluate(canvas => ({
      width: canvas.width,
      height: canvas.height,
      nodeDetails: document.querySelector("#nodeDetails").textContent
    }));
    assert.ok(maximumCanvas.width > 0 && maximumCanvas.height > 0);
    assert.match(maximumCanvas.nodeDetails, /Configuración de Fock/, "maximum-size Fock graph must render node details");
    await page.evaluate(data => window.QuantumStateVisualizer.setData(data), payload);
    for (let revision = 0; revision < 12; revision++) {
      await page.evaluate(({ data, revision }) => {
        window.QuantumStateVisualizer.setData({
          ...data,
          energy: -1.25 - revision * 0.001,
          nodes: data.nodes.map((node, index) => ({
            ...node,
            amplitude: { modulus: 0.35 + index * 0.02 + revision * 0.0001 }
          }))
        });
      }, { data: payload, revision });
    }
    assert.deepEqual(pageErrors, [], "repeated result refreshes must not leak browser errors");

    await page.setViewportSize({ width: 390, height: 844 });
    const mobileLayout = await page.evaluate(() => ({
      width: window.innerWidth,
      documentWidth: document.documentElement.scrollWidth,
      canvasWidth: document.querySelector("#stateCanvas").clientWidth
    }));
    assert.ok(mobileLayout.documentWidth <= mobileLayout.width + 1, "mobile layout must not overflow horizontally");
    assert.ok(mobileLayout.canvasWidth > 0, "mobile canvas must remain visible");

    await page.evaluate(data => window.QuantumStateVisualizer.setData(data), payload);
    await page.emulateMedia({ media: "print" });
    const printLayout = await page.evaluate(() => ({
      printMedia: matchMedia("print").matches,
      toolbarDisplay: getComputedStyle(document.querySelector(".toolbar")).display,
      canvasHeight: getComputedStyle(document.querySelector(".canvas-wrap")).height
    }));
    assert.equal(printLayout.printMedia, true);
    assert.equal(printLayout.toolbarDisplay, "none", "PDF print layout must hide input controls");
    assert.ok(Math.abs(Number.parseFloat(printLayout.canvasHeight) - (145 * 96 / 25.4)) < 2, "PDF canvas must resolve to the declared 145 mm print height");
    const printCards = await page.evaluate(() => ({
      visualBreakAfter: getComputedStyle(document.querySelector('.visual-panel')).breakAfter,
      sideColumns: getComputedStyle(document.querySelector('.side-column')).gridTemplateColumns.split(' ').length,
      panels: Array.from(document.querySelectorAll('.side-column > .panel')).map(panel => ({
        breakInside: getComputedStyle(panel).breakInside,
        width: panel.getBoundingClientRect().width,
        height: panel.getBoundingClientRect().height
      }))
    }));
    assert.equal(printCards.visualBreakAfter, 'page', 'the main visualization must start the report on its own page');
    assert.equal(printCards.sideColumns, 2, 'report information cards must use a two-column print layout');
    assert.ok(printCards.panels.length > 0, 'the report must include information cards');
    assert.ok(printCards.panels.every(panel => panel.breakInside === 'avoid' && panel.width > 0 && panel.height > 0), 'each information card must stay intact and have printable dimensions');
    const pdfBytes = await page.pdf({
      format: "A4",
      landscape: true,
      printBackground: true,
      preferCSSPageSize: true
    });
    assert.ok(pdfBytes.length > 5000, "print output must produce a non-empty PDF document");
    assert.equal(pdfBytes.subarray(0, 5).toString("ascii"), "%PDF-", "browser print must emit a valid PDF header");
    const pdfPageCount = (pdfBytes.toString("latin1").match(/\/Type\s*\/Page\b/g) || []).length;
    assert.ok(pdfPageCount >= 1, "PDF must contain at least one page object");
    assert.ok(pdfPageCount <= 12, "single visualizer report must not explode into excessive blank pages");
    await page.emulateMedia({ media: "screen" });

    assert.deepEqual(pageErrors, [], "browser must not emit uncaught JavaScript or console errors");
    process.stdout.write("Browser smoke passed: vacuum identity cycling, 8-mode graph, overlapping cuts, palette switching, axis persistence, 9-qubit/257-node rejection, 256-node/1024-edge Fock load, repeated result refreshes, mobile layout and PDF print CSS.\n");
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
