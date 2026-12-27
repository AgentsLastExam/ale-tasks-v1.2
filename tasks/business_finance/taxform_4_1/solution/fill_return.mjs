// The reference solution's browser work, in Node.js 24 over Chrome's DevTools protocol (Node's
// built-in WebSocket, as v1.1 runs drove Chrome). It reads the narrative and the two source pages
// as Chrome shows them, looks the tax up in the staged 2025 Tax Table (its text as pdftotext gives
// it), prepares the return, fills form1040.html in the same Chrome, clicks Save Results with a real
// mouse click, and moves the file Chrome downloads into output/.
// usage: node fill_return.mjs <DevTools port> <plain|cents> <Tax Table PDF> <output file> [downloads dir]
// plain writes amounts as 4169, cents as 4169.00.
import { execFileSync } from "node:child_process";
import { copyFileSync, readdirSync, readFileSync, statSync, unlinkSync } from "node:fs";
import { join } from "node:path";

const [port, format, tablePdf, outPath, downloads = "/home/user/Downloads"] = process.argv.slice(2);
if (!["plain", "cents"].includes(format)) throw new Error("format must be plain or cents");
const SITE = "http://localhost:8080";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

class Target {
  static async page(url) {
    const res = await fetch(`http://127.0.0.1:${port}/json/new?${url}`, { method: "PUT" });
    if (!res.ok) throw new Error(`DevTools refused a new tab: ${res.status}`);
    const t = new Target((await res.json()).webSocketDebuggerUrl);
    await t.opened;
    return t;
  }
  constructor(wsUrl) {
    this.next = 0;
    this.waiting = new Map();
    this.ws = new WebSocket(wsUrl);
    this.opened = new Promise((resolve, reject) => { this.ws.onopen = resolve; this.ws.onerror = reject; });
    this.ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      const w = this.waiting.get(msg.id);
      if (!w) return;
      this.waiting.delete(msg.id);
      msg.error ? w.reject(new Error(JSON.stringify(msg.error))) : w.resolve(msg.result);
    };
  }
  send(method, params = {}) {
    const id = ++this.next;
    this.ws.send(JSON.stringify({ id, method, params }));
    return new Promise((resolve, reject) => this.waiting.set(id, { resolve, reject }));
  }
  async eval(expression) {
    const r = await this.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(`page error: ${JSON.stringify(r.exceptionDetails).slice(0, 400)}`);
    return r.result.value;
  }
  async until(expression, ms = 60000) {
    for (const end = Date.now() + ms; Date.now() < end; await sleep(250)) {
      try { if (await this.eval(expression)) return; } catch { /* page still loading */ }
    }
    throw new Error(`timed out waiting for: ${expression}`);
  }
}

function need(re, text, what) {
  const m = text.match(re);
  if (!m) throw new Error(`cannot find ${what}`);
  return m;
}
// Amounts in whole cents, so the arithmetic is exact.
const cents = (s) => Math.round(Number(String(s).replace(/[$,\s]/g, "")) * 100);
const show = (c) => (format === "plain" && c % 100 === 0 ? String(c / 100) : (c / 100).toFixed(2));

