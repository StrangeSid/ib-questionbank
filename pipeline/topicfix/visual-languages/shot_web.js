#!/usr/bin/env node
/* Full-page screenshot of a local HTML file via headless Chrome CDP.
   Usage: node shot_web.js <file://url> <out.png> [scrollText]
   Loads page, optionally scrolls the first element containing
   scrollText into view, waits for images, captures full page. */
"use strict";
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const URL = process.argv[2];
const OUT = process.argv[3];
const SCROLL_TEXT = process.argv[4] || "";
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PORT = 9231;

async function getWsUrl() {
  for (let i = 0; i < 50; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const list = await r.json();
      const page = list.find(t => t.type === "page");
      if (page && page.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
    } catch (e) { /* not up yet */ }
    await new Promise(r => setTimeout(r, 200));
  }
  throw new Error("chrome devtools endpoint never came up");
}

async function main() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "qb-shot-"));
  const chrome = spawn(CHROME, [
    "--headless=new", "--disable-gpu", "--no-first-run",
    `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
    "--window-size=1280,1000", "about:blank",
  ], { stdio: "ignore" });
  const ws = new WebSocket(await getWsUrl());
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let seq = 0;
  const pending = new Map();
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
  };
  const send = (method, params = {}) => new Promise((res) => {
    const id = ++seq; pending.set(id, res);
    ws.send(JSON.stringify({ id, method, params }));
  });
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1280, height: 1000, deviceScaleFactor: 1.25, mobile: false,
  });
  await send("Page.navigate", { url: URL });
  await new Promise(r => setTimeout(r, 6000));
  const ev = async (expr) => {
    const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
    return r.result && r.result.result ? r.result.result.value : undefined;
  };
  if (SCROLL_TEXT) {
    await ev(`(() => {
      const els = [...document.querySelectorAll('h1,h2,h3,div,section,p')];
      const el = els.find(e => e.children.length < 6 && e.innerText && e.innerText.includes(${JSON.stringify(SCROLL_TEXT)}));
      if (el) el.scrollIntoView({block: 'start'});
      return !!el;
    })()`);
    await new Promise(r => setTimeout(r, 2500));
  }
  const size = await ev(`({h: document.documentElement.scrollHeight, w: document.documentElement.scrollWidth})`);
  console.log("page size", JSON.stringify(size));
  const r = await send("Page.captureScreenshot", {
    format: "png", captureBeyondViewport: true,
    clip: { x: 0, y: 0, width: size.w, height: Math.min(size.h, 12000), scale: 1 },
  });
  fs.writeFileSync(OUT, Buffer.from(r.result.data, "base64"));
  console.log("wrote", OUT);
  ws.close();
  chrome.kill();
}

main().catch(e => { console.error("ERROR", e.message); process.exit(2); });
