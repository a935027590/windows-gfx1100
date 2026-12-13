// New-user help in Desktop, driven in headless Chromium (dashboard_qol_test.py): fit badges and the
// "fits my PC" filter, the first-run card for each card size, glossary terms, Help, load progress and
// a plain-language load failure, at desktop width and 390 px. Nothing is downloaded or loaded: the
// page's /api/status and /api/catalog replies are rewritten per scenario where the test needs a state
// the fixture can't reach (a 16 GB card, a load in progress, a failed load).
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";

const [chrome, url, profile] = process.argv.slice(2);
const browser = spawn(chrome, [
  "--headless", "--disable-gpu", "--disable-gpu-compositing", "--disable-software-rasterizer",
  "--disable-crash-reporter", "--disable-background-networking", "--disable-component-update",
  "--disable-sync", "--no-first-run", "--no-default-browser-check", "--remote-debugging-port=0",
  "--window-size=1280,900", "--user-data-dir=" + profile, url,
], { windowsHide: true, stdio: "ignore" });
const exited = once(browser, "exit");
const GIB = 1024 ** 3;

async function wait(check, label, timeout = 12_000) {
  const deadline = Date.now() + timeout;
  let last;
  while (Date.now() < deadline) {
    last = await check();
    if (last) return last;
    await delay(40);
  }
  throw new Error("Timed out waiting for " + label);
}

async function connect(address) {
  const socket = new WebSocket(address);
  await once(socket, "open");
  let serial = 0;
  return {
    close: () => socket.close(),
    send(method, params = {}) {
      const id = ++serial;
      return new Promise((resolve, reject) => {
        const receive = ({ data }) => {
          const reply = JSON.parse(data);
          if (reply.id !== id) return;
          socket.removeEventListener("message", receive);
          if (reply.error) reject(new Error(reply.error.message));
          else resolve(reply.result);
        };
        socket.addEventListener("message", receive);
        socket.send(JSON.stringify({ id, method, params }));
      });
    },
  };
}

// Runs in the page before its own scripts: logs every request and, for a path named in patches,
// passes the real JSON reply through the given function.
const wrapper = (patches) => `(() => {
  const real = window.fetch.bind(window);
  const patches = ${JSON.stringify(patches)};
  window.__log = [];
  window.fetch = async (input, init = {}) => {
    const address = typeof input === "string" ? input : input.url;
    window.__log.push({ address, method: init.method || "GET", body: init.body || null });
    const change = patches[address.split("?")[0]];
    if (change?.startsWith("fake:")) return Response.json(await (0, eval)(change.slice(5))(init));
    const response = await real(input, init);
    if (!change || !response.ok) return response;
    return Response.json(await (0, eval)(change)(await response.json()));
  };
})()`;

