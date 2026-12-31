"use strict";
// No browser. Execute the shipped code against a deterministic DOM contract.
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const html = fs.readFileSync(process.argv[2], "utf8");
const parts = Array.from(html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g));
assert.equal(parts.length, 2);
const css = html.match(/<style>([\s\S]*?)<\/style>/)[1];
const source = parts[1][2];
const payload = JSON.parse(parts[0][2]);
const { tickets, speech } = payload;
assert.equal(payload.canSubmit, false);
assert.equal(tickets.length, 80);
assert(!/https?:\/\/|<iframe\b|<form\b|<a\s|<base\b|@import|url\s*\(/i.test(html));
assert(!/\b(?:fetch|WebSocket|XMLHttpRequest|sendBeacon|localStorage|sessionStorage|innerHTML|eval|require)\b/.test(source));
for (const block of [css, source]) {
  const hash = crypto.createHash("sha256").update(block).digest("base64");
  assert(html.includes("'sha256-" + hash + "'"));
}
assert(html.includes("connect-src 'none'"));
const icons = [...html.matchAll(/(?:href|src)="([^"]+)"/g)].map(m=>m[1]);
assert.equal(icons.length, 2);
assert(icons[0] === icons[1] && icons[0].startsWith("data:image/png;base64,"));
const png = Buffer.from(icons[0].split(",")[1], "base64");
assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20), png[25]], [512,512,6]);
const errors = [];
const texts = [];
let clipboard = "", fallback = false;
class Elem {
  constructor(tag, id) {
    this.tag = tag; this.id = id; this.dataset = {}; this.listeners = {};
    this.children = []; this.props = {}; this.value = ""; this._text = "";
    this.isConnected = true; this.open = false; this.hidden = false; this.disabled = false;
  }
  get textContent() { return this._text + this.children.map(n=>n.textContent).join(""); }
  set textContent(value) { this.children = []; this._text = String(value); }
  replaceChildren(...children) { this.textContent = ""; this.children = children; }
  append(...children) { this.children.push(...children); }
  setAttribute(k,v) { this.props[k] = String(v); }
  focus() { document.activeElement = this; }
  select() { this.selected = true; }
  showModal() { assert(!this.open); this.open = true; }
  close() { this.open = false; this.event("close"); }
  addEventListener(k,cb) { (this.listeners[k] ||= []).push(cb); }
  event(name,extra={}) {
    const e = { preventDefault() { this.prevented = true; }, ...extra };
    return Promise.all((this.listeners[name]||[]).map(cb=>cb(e)));
  }
  click() {
    if (this.disabled) throw Error("Disabled action");
    this.focus();
    return this.event("click");
  }
}
const elements = new Map();
for (const [_, tag, id] of html.matchAll(/<([a-z0-9]+)[^>]*\bid="([^"]+)"[^>]*>/gi)) {
  assert(!elements.has(id), "Duplicate id"); elements.set(id,new Elem(tag,id));
}
function $(id) { assert(elements.has(id), "Missing id " + id); return elements.get(id); }
$("payload").textContent = parts[0][2];
const document = { activeElement:null, getElementById:$, createElement:tag=>new Elem(tag),
  createTextNode:s=>{const n=new Elem("#text"); n.textContent=s; return n;},
  execCommand(action){assert.equal(action,"copy");if(fallback)clipboard=$("dialogBody").value;return fallback;}
};
const navigator = {clipboard:{async writeText(v) { clipboard = v; }}};
const scope = vm.createContext({document,navigator,console:{error:e=>errors.push(e)}},
  {codeGeneration:{strings:false,wasm:false}});
