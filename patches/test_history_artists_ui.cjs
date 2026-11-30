const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const g={core:{format:{formatAttachDur:n=>String(Math.floor(n/60))+":"+String(n%60).padStart(2,"0")}}};
vm.runInNewContext(fs.readFileSync("upstream/qobuz_dl/gui/js/core/trackIdentity.js","utf8"),{window:{QobuzGui:g}});
const ti=g.core.trackIdentity;
function card(path,title,artist="",extra={}){
 const nodes={".track-status-title":{textContent:title},".track-status-artist":{},".track-status-sub":{}};
 return {dataset:{audioPath:path,historyArtist:artist,trackNo:"2",durationSec:"160",...extra},querySelector:k=>nodes[k],nodes};
}
for(const [path,title,fallback,expected] of [
 ["/music/DÄHR, Lavito - Surface.flac","Surface","DÄHR","DÄHR, Lavito"],
 ["/music/Sigala, Ella Henderson - We Got Love  (Joel Corry Remix).flac","We Got Love","Sigala","Sigala, Ella Henderson"],
 ["/music/A - B - Night Flight (Original Mix).flac","Night Flight (Original Mix)","","A - B"],
 ["/music/A - B - C.flac","B - C","","A"],
 ["/music/02 - A, B - Song.flac","Song","A","A, B"],
 ["/music/Song.flac","Song","A, B","A, B"],
 ["/music/Various Artists - Song.flac","Song","Real Artist","Real Artist"],
 ["/music/Playlist/Song.flac","Song","",""],
 ["__GUI_PENDING__:slot:1","Song","Artist","Artist"],
 ["/music/<script> - Song.flac","Song","","<script>"],
 ["/music/Artist - A B.flac","A B","Other","Artist"]
]){
 const c=card(path,title,fallback);
 const prior=JSON.stringify(c.dataset);
 ti.applyTrackStatusSubLabel(c);
 assert.equal(c.nodes[".track-status-artist"].textContent,expected);
 assert.equal(c.nodes[".track-status-artist"].hidden,!expected);
 assert.equal(c.nodes[".track-status-title"].textContent,title);
 assert.match(c.nodes[".track-status-sub"].textContent,/2:40/);
 assert.equal(JSON.stringify(c.dataset),prior);
}
const c=card("/music/Replacement Artist - Replacement.flac","Original","Original Artist",{substituteLyricTitle:"Replacement",substituteLyricArtist:"Replacement Artist"});
assert.equal(ti.historyDisplayArtist(c),"Replacement Artist");
assert.match(fs.readFileSync("upstream/qobuz_dl/gui/js/features/history/historyCardRendering.js","utf8"),/class="track-status-artist" hidden/);
assert.match(fs.readFileSync("upstream/qobuz_dl/gui/js/features/history/historyHydratePersist.js","utf8"),/card\.dataset\.historyArtist = String\(it\.lyric_artist/);
assert.match(fs.readFileSync("upstream/qobuz_dl/gui/js/features/download/downloadStatusHandler.js","utf8"),/tcard\.dataset\.historyArtist = String\(ev\.lyric_artist/);
console.log("History artists: full filename, editions, Unicode, saved history, pending tracks, no title or key mutation passed");

const sample = card("/music/A, B - Why.flac", "Why?", "A");
ti.applyTrackStatusSubLabel(sample);
assert.equal(sample.nodes[".track-status-artist"].textContent,"A, B");
const multi = card("/music/102 - A, B - Song.flac","Song","A");
ti.applyTrackStatusSubLabel(multi);
assert.equal(multi.nodes[".track-status-artist"].textContent,"A, B");
const fresh = {status:"downloaded", audio_path:"/music/A.flac", detail:"A.flac"};
assert.equal(ti.isFreshAudioResult(fresh),true);
assert.equal(ti.isFreshAudioResult({...fresh,detail:"already-exists"}),false);
assert.equal(ti.isFreshAudioResult({...fresh,status:"failed"}),false);
assert.equal(ti.isFreshAudioResult({...fresh,audio_path:"/music/A.missing.txt"}),false);
const order=["a","b","a","c"];
let moved=null;
const completed={dataset:{trackKey:"a"},parentElement:{appendChild:x=>{moved=x}}};
assert.equal(ti.moveHistoryCardToEnd(order,completed),true);
assert.deepEqual(order,["b","c","a"]);
assert.equal(moved,completed);
const render=fs.readFileSync("upstream/qobuz_dl/gui/js/features/history/historyCardRendering.js","utf8");
assert.match(render,/setLyricConfidenceChip\(tags, confNum\)/);
assert.match(render,/\.lyrics-chip/);
const status=fs.readFileSync("upstream/qobuz_dl/gui/js/features/download/downloadStatusHandler.js","utf8");
assert.match(status,/if \(ti\?\.isFreshAudioResult\(ev\)\) \{\s*ti\.moveHistoryCardToEnd/);
assert.match(status,/ev\.confidence,/);
const hydrate=fs.readFileSync("upstream/qobuz_dl/gui/js/features/history/historyHydratePersist.js","utf8");
assert.match(hydrate,/move_to_end: ti\.isFreshAudioResult\(ev\)/);
assert.match(hydrate,/return items\.slice\(\);/);
console.log("R17 chronology, skip/failure protection, artist sanitation and confidence hooks passed");