let control;
let page;
const report = { results: [] };
try {
  const active = await wait(() => readFile(join(profile, "DevToolsActivePort"), "utf8").catch(() => ""), "headless browser");
  const [port, browserPath] = active.trim().split(/\r?\n/);
  control = await connect("ws://127.0.0.1:" + port + browserPath);
  const endpoint = "http://127.0.0.1:" + port + "/json/list";
  const target = await wait(async () => (await (await fetch(endpoint)).json()).find((item) => item.url.startsWith(url)), url);
  page = await connect(target.webSocketDebuggerUrl);
  await page.send("Page.enable");
  await page.send("Page.setBypassCSP", { enabled: true });
  await page.send("Emulation.setFocusEmulationEnabled", { enabled: true });

  async function evalPage(expression) {
    const { result, exceptionDetails } = await page.send("Runtime.evaluate", {
      expression, returnByValue: true, awaitPromise: true,
    });
    assert.equal(exceptionDetails, undefined, exceptionDetails?.exception?.description || exceptionDetails?.text);
    return result.value;
  }
  const $ = (selector) => "document.querySelector(" + JSON.stringify(selector) + ")";
  const visible = (selector) => evalPage(`(() => { const n = ${$(selector)}; return Boolean(n && n.getClientRects().length && !n.closest("[hidden]")); })()`);
  const text = (selector) => evalPage(`(${$(selector)}?.textContent || "").trim()`);
  const calls = (pattern) => evalPage(`window.__log.filter(({ address }) => new RegExp(${JSON.stringify(pattern)}).test(address)).length`);
  const pass = (arm, detail) => { report.results.push(arm); console.error(`RESULT ${arm} pass ${detail}`); };

  // Loads the page with these reply rewrites ({ "/api/status": "(s) => ...", ... }) and waits for it.
  let injected;
  async function open(patches = {}, hash = "#chat") {
    if (injected) await page.send("Page.removeScriptToEvaluateOnNewDocument", { identifier: injected });
    ({ identifier: injected } = await page.send("Page.addScriptToEvaluateOnNewDocument", { source: wrapper(patches) }));
    // A fresh document each time (a hash-only navigation would keep the old one and its replies).
    await page.send("Page.navigate", { url: "about:blank" });
    await wait(() => evalPage("location.href === 'about:blank' && document.readyState === 'complete'").catch(() => false), "blank page");
    await page.send("Page.navigate", { url: url + hash });
    await wait(() => evalPage("document.readyState === 'complete' && Array.isArray(window.__log)").catch(() => false), "page load");
    await wait(async () => await calls("^/api/status$") > 0 && await calls("^/api/catalog$") > 0, "status and catalog");
    await delay(300);
  }
  const adapters = (cards) => `(s) => ({ ...s, adapters: ${JSON.stringify(cards)} })`;
  const r9700 = { bus: 3, name: "AMD Radeon AI PRO R9700", bytes: 32 * GIB, integrated: false };
  const rx16 = { bus: 3, name: "AMD Radeon RX 9070 XT", bytes: 16 * GIB, integrated: false };
  const rx8 = { bus: 3, name: "AMD Radeon RX 7600", bytes: 8 * GIB, integrated: false };
  const igpu = { bus: 33, name: "AMD Radeon(TM) Graphics", bytes: 2 * GIB, integrated: true };
  const firstRun = async () => ({
    shown: await visible("#first-run"), title: await text("#first-run-title"), facts: await text("#first-run-facts"),
    main: await evalPage($("#first-run-start") + ".dataset.profile"),
    starter: await visible("#first-run-starter") ? await text("#first-run-starter") : null,
  });

  // 1. First run on a 32 GB card: the one-card Qwen4-35B, with MiniCPM5-2B as the quick test.
  await open();
  const big = await wait(async () => { const card = await firstRun(); return card.shown && card; }, "first-run card");
  assert.equal(big.main, "qwen4-35b-1card-df2", JSON.stringify(big));
  assert.match(big.title, /^Try Qwen4-35B/);
  assert.match(big.facts, /^39\.85 GiB download · one GPU/);
  assert.doesNotMatch(big.facts, /null|undefined/);
  assert.match(big.starter, /^Quick 3\.04 GiB test first: MiniCPM5-2B/);
  pass("first-run-32gb", `${big.main} + ${big.starter}`);

  // 2. A 16 GB card without the 16 GB profile in this build: MiniCPM5-2B only.
  await open({ "/api/status": adapters([rx16, igpu]) });
  const mid = await wait(async () => { const card = await firstRun(); return card.shown && card; }, "16 GB first-run card");
  assert.equal(mid.main, "minicpm5-2b-1card", JSON.stringify(mid));
  assert.equal(mid.starter, null);
  assert.match(mid.facts, /3\.04 GiB download, loads in seconds/);
  // ... and with it: the 16 GB profile, its host-RAM need, and the quick test.
  await open({
    "/api/status": adapters([rx16, igpu]),
    "/api/catalog": `(c) => { const base = c.profiles.find((p) => p.profile === "qwen4-35b-1card-df2");
      c.profiles.push({ ...base, profile: "qwen4-35b-1card-16g", title: "Qwen4-35B-A3B (16 GB card)", host_bytes: 40 * ${GIB} });
      return c; }`,
  });
  const card16 = await wait(async () => { const card = await firstRun(); return card.shown && card; }, "16 GB profile card");
  assert.equal(card16.main, "qwen4-35b-1card-16g", JSON.stringify(card16));
  assert.match(card16.facts, /needs about 40 GiB of system RAM/);
  assert.match(card16.starter, /^Quick 3\.04 GiB test first/);
  // ... and a small card: MiniCPM5-2B.
  await open({ "/api/status": adapters([rx8, igpu]) });
  const small = await wait(async () => { const card = await firstRun(); return card.shown && card; }, "small-card first-run card");
  assert.equal(small.main, "minicpm5-2b-1card");
  pass("first-run-by-card", "16 GB: MiniCPM without the 16g profile, 16g + quick test with it; 8 GB: MiniCPM");

  // 3. The quick test opens the usual download review; cancelling downloads nothing and the card returns.
  await open();
  await wait(() => visible("#first-run-starter"), "quick test button");
  await evalPage($("#first-run-starter") + ".click()");
  await wait(() => evalPage($("#download") + ".open"), "download review");
  assert.equal(await evalPage("location.hash"), "#models");
  const review = await evalPage(`({ title: ${$("#download-title")}.textContent, confirm: ${$("#confirm-download")}.textContent,
    fit: ${$("#download-fit")}.textContent })`);
  assert.match(review.title, /MiniCPM5-2B/, JSON.stringify(review));
  assert.match(review.fit, /Fits this PC/, JSON.stringify(review));
  await evalPage($("#close-download") + ".click()");
  await wait(() => evalPage("!" + $("#download") + ".open"), "review cancelled");
  assert.equal(await calls("^/api/launch$"), 0);
  await evalPage("location.hash = '#chat'");
  await wait(() => visible("#first-run"), "first-run card back after cancel");
  pass("first-run-review", `${review.title}; cancelled, no launch`);

  // 3b. The first run opens the chat when the model is ready, even when a status poll sent before the
  // launch answers "idle" after it (the race the live walk hit). Launch and readiness are faked.
  const launchFake = `fake:async () => { window.__launchPending = true; await new Promise((r) => setTimeout(r, 2300));
    window.__launchPending = false; window.__launched = true; return { ok: true }; }`;
  const statusRace = `async (s) => {
    if (window.__launchPending) { await new Promise((r) => setTimeout(r, 1500)); return s; }
    if (!window.__launched) return s;
    return { ...s, stage: "ready", ready: true, message: "", generation: s.generation + 1, can_start: false, can_stop: true,
      models: ["minicpm5-2b"], active: { profile: "minicpm5-2b-1card", model: "minicpm5-2b", title: "MiniCPM5-2B",
        requested_buses: [3], port: 8000, devices: [], model_vram: null, chat_model: "minicpm5-2b", monitor: "", monitor_key: "" } };
  }`;
  await open({ "/api/launch": launchFake, "/api/status": statusRace, "/api/chat": "fake:() => ({ session: null })" });
  await wait(() => visible("#first-run-starter"), "quick test button (race)");
  await evalPage($("#first-run-starter") + ".click()");
  await wait(() => evalPage($("#download") + ".open && !" + $("#confirm-download") + ".disabled"), "download review (race)");
  await evalPage($("#confirm-download") + ".click()");
  await wait(() => calls("^/api/chat$"), "chat opened after ready", 20_000);
  assert.equal(await calls("^/api/launch$"), 1);
  pass("first-run-opens-chat", "a stale idle poll during the launch doesn't disarm it; ready opens the chat");

  // 4. Recommended: fit badges, a starter tag, and the 4-card profile hidden until asked for.
  await evalPage("location.hash = '#models'");
  await evalPage(`${$('[data-filter="recommended"]')}.click()`);
  const rows = () => evalPage(`[...document.querySelectorAll("#model-list .catalog-row")].map((row) => ({
    profile: row.dataset.profile, badge: row.querySelector(".fit-badge")?.textContent || "",
    start: Boolean(row.querySelector(".start-here")), reason: row.querySelector(".fit-reason")?.textContent || "" }))`);
  const fitting = await wait(async () => { const list = await rows(); return list.length && list; }, "recommended rows");
  assert(fitting.every((row) => row.badge === "Fits this PC"), JSON.stringify(fitting));
  assert(!fitting.some((row) => row.profile === "flashnext-4card"), "a 4-card profile shown on a one-card PC");
  assert(fitting.find((row) => row.profile === "minicpm5-2b-1card")?.start, "starter not marked");
  assert.match(await evalPage(`[...document.querySelectorAll("#model-list p.hint")].map((n) => n.textContent).join(" ")`),
    /1 model that needs more hardware is hidden\./);
  await evalPage($("#show-unfit") + ".click()");
  const all = await wait(async () => { const list = await rows(); return list.some((row) => row.profile === "flashnext-4card") && list; }, "unfit shown");
  const four = all.find((row) => row.profile === "flashnext-4card");
  assert.equal(four.badge, "Needs more hardware");
  assert.equal(four.reason, "Needs 4 GPUs (this PC has 1).");
  await evalPage($("#show-unfit") + ".click()");
  await evalPage(`${$('[data-filter="detected"]')}.click()`);
  assert.match(await text("#model-list"), /^No model files on this PC yet\./);
  assert(!(await visible("#fit-toggle")), "the filter shows outside Recommended");
  await evalPage(`${$('[data-filter="recommended"]')}.click()`);
  pass("fit-badges", `${fitting.length} fit, 4-card hidden then "${four.reason}"`);

  // 5. The GPU picker doesn't offer the integrated GPU.
  await evalPage(`document.querySelector('#model-list .catalog-row[data-profile="minicpm5-2b-1card"]').click()`);
  await evalPage($("#device-picker") + ".open = true");
  const picker = await wait(async () => {
    const list = await evalPage(`[...document.querySelectorAll("#bus-options button")].map((b) => ({ bus: b.dataset.bus, disabled: b.disabled, text: b.textContent }))`);
    return list.length === 2 && list;
  }, "GPU picker");
  assert.deepEqual(picker.map((item) => [item.bus, item.disabled]), [["3", false], ["33", true]], JSON.stringify(picker));
  assert.match(picker[1].text, /not used for models$/);
  pass("gpu-picker-igpu", "bus 33 disabled, not used for models");

  // 6. Glossary terms open and close by click, keyboard-reachable, each with a name.
  const term = `document.querySelector('#models .term[data-term="profile"]')`;
  assert(await evalPage(`Boolean(${term})`), "no profile term in Local Models");
  await evalPage(`${term}.click()`);
  const opened = await evalPage(`(() => { const t = ${term}; const note = document.getElementById(t.getAttribute("aria-controls"));
    return { expanded: t.getAttribute("aria-expanded"), shown: !note.hidden, text: note.textContent, label: t.getAttribute("aria-label") }; })()`);
  assert.equal(opened.expanded, "true");
  assert(opened.shown && /ready-made set of settings/.test(opened.text), JSON.stringify(opened));
  assert.equal(opened.label, "What is Profile?");
  await evalPage(`${term}.click()`);
  assert.equal(await evalPage(`${term}.getAttribute("aria-expanded")`), "false");
  const terms = await evalPage(`[...new Set([...document.querySelectorAll(".term")].map((t) => t.dataset.term))].sort()`);
  for (const key of ["context", "drafting", "gpu", "kv", "parallel", "profile", "quant"]) assert(terms.includes(key), `${key} missing: ${terms}`);
  const unnamed = await evalPage(`[...document.querySelectorAll(".term")].filter((t) => !t.getAttribute("aria-label") || t.tabIndex < 0).length`);
  assert.equal(unnamed, 0);
  pass("glossary-terms", terms.join(","));

  // 7. Help opens the desktop guide at its Glossary section.
  await evalPage($("#open-help") + ".click()");
  await wait(() => evalPage($("#welcome") + ".open && !" + $("#welcome-document") + ".hidden"), "Help guide");
  const help = await evalPage(`({ title: ${$("#welcome-document-title")}.textContent, focus: document.activeElement?.dataset?.section || "",
    focusText: document.activeElement?.textContent || "", welcome: ${$("#welcome-start")}.textContent })`);
  assert.equal(help.title, "DASHBOARD.md");
  assert.equal(help.focus, "glossary", JSON.stringify(help));
  assert.equal(help.welcome, "Get started");
  assert(await evalPage(`/Coming from LM Studio or llama\\.cpp/.test(${$("#welcome-text")}.textContent)`));
  await evalPage($("#welcome-close") + ".click()");
  pass("help-glossary", "Help opens DASHBOARD.md at Glossary");

  // 8. A load in progress shows the engine's phase and bytes, and no red error.
  const loading = `(s) => ({ ...s, stage: "loading", ready: false, message: "Starting Radiance. Chat opens when the model is ready.",
    load_elapsed: 75, load_progress: { phase: "reading", read_bytes: ${GIB}, total_bytes: ${3 * GIB} } })`;
  await open({ "/api/status": loading }, "#running-model");
  await wait(() => visible("#load-progress"), "load progress");
  const load = await evalPage(`({ stage: ${$("#load-stage")}.textContent, value: ${$("#load-meter")}.value, max: ${$("#load-meter")}.max,
    detail: ${$("#load-detail")}.textContent, error: ${$("#launch-message")}.classList.contains("error"),
    engine: ${$("#chat-engine-status")}.classList.contains("error"), message: ${$("#launch-message")}.textContent })`);
  assert.equal(load.stage, "Reading the model file");
  assert.equal(load.value, GIB);
  assert.equal(load.max, 3 * GIB);
  assert.match(load.detail, /^1 min 15 s so far · 1(\.0+)? GiB of 3(\.0+)? GiB read/, load.detail);
  assert(!load.error && !load.engine, JSON.stringify(load));
  assert.doesNotMatch(load.message, /Could not connect/);
  pass("load-progress", load.detail);

  // 9. A failed load names its cause and a next step.
  const failed = `(s) => ({ ...s, stage: "failed", ready: false, message: "Radiance exited. See the server log.",
    cause: { cause: "vram", summary: "The model didn't fit in GPU memory.", next: "Choose a smaller model or a shorter context.", line: "hipErrorOutOfMemory" } })`;
  await open({ "/api/status": failed }, "#running-model");
  const cause = await wait(async () => { const t = await text("#launch-message"); return /couldn't load/.test(t) && t; }, "failure cause");
  assert.equal(cause, "Radiance couldn't load the model. The model didn't fit in GPU memory. Choose a smaller model or a shorter context. The startup log below has the details.");
  assert(await evalPage($("#launch-message") + ".classList.contains('error')"));
  assert(!(await visible("#load-progress")));
  pass("load-failure-cause", "vram cause and next step");

  // 10. Layout: 1280 px and 390 px, no horizontal scroll, dark, the first-run card and the list inside.
  for (const [width, height, mobile] of [[1280, 900, false], [390, 844, true]]) {
    await page.send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile });
    await open();
    await wait(() => visible("#first-run"), `first-run card at ${width}px`);
    const shot = async (where) => {
      const box = await evalPage(`(() => {
        const inner = document.documentElement.clientWidth;
        const nodes = [...document.querySelectorAll("#first-run, #first-run button, #model-list .catalog-row, #model-list .fit-badge, .term")]
          .filter((n) => n.getClientRects().length);
        return { inner, scroll: document.documentElement.scrollWidth,
          right: Math.max(0, ...nodes.map((n) => n.getBoundingClientRect().right)),
          background: getComputedStyle(document.body).backgroundColor };
      })()`);
      assert(box.scroll <= box.inner, `horizontal scroll at ${width}px in ${where}: ${JSON.stringify(box)}`);
      assert(box.right <= box.inner + 0.5, `outside the viewport at ${width}px in ${where}: ${JSON.stringify(box)}`);
      assert.notEqual(box.background, "rgb(255, 255, 255)", "dark theme expected");
      const { data } = await page.send("Page.captureScreenshot", { format: "png" });
      report[`screenshot_${where}_${width}`] = data.length > 0;
    };
    await shot("chat");
    await evalPage("location.hash = '#models'");
    await wait(async () => (await evalPage(`document.querySelectorAll("#model-list .catalog-row").length`)) > 0, "list");
    await evalPage(`document.querySelector('#models .term[data-term="profile"]').click()`);
    await shot("models");
  }
  await page.send("Emulation.clearDeviceMetricsOverride");
  pass("qol-layout", "1280px and 390px, no horizontal scroll, dark");

  report.launch_calls = await calls("^/api/launch$");
  console.log(JSON.stringify(report));
} finally {
  page?.close();
  if (control) await Promise.race([control.send("Browser.close").catch(() => {}), exited]);
  control?.close();
  if (control) await exited;
}
