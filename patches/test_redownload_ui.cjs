// Offline test of the actual patched UI event bindings.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const ui = fs.readFileSync("upstream/qobuz_dl/gui/js/features/download/downloadStartPause.js", "utf8");
const html = fs.readFileSync("upstream/qobuz_dl/gui/index.html", "utf8");
assert.match(html, /id="dl-redownload-btn"[^>]*>Redownload<\/button>/);
async function main() {
  const calls = [], events = {}, elements = {};
  let confirmCount = 0, allow = false;
  for (const id of ["dl-btn", "dl-redownload-btn"]) {
    elements[id] = {dataset:{state:"idle"}, disabled:false, addEventListener:(type,fn)=>events[id]=fn};
  }
  const window = {QobuzGui:{features:{}}, confirm:()=>{confirmCount++; return allow;}};
  vm.runInNewContext(ui, {window,document:{getElementById:id=>elements[id],querySelectorAll:()=>[]}});
  const flow = window.QobuzGui.features.download.internals.bootstrapStartPause({
    getQueueUrlsText:()=>"https://example.invalid/playlist/1",
    startDownload:async payload=>{calls.push(payload);return {json:async()=>({ok:true,queued:1})};},
  });
  await events["dl-btn"]();
  assert.equal(calls.length,1); assert.equal(calls[0].redownload_confirmed,false); assert.equal(confirmCount,0);
  await events["dl-redownload-btn"]();
  assert.equal(calls.length,1); assert.equal(confirmCount,1);
  allow=true;
  await events["dl-redownload-btn"]();
  assert.equal(calls.length,2); assert.equal(calls[1].redownload_confirmed,true); assert.equal(confirmCount,2);
  await events["dl-btn"]();
  assert.equal(calls[2].redownload_confirmed,false);
  elements["dl-btn"].dataset.state="downloading";
  await events["dl-redownload-btn"]();
  assert.equal(calls.length,3); assert.equal(confirmCount,2);
  elements["dl-btn"].dataset.state="idle";
  await flow.startFromCurrentQueue();
  assert.equal(calls[3].redownload_confirmed,false);
  await flow.runStart(true, "/library/Playlist/Original.flac", "123");
  assert.equal(calls[4].history_redownload_path, "/library/Playlist/Original.flac");
  assert.equal(calls[4].urls, "https://play.qobuz.com/track/123");
  assert.equal(calls[4].redownload_confirmed,true);
  allow=false;
  await flow.runStart(true, "/library/Playlist/Original.flac", "123");
  assert.equal(calls.length,5);
  await flow.runStart(false,"","","https://play.qobuz.com/playlist/789",5000);
  assert.equal(calls.length,6);
  assert.equal(calls[5].urls,"https://play.qobuz.com/playlist/789");
  assert.equal(calls[5].redownload_confirmed,false);
  assert.equal(calls[5].history_redownload_path,undefined);
  await flow.runStart(false,"","","https://evil.invalid/playlist/789",5000);
  assert.equal(calls.length,6);
  console.log("Redownload and isolated collection download UI regression: passed");
}
main().catch(e=>{console.error(e);process.exitCode=1;});
