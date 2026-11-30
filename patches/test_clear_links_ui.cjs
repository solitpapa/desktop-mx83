const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const read = p => fs.readFileSync("upstream/qobuz_dl/gui/" + p, "utf8");
const html = read("index.html");
assert.match(html, /id="dl-clear-links"[^>]*>Clear Links<\/button>/);
assert.match(html, /<title>Qobuz-DL \| v1\.4\.1 \| Build R12<\/title>/);
const events = {}, elements = {}, persisted = [], cards = [];
let allowed = false, prompts = 0, removed = 0, timer;
function cls() {
  const values = new Set();
  return {add:(...x)=>x.forEach(v=>values.add(v)),remove:(...x)=>x.forEach(v=>values.delete(v)),contains:x=>values.has(x)};
}
for (const id of ["dl-url-input","dl-url-add","btn-mode-card","btn-mode-text","dl-urls","dl-clear-links","dl-btn","url-card","dl-queue","dl-queue-empty"]) {
  elements[id] = {value:"",disabled:false,style:{},dataset:{state:"idle"},classList:cls(),addEventListener:(type,fn)=>events[id+":"+type]=fn,querySelectorAll:()=>cards.slice()};
}
const window = {QobuzGui:{features:{},api:{queueApi:{persist:async p=>{persisted.push(p);}}}},confirm:()=>{prompts++;return allowed;},setTimeout:fn=>{timer=fn;return 1;}};
const document = {getElementById:id=>elements[id]||null,querySelectorAll:()=>cards};
const ctx = {window,document,setTimeout:()=>{throw Error("Unexpected delayed automatic removal");},clearTimeout:()=>{timer=null;}};
vm.runInNewContext(read("js/features/queue/queueInternals.js"),ctx);
vm.runInNewContext(read("js/features/download/downloadStatusHandler.js"),ctx);
const host = window.QobuzGui.features.queue.internals.bootstrap({getTrackStatusMap:()=>new Map(),syncSearchQueuedHighlights:()=>{}});
host.initUrlQueue();
const url = "https://example.invalid/track/1";
const card = {classList:cls(),querySelector:()=>null,remove:()=>{removed++;cards.splice(cards.indexOf(card),1);}};
cards.push(card); host.urlQueue.push({url,resolved:{type:"track"}}); elements["dl-urls"].value=url;
const status = window.QobuzGui.features.download.internals.bootstrapStatusHandler({
  getQueueIssues:()=>({findCardByUrl:()=>card,applyUrlErrorBadge:()=>{}}),
  findQueueItemByUrl:()=>host.urlQueue[0],albumQueueItemNeedsToStayVisible:()=>false,
  removeFromQueue:()=>{throw Error("Unexpected automatic removal");},
  refreshAlbumQueueCardMetas:()=>{}
});
status.handleStatus({type:"url_done",url});
assert.equal(host.urlQueue.length,1); assert.equal(removed,0); assert(card.classList.contains("dl-done"));
status.handleStatus({type:"url_error",url});
status.handleStatus({type:"dl_complete",paused:true});
assert.equal(host.urlQueue.length,1);
const clear = events["dl-clear-links:click"];
clear(); assert.equal(prompts,1); assert.equal(host.urlQueue.length,1);
allowed=true; window.isDownloading=true; clear(); assert.equal(prompts,1);
window.isDownloading=false; elements["dl-btn"].dataset.state="pausing";clear(); assert.equal(prompts,1);
elements["dl-btn"].dataset.state="idle";elements["dl-clear-links"].disabled=true;clear();assert.equal(prompts,1);
elements["dl-clear-links"].disabled=false;clear();assert.equal(prompts,2);assert.equal(host.urlQueue.length,0);assert.equal(removed,1);assert.equal(elements["dl-urls"].value,"");
timer();assert.equal(persisted.at(-1).items.length,0);
events["btn-mode-text:click"]();elements["dl-urls"].value=url+"\nhttps://example.invalid/track/2";elements["dl-url-input"].value="draft";
clear();assert.equal(prompts,3);assert.equal(elements["dl-urls"].value,"");assert.equal(elements["dl-url-input"].value,"");timer();assert.equal(persisted.at(-1).text_mode,true);assert.equal(persisted.at(-1).text_urls,"");
const issueCode=read("js/features/download/queueIssueBadges.js");
assert.doesNotMatch(issueCode,/setTimeout\(\(\) => remove\(q, card\)/);
console.log("Retain links, clear confirmation, card/text persistence and busy guards: passed");

const css = read("style.css");
const completed = css.match(/\.queue-card\.dl-done\s*\{([^}]+)\}/);
assert.ok(completed, "Completed card style must exist");
assert.match(completed[1], /\bopacity:\s*1\s*;/);
assert.match(completed[1], /\banimation:\s*none\s*;/);
assert.doesNotMatch(css, /dl-done-fade/);
console.log("Completed cards remain visible: CSS regression passed");