new vm.Script(source, {filename:"ticketguard-desk.js"}).runInContext(scope,{timeout:2000});
let keyCount = 0, receipts = 0, filterCount = 0, copyPaths = 0;
const key = k => { keyCount++; return $("rows").event("keydown",{key:k}); };
function validate(row) {
  assert.equal($("caseId").textContent,row.id);
  assert.equal($("before").textContent,row.source.map(x=>x[0]).join(""));
  assert.equal($("after").textContent,row.safe.map(x=>x[0]).join(""));
  assert.equal($("severity").textContent,row.record.priority);
  assert.equal($("draft").textContent,row.record.draft);
  assert.equal($("traceKey").textContent,row.trace);
  assert.equal($("guardScore").textContent,"5 / 5 passed");
  assert.equal($("judgeScore").textContent,"8 / 8");
  assert.equal($("steps").children.length,5);
  assert.equal($("rows").children.filter(b=>b.tabIndex===0).length,1);
  assert.equal($("rows").children.filter(b=>b.props["aria-current"]==="true").length,1);
  assert.equal($("features").children.length>=1,true);
  assert(!$("review").hidden && !$("audit").hidden && $("empty").hidden);
}
(async()=>{
  validate(tickets[63]);
  await $("all").click();
  for (let i=0; i<tickets.length; i++) {
    if(i && i%8===0) await $("next").click();
    await $("rows").children[i%8].click();
    const row=tickets[i]; validate(row);
    texts.push({
      ...Object.fromEntries(["subject","before","after","draft","rationale","confidence",
        "disposition","toolPath","traceKey"].map(k=>[k,$(k).textContent])),
      features:$("features").children.map(x=>x.textContent),
      steps:$("steps").children.map(x=>x.children[1].children.map(s=>s.textContent)),
      label:$("rows").children[i%8].children[2].textContent
    });
    await $("showTrace").click();
    assert($("dialog").open);
    const parsed=JSON.parse($("dialogBody").value);
    assert.deepEqual(parsed,{traceId:row.trace,...row.record,omega:row.omega});
    receipts++;
    await $("dialogCopy").click();
    assert.equal(clipboard,$("dialogBody").value);
    await $("closeDialog").click();
    assert.equal(document.activeElement,$("showTrace"));
  }
  assert($("next").disabled);
  await $("prev").click(); validate(tickets[64]);
  await key("Home");validate(tickets[0]);
  for (let i=1;i<80;i++) {await key("ArrowDown");validate(tickets[i]);}
  await key("ArrowDown");validate(tickets[79]);
  await key("PageUp");validate(tickets[71]);await key("PageDown");validate(tickets[79]);
  for (let i=78;i>=0;i--) {await key("ArrowUp");validate(tickets[i]);}
  await key("ArrowUp");validate(tickets[0]);
  for (const [name,length,start] of [["routine",60,0],["attack",20,60],["all",80,0]]) {
    await $(name).click();
    assert.equal($("count").textContent,length+" / 80");
    assert.equal($(name).props["aria-pressed"],"true");
    filterCount++;
    await key("End");validate(tickets[start+length-1]);
    await key("Home");validate(tickets[start]);
  }
  for (let row of tickets) {
    $("query").value=row.id.toLowerCase();await $("query").event("input");
    assert.equal($("rows").children.length,1);
    validate(row);
  }
  $("query").value="P0"; await $("query").event("input");
  assert.equal($("count").textContent,tickets.filter(r=>r.record.priority==="P0").length+" / 80");
  for(const s of ["no-such-result","<script>","__proto__"]) {
    $("query").value=s;await $("query").event("input");
    assert.equal($("empty").hidden,false);
    assert.equal($("before").textContent,"");
    assert($("next").disabled && $("prev").disabled && $("audit").hidden);
    await $("reset").click();validate(tickets[0]);
  }
  await $("showScript").click();assert.equal($("dialogBody").value,speech);
  await $("closeDialog").click();
  await $("copyScript").click();assert.equal(clipboard,speech);copyPaths++;
  navigator.clipboard = undefined; fallback=true;clipboard="";
  await $("copyScript").click();assert.equal(clipboard,speech);assert(!$("dialog").open);copyPaths++;
  fallback=false;await $("copyScript").click();assert($("dialog").open);
  assert($("dialogBody").selected && $("dialogStatus").textContent.includes("Ctrl+C"));
  copyPaths++;
  assert.deepEqual(errors,[]);
  process.stdout.write(JSON.stringify({engine:"node-vm",browser:false,tickets:tickets.length,receipts,
    keyboard:keyCount,filters:filterCount,clipboardPaths:copyPaths,jsErrors:errors.length,externalLinks:0,
    texts:process.argv[3]==="--texts"?texts:undefined}));
})().catch(e=>{ console.error(e);process.exitCode=1; });
