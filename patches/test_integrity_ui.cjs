const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const app = fs.readFileSync("upstream/qobuz_dl/gui/app.js","utf8");
const html = fs.readFileSync("upstream/qobuz_dl/gui/index.html","utf8");
assert.match(html,/id="dl-verify-existing"/);
assert.match(html,/id="dl-export-integrity"/);
const code = app.slice(app.indexOf("  const integrityLabels ="),app.indexOf("  function _dispatchDownloadStatusEvent"));
const summary = {textContent:""};
const calls = [];
function createElement() {
  return {dataset:{},setAttribute(){},addEventListener(type, cb){this.click=cb;},remove(){this.removed=true;}};
}
function card(path,id,replacement=false) {
  const elements = [];
  const tags = {querySelector:s=>elements.find(e=>e.className.split(" ").includes(s.slice(1))&&!e.removed),appendChild:e=>elements.push(e)};
  return {dataset:{audioPath:path,slotTrackId:id,resolvedBy:replacement?"search":""},querySelector:()=>tags,tags};
}
const a = card("/library/a.flac","123"), b = card("/library/b.flac","456",true);
const context = {_trackStatusMap:new Map([["a",a],["b",b]]),document:{getElementById:()=>summary,createElement},window:{isDownloading:false},_downloadStartPauseHost:{runStart:(...args)=>calls.push(args)}};
vm.runInNewContext(code,context);
context.applyIntegrityRows([{audio_path:"/library/a.flac",track_id:"123",file_status:"md5-and-stream",attempt_status:"md5-mismatch",previous_kept:1}]);
assert.equal(a.tags.querySelector(".flac-integrity-chip").textContent,"MD5 Mismatch · Original kept");
assert.match(a.tags.querySelector(".flac-integrity-chip").title,/Last file check: FLAC Verified/);
assert.equal(b.tags.querySelector(".flac-integrity-chip").textContent,"Not Verified");
assert.equal(b.tags.querySelector(".history-redownload-track"),undefined);
a.tags.querySelector(".history-redownload-track").click({preventDefault(){},stopPropagation(){}});
assert.deepEqual(calls,[[true,"/library/a.flac","123"]]);
context.window.isDownloading=true;
a.tags.querySelector(".history-redownload-track").click({preventDefault(){},stopPropagation(){}});
assert.equal(calls.length,1);
assert.match(summary.textContent,/1 failed download attempts/);
console.log("Integrity status and single-track redownload UI regression passed");
