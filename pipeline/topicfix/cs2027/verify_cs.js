#!/usr/bin/env node
/* Headless verify for CS FA2027 realignment against locally served staging.
   Usage: node pipeline/topicfix/cs2027/verify_cs.js http://127.0.0.1:8146/
   Env: CHROME=/path/to/chrome, SHOT=/path/out.png
   Asserts: CS topics show 2027 titles only (no old titles), loaded CS count
   == 181, search "packet switching" hits CS, search "dark web" (pruned
   old-only content) returns no CS hits. Screenshot of CS topics page. */
"use strict";
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const BASE = (process.argv[2] || "http://127.0.0.1:8146/").replace(/\/?$/, "/");
const CHROME = process.env.CHROME ||
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const SHOT = process.env.SHOT || "/tmp/cs2027-topics.png";
const PORT = 9224;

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
    await new Promise(r => setTimeout(r, 250));
  }
  throw new Error("chrome devtools endpoint never came up");
}

async function main() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "qb-cs2027-"));
  const chrome = spawn(CHROME, [
    "--headless=new", "--disable-gpu", "--no-first-run",
    `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`,
    "--window-size=1280,900", "about:blank",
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
    if (r.result && r.result.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400));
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

  await send("Page.navigate", { url: BASE + "#/" });
  await waitFor(`!!document.querySelector('[data-subject="cs"]')`, "home with CS");
  await ev(`document.querySelector('[data-subject="cs"]').click()`);
  await waitFor(`!!document.querySelector('[data-goto="topic"]')`, "cs topics");
  const topicsText = await ev(`document.querySelector('main').innerText`);
  ok(topicsText.includes("Computer hardware and operation"), "CS topics show 2027 title A1.1");
  ok(topicsText.includes("Machine learning approaches"), "CS topics show 2027 title A4.3");
  ok(topicsText.includes("Fundamentals of ADTs"), "CS topics show 2027 title B4.1");
  ok(!topicsText.includes("Systems in organizations"), "no old title 'Systems in organizations'");
  ok(!topicsText.includes("Creating the web"), "no old title 'Creating the web'");
  ok(!topicsText.includes("Modelling and simulation"), "no old title 'Modelling and simulation'");
  ok(!topicsText.includes("Unmapped"), "no Unmapped CS topic row");

  const shot = await send("Page.captureScreenshot", { format: "png" });
  if (shot.result && shot.result.data) {
    fs.writeFileSync(SHOT, Buffer.from(shot.result.data, "base64"));
    console.log("screenshot:", SHOT);
  }

  const n = await ev(`ensureSubjectLoaded('cs').then(()=> QB.questions.filter(q=>q.subject==='cs').length)`);
  ok(n === 181, `loaded CS count == 181 (got ${n})`);
  const codes = await ev(`[...new Set(QB.questions.filter(q=>q.subject==='cs').flatMap(q=>q.topicCodes||[q.topic]))].sort().join(',')`);
  console.log("CS codes in UI:", codes);
  ok(!codes.split(",").some(c => /^[1-7]\.\d$/.test(c) || /^[A-D]\.\d$/.test(c)),
     "no old-style CS codes in loaded questions");

  // search: 2027 term hits CS
  await send("Page.navigate", { url: BASE + "#/" });
  await waitFor(`!!document.getElementById("searchInput")`, "home search input");
  await ev(`(()=>{ const i=document.getElementById("searchInput"); i.focus(); i.value="packet switching"; i.dispatchEvent(new Event("input",{bubbles:true})); return true; })()`);
  await new Promise(r => setTimeout(r, 2500));
  const hitText = await ev(`document.body.innerText`);
  ok(hitText.includes("Computer Science") && /packet switching/i.test(hitText),
     "search 'packet switching' shows CS hit");

  // search: pruned old-only term returns no CS hits
  await ev(`(()=>{ const i=document.getElementById("searchInput"); i.focus(); i.select(); document.execCommand("selectAll",false,null); return true; })()`);
  await ev(`(()=>{ const i=document.getElementById("searchInput"); i.value="dark web"; i.dispatchEvent(new Event("input",{bubbles:true})); return true; })()`);
  await new Promise(r => setTimeout(r, 2500));
  const missText = await ev(`document.body.innerText`);
  const noMatches = /no match/i.test(missText);
  ok(noMatches || !missText.includes("Computer Science"),
     "search 'dark web' (pruned old-only) returns no CS hits");

  ws.close();
  chrome.kill();
  console.log(failures ? `RESULT FAIL (${failures})` : "RESULT OK");
  process.exit(failures ? 1 : 0);
}

main().catch(e => { console.error("ERROR", e.message); process.exit(2); });
