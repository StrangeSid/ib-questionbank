#!/usr/bin/env node
/* Verify English visuals on a deployed base URL via system Chrome CDP.
   Usage: node pipeline/topicfix/english-visuals/verify_live.js <baseUrl> <outDir>
   Checks: SL-filtered english-a P1 count, HL advertisement image loads
   (naturalWidth>0), cartoon + infographic images load; screenshots 3. */
"use strict";
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const BASE = (process.argv[2] || "https://exams.sidevv.xyz").replace(/\/?$/, "/");
const OUT = process.argv[3] || "/tmp/english-visuals-verify";
fs.mkdirSync(OUT, { recursive: true });
const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PORT = 9224;
let failures = 0;
const ok = (c, m) => { console.log((c ? "PASS " : "FAIL ") + m); if (!c) failures++; };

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
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "qb-engvis-"));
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
  const ev = async (expr) => {
    const r = await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
    if (r.result && r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 300));
    return r.result && r.result.result ? r.result.result.value : undefined;
  };
  const waitFor = async (pred, label, timeout = 60000) => {
    const t0 = Date.now();
    for (;;) {
      try { if (await ev(pred)) return true; } catch (e) { /* mid-nav */ }
      if (Date.now() - t0 > timeout) { ok(false, "waitFor " + label); return false; }
      await new Promise(r => setTimeout(r, 250));
    }
  };
  const shot = async (name) => {
    const r = await send("Page.captureScreenshot", { format: "png" });
    if (r.result && r.result.data) fs.writeFileSync(path.join(OUT, name), Buffer.from(r.result.data, "base64"));
  };

  await send("Page.navigate", { url: BASE + "#/" });
  await waitFor(`!!document.querySelector('[data-subject="english-a"]')`, "home with english-a");
  await ev(`ensureSubjectLoaded('english-a').then(()=>true)`);
  const counts = await ev(`(() => {
    const qs = QB.questions.filter(q => q.subject === 'english-a');
    const lv = (q) => (q.level || '');
    return {
      total: qs.length,
      byLevel: qs.reduce((a, q) => { a[lv(q)] = (a[lv(q)] || 0) + 1; return a; }, {}),
      slP1: qs.filter(q => lv(q) === 'SL' && /Paper 1/.test(q.prov || '')).map(q => q.id),
      hlP1: qs.filter(q => lv(q) === 'HL' && /Paper 1/.test(q.prov || '')).map(q => q.id),
    };
  })()`);
  console.log("COUNTS " + JSON.stringify(counts));
  ok(counts.slP1.length >= 14, `SL P1 records listed: ${counts.slP1.length} (>=14)`);
  ok(counts.hlP1.length >= 14, `HL P1 records listed: ${counts.hlP1.length} (>=14)`);

  const cases = [
    ["ENLL-HL-2026-05-TZ1-P1-text2", "hl-advertisement.png"],
    ["ENLL-HL-2026-05-TZ3-P1-text1", "hl-cartoon.png"],
    ["ENLL-HL-2025-05-TZ1-P1-text2", "hl-infographic.png"],
    ["ENLL-SL-2026-05-TZ1-P1-text2", "sl-advertisement.png"],
    ["ENLL-SL-2025-05-TZ1-P1-text1", "sl-apartment-ad.png"],
    ["ENLL-HL-2025-05-TZ1-P1-text1", "hl-apartment-ad.png"],
  ];
  for (const [id, png] of cases) {
    await send("Page.navigate", { url: BASE + "#/practice/" + encodeURIComponent(id) });
    await waitFor(`!!document.querySelector('.qfig img') || document.body.innerText.includes('Practice')`, id + " practice");
    await new Promise(r => setTimeout(r, 2500));
    await ev(`window.scrollTo(0, document.body.scrollHeight)`);
    await new Promise(r => setTimeout(r, 3500));
    await ev(`window.scrollTo(0, 0)`);
    await new Promise(r => setTimeout(r, 1200));
    const info = await ev(`(() => {
      const imgs = [...document.querySelectorAll('.qfig img')];
      return imgs.map(i => ({src: i.src.split('/').slice(-2).join('/'), nw: i.naturalWidth, nh: i.naturalHeight, complete: i.complete}));
    })()`);
    console.log(id + " IMGS " + JSON.stringify(info));
    ok(info.length >= 1 && info.every(i => i.nw > 0), id + " images loaded (naturalWidth>0)");
    ok(info.every(i => i.src.startsWith("english/") || i.src.includes("/english/")), id + " urls under /english/");
    await shot(png);
  }
  ws.close();
  chrome.kill();
  console.log(failures ? `RESULT FAIL (${failures})` : "RESULT OK");
  process.exit(failures ? 1 : 0);
}

main().catch(e => { console.error("ERROR", e.message); process.exit(2); });