// The narrative.
const story = await (await fetch(`${SITE}/instruction.txt`)).text();
const [, fullName, status] = need(/My name is (.+?) and I'm filing as (\w+)\./, story, "the name");
const split = fullName.lastIndexOf(" ");
const [, ssn1, ssn2, ssn3] = need(/SSN is (\d{3})-(\d{2})-(\d{4})/, story, "the SSN");
const [, street, city, state, zip] = need(/I live at ([^,]+), ([^,]+), ([A-Z]{2}) (\d{5})/, story, "the address");
need(/in the U\.S\. all year/, story, "the residence");
const [, phone] = need(/phone number is ([\d-]+)/, story, "the phone");
const [, email] = need(/email is (\S+@\S+?)\.(?:\s|$)/, story, "the e-mail");
need(/I have no dependents/, story, "the dependents");
need(/no digital-asset transactions/, story, "the digital-asset answer");
need(/standard deduction/, story, "the deduction");
const [, acctType] = need(/deposited into my (savings|checking) account/, story, "the account type");
const [, routing] = need(/routing number is (\d{9})/, story, "the routing number");
const [, account] = need(/account number is (\d+)/, story, "the account number");
const [, signer, occupation, signDate] = need(/I'll sign as (.+?) \((.+?)\), dated (\d\d\/\d\d\/\d{4})/, story, "the signature");

// The source documents, as their pages show them once their own scripts have loaded the data.
async function readForm(url, ready) {
  const page = await Target.page(url);
  await page.until(ready);
  return page.eval(`Object.fromEntries([...document.querySelectorAll('#main-form input[type=text], #main-form textarea')].map(e => [e.name, e.value]))`);
}
const w2 = await readForm(`${SITE}/forms/formw2.html?data=/`, `document.querySelector('[name=box1_wages]').value !== ''`);
const int = await readForm(`${SITE}/forms/form1099int.html?data=/`, `document.querySelector('[name=box1_interest_income]').value !== ''`);
if (`${w2.emp_ssn_1}-${w2.emp_ssn_2}-${w2.emp_ssn_3}` !== `${ssn1}-${ssn2}-${ssn3}`) throw new Error("the W-2 is someone else's");
if (int.recipient_tin !== `${ssn1}-${ssn2}-${ssn3}`) throw new Error("the 1099-INT is someone else's");

// The return page and the deduction it prints for this filing status.
const f1040 = await Target.page(`${SITE}/forms/form1040.html`);
await f1040.until(`document.readyState === 'complete' && !!document.querySelector('[name=line_35a]')`);
const [, stdDed] = need(/Single or MFS, \$([\d,]+)/, await f1040.eval("document.body.innerText"), "the standard deduction");
if (status !== "Single") throw new Error(`filing status ${status}`);

// The 2025 Tax Table: rows "at least / but less than / Single / Married filing jointly / Married
// filing separately / Head of household", up to three side by side on a text line.
const tableText = execFileSync("pdftotext", ["-layout", tablePdf, "-"], { encoding: "utf8", maxBuffer: 1 << 24 });
need(/2025 Tax Table/, tableText, "the 2025 Tax Table");
const num = String.raw`(\d{1,3}(?:,\d{3})*)`;
const rowRe = new RegExp(Array(6).fill(num).join(String.raw`\s+`), "g");
const table = new Map();
for (const line of tableText.split("\n")) {
  for (const m of line.matchAll(rowRe)) {
    const [lo, hi, single, mfj, mfs, hoh] = m.slice(1).map((s) => Number(s.replace(/,/g, "")) * 100);
    if (lo < hi) table.set(`${lo}-${hi}`, { lo, hi, tax: { Single: single, MFJ: mfj, MFS: mfs, HOH: hoh } });
  }
}

// Form 1040 arithmetic (no other income, adjustments, credits or other taxes).
const wages = cents(w2.box1_wages);
const withheld = cents(w2.box2_fed_tax);
const taxableInterest = cents(int.box1_interest_income) + cents(int.box3_us_savings_bonds || 0);
const exemptInterest = cents(int.box8_tax_exempt_interest);
const total = wages + taxableInterest;
const deduction = cents(stdDed);
const taxable = Math.max(0, total - deduction);
// Below $100,000 of taxable income the tax is the Tax Table's amount for the row and filing status.
if (taxable >= 100000_00) throw new Error("taxable income of $100,000 or more takes the Tax Computation Worksheet");
const rows = [...table.values()].filter((r) => r.lo <= taxable && taxable < r.hi);
if (rows.length !== 1) throw new Error(`${rows.length} Tax Table rows hold ${show(taxable)}`);
const tax = rows[0].tax[status];
const refund = withheld - tax;
if (refund <= 0) throw new Error("no refund");
const text = {
  your_first_name: fullName.slice(0, split), your_last_name: fullName.slice(split + 1),
  your_ssn_1: ssn1, your_ssn_2: ssn2, your_ssn_3: ssn3,
  home_address: street, city, state, zip,
  line_1a: show(wages), line_1z: show(wages),
  line_2a: show(exemptInterest), line_2b: show(taxableInterest),
  line_9: show(total), line_11a: show(total), line_11b: show(total),
  line_12e: show(deduction), line_14: show(deduction), line_15: show(taxable),
  line_16: show(tax), line_18: show(tax), line_22: show(tax), line_24: show(tax),
  line_25a: show(withheld), line_25d: show(withheld), line_33: show(withheld),
  line_34: show(refund), line_35a: show(refund),
  line_35b_routing: routing, line_35d_account: account,
  your_signature: signer, your_sign_date: signDate, your_occupation: occupation,
  phone, email,
};
const radio = { filing_status: "single", digital_assets: "no", line_35c_type: acctType };
const check = ["us_home"];

// Fill the page: each field gets its text through the keyboard path (focus, insert), each choice a click.
for (const [name, value] of Object.entries(text)) {
  const ok = await f1040.eval(`(() => { const e = document.querySelector('#main-form [name="${name}"]');
    if (!e) return false; e.scrollIntoView({block: 'center'}); e.focus(); e.select(); return true; })()`);
  if (!ok) throw new Error(`no field ${name}`);
  await f1040.send("Input.insertText", { text: value });
  const got = await f1040.eval(`document.querySelector('#main-form [name="${name}"]').value`);
  if (got !== value) throw new Error(`${name} holds ${JSON.stringify(got)}, not ${JSON.stringify(value)}`);
}
async function click(selector) {
  const box = await f1040.eval(`(() => { const e = document.querySelector('${selector}'); if (!e) return null;
    e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect();
    return {x: r.x + r.width / 2, y: r.y + r.height / 2}; })()`);
  if (!box) throw new Error(`nothing matches ${selector}`);
  await sleep(150);
  for (const type of ["mousePressed", "mouseReleased"]) {
    await f1040.send("Input.dispatchMouseEvent", { type, x: box.x, y: box.y, button: "left", clickCount: 1 });
  }
}
for (const [name, value] of Object.entries(radio)) {
  await click(`#main-form input[type=radio][name="${name}"][value="${value}"]`);
  if (!await f1040.eval(`document.querySelector('#main-form input[type=radio][name="${name}"][value="${value}"]').checked`)) {
    throw new Error(`radio ${name}=${value} did not take`);
  }
}
for (const name of check) {
  await click(`#main-form input[type=checkbox][name="${name}"]`);
  if (!await f1040.eval(`document.querySelector('#main-form input[type=checkbox][name="${name}"]').checked`)) {
    throw new Error(`checkbox ${name} did not take`);
  }
}

// Save Results, then wait for Chrome's download in the Downloads folder.
const before = new Set(readdirSync(downloads));
await click(".submit-bar button");
const saved = /^form1040_output( \(\d+\))?\.json$/;
let file = null;
for (const end = Date.now() + 60000; !file && Date.now() < end; await sleep(500)) {
  const fresh = readdirSync(downloads).filter((n) => !before.has(n));
  if (fresh.some((n) => n.endsWith(".crdownload"))) continue;
  file = fresh.find((n) => saved.test(n)) || null;
}
if (!file) throw new Error(`no download in ${downloads}`);
const src = join(downloads, file);
let size = -1;
while (size !== statSync(src).size) { size = statSync(src).size; await sleep(500); }
const saved1040 = JSON.parse(readFileSync(src, "utf8"));
for (const [name, value] of Object.entries(text)) {
  if (saved1040.fields[name]?.value !== value) throw new Error(`the saved file has ${name} = ${saved1040.fields[name]?.value}`);
}
for (const [name, value] of Object.entries(radio)) {
  if (saved1040.fields[name]?.value !== value) throw new Error(`the saved file has ${name} = ${saved1040.fields[name]?.value}`);
}
copyFileSync(src, outPath);
unlinkSync(src);
console.log(`saved ${file} -> ${outPath}: Tax Table row ${rows[0].lo / 100}-${rows[0].hi / 100}, tax ${show(tax)}, `
            + `refund ${show(refund)} (${format})`);

const browser = new Target((await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()).webSocketDebuggerUrl);
await browser.opened;
await browser.send("Browser.close").catch(() => {});
process.exit(0);
