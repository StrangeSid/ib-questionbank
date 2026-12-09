#!/usr/bin/env node
/* Headless click-path check against a locally served copy of site/.
   Drives system Chrome over CDP (no npm deps; Node >= 22 for global WebSocket).
   Usage:
     python3 -m http.server 8137 --directory site &
     node site/tools/headless_check.js http://127.0.0.1:8137/
   Env: CHROME=/path/to/chrome (default: macOS Google Chrome.app).
   Exits non-zero on the first failed assertion. */
"use strict";
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const BASE = (process.argv[2] || "http://127.0.0.1:8137/").replace(/\/?$/, "/");
const CHROME = process.env.CHROME ||
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PORT = 9223;

let failures = 0;
function ok(cond, msg) {
  console.log((cond ? "PASS " : "FAIL ") + msg);
  if (!cond) failures++;
}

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
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "qb-headless-"));
  const chrome = spawn(CHROME, [
    "--headless=new", "--disable-gpu", "--no-first-run",
    `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
    "--window-size=1280,900", "about:blank",
  ], { stdio: "ignore" });

  const ws = new WebSocket(await getWsUrl());
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let seq = 0;
  const pending = new Map();
  const netUrls = [];
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    if (m.method === "Network.requestWillBeSent") netUrls.push(m.params.request.url);
  };
  const send = (method, params = {}) => new Promise((res) => {
    const id = ++seq; pending.set(id, res);
    ws.send(JSON.stringify({ id, method, params }));
  });
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Network.enable");

  const ev = async (expr) => {
    const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
    if (r.result && r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400));
    return r.result && r.result.result ? r.result.result.value : undefined;
  };
  const waitFor = async (pred, label, timeout = 60000) => {
    const t0 = Date.now();
    for (;;) {
      try { if (await ev(pred)) return true; } catch (e) { /* page mid-nav */ }
      if (Date.now() - t0 > timeout) { ok(false, "waitFor " + label); return false; }
      await new Promise(r => setTimeout(r, 250));
    }
  };
  const nav = async (url) => { await send("Page.navigate", { url }); };

  /* ---- 1. home: manifest only, no chunk fetches upfront ---- */
  await nav(BASE + "#/");
  await waitFor(`!!document.querySelector('[data-goto="set"]') && document.body.innerText.includes('Choose a')`, "home renders");
  const homeText = await ev(`document.body.innerText`);
  ok(homeText.includes("History"), "home lists History (non-launch subject, from manifest)");
  ok(homeText.includes("Design Technology"), "home lists Design Technology (dynamic subject)");
  ok(!netUrls.some(u => u.includes("__")), "no subject chunk fetched before any subject open");
  ok(netUrls.some(u => u.includes("manifest.json")), "manifest fetched at boot");

  /* ---- 2. Economics click-path: subject -> topic -> practice -> markscheme -> self-mark -> persist ---- */
  await ev(`document.querySelector('[data-subject="economics"]').click()`);
  await waitFor(`!!document.querySelector('[data-goto="topic"]')`, "economics topics");
  ok(netUrls.some(u => u.includes("economics__")), "economics chunks fetched lazily on open");
  await ev(`document.querySelector('[data-goto="topic"]').click()`);
  await waitFor(`!!document.querySelector('.qrow')`, "economics question list");
  await ev(`document.querySelector('.qrow').click()`);
  await waitFor(`!!document.querySelector('.pwork') || document.body.innerText.includes('Previous question')`, "practice page");
  const hasKey = await ev(`!!document.querySelector('[data-key="0"]')`);
  ok(hasKey, "practice shows View markscheme button for part 0");
  if (hasKey) {
    await ev(`document.querySelector('[data-key="0"]').click()`);
    await waitFor(`!!document.querySelector('.answerkey')`, "markscheme revealed");
  }
  await ev(`document.querySelector('[data-selfmark="got"]').click()`);
  await new Promise(r => setTimeout(r, 400));
  const ls = await ev(`localStorage.getItem('qb-state-v1')`);
  const st = JSON.parse(ls || "{}");
  ok(st.marksPart && Object.values(st.marksPart).includes("got"), "self-mark persisted to localStorage qb-state-v1");
  await send("Page.reload");
  await waitFor(`!!document.querySelector('[data-selfmark="got"]')`, "practice after reload");
  ok(await ev(`document.querySelector('[data-selfmark="got"]').getAttribute('aria-pressed') === 'true'`),
     "self-mark still shown after reload");

  /* ---- 3. History (non-launch, Pestle-only, unmapped topics) ---- */
  await nav(BASE + "#/");
  await waitFor(`!!document.querySelector('[data-subject="history"]')`, "home again");
  await ev(`document.querySelector('[data-subject="history"]').click()`);
  await waitFor(`!!document.querySelector('[data-goto="topic"]')`, "history topics");
  const histTopics = await ev(`document.querySelector('main').innerText`);
  ok(histTopics.includes("Unmapped"), "history topic list includes Unmapped topic row");
  await ev(`[...document.querySelectorAll('[data-goto="topic"]')].pop().click()`);
  await waitFor(`!!document.querySelector('.qrow')`, "history question list");
  await ev(`document.querySelector('.qrow').click()`);
  await waitFor(`document.body.innerText.includes('History') && document.body.innerText.includes('Practice') || !!document.querySelector('.pwork')`, "history practice");
  ok(true, "history practice page opened (non-launch subject click-path)");

  /* ---- 4. Predicted-labelled record ---- */
  await ev(`ensureSubjectLoaded('economics').then(()=>true)`);
  const predId = await ev(`(QB.questions.find(q=>q.subject==='economics' && q.type==='predicted') || {}).id`);
  ok(!!predId, "found predicted record in loaded economics: " + predId);
  if (predId) {
    await nav(BASE + "#/practice/" + encodeURIComponent(predId));
    await waitFor(`document.body.innerText.includes('Predicted')`, "predicted practice page");
    ok(true, "predicted practice page labelled: " + predId);
  }

  /* ---- 5. RevisionHub-provenance record ---- */
  await ev(`ensureSubjectLoaded('chemistry').then(()=>true)`);
  const rh = await ev(`(()=>{ const q = QB.questions.find(q=>q.subject==='chemistry' && q.canonicalLane==='revisionhub' && q.parts.length>=1); return q ? {id:q.id, prov:q.prov} : null; })()`);
  ok(!!rh, "found revisionhub-canonical record in chemistry: " + (rh && rh.id));
  if (rh) {
    await nav(BASE + "#/practice/" + encodeURIComponent(rh.id));
    await waitFor(`!!document.querySelector('.pwork') || document.body.innerText.includes('Previous question')`, "RH practice page");
    ok(true, "RH-provenance practice page opened: " + rh.id);
  }

  /* ---- 6. file:// fallback ---- */
  const fileUrl = "file://" + path.join(path.dirname(__dirname), "index.html");
  await nav(fileUrl + "#/");
  await waitFor(`document.body.innerText.includes('Choose a')`, "file:// home from fallback slice");
  const fileHome = await ev(`document.body.innerText.includes('Economics')`);
  ok(fileHome, "file:// home renders economics from sample-fallback.js");
  await ev(`document.querySelector('[data-subject="economics"]').click()`);
  await waitFor(`!!document.querySelector('[data-goto="topic"]')`, "file:// economics topics");
  ok(true, "file:// economics subject opens from bounded fallback slice");

  ws.close();
  chrome.kill();
  console.log(failures ? `RESULT FAIL (${failures})` : "RESULT OK");
  process.exit(failures ? 1 : 0);
}

main().catch(e => { console.error("ERROR", e.message); process.exit(2); });
