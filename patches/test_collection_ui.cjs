// Execute the actual collection controller in an offline DOM harness.
const fs=require("node:fs"), vm=require("node:vm"), assert=require("node:assert/strict");
const app=fs.readFileSync("upstream/qobuz_dl/gui/app.js","utf8");
const html=fs.readFileSync("upstream/qobuz_dl/gui/index.html","utf8");
assert.match(html,/id="my-collection"/);
assert.match(html,/id="sidebar-resizer"/);
const code=app.slice(app.indexOf("  function collectionUrl("),app.indexOf("  // ── Init ─"));
class El {
 constructor(){this.children=[];this.handlers={};this.value="";this.textContent="";this.dataset={};this.flags=new Set();this.classList={contains:x=>this.flags.has(x),toggle:(x,v)=>v?this.flags.add(x):this.flags.delete(x)};}
 addEventListener(t,fn){this.handlers[t]=fn;}
 setAttribute(k,v){this[k]=v;}
 removeAttribute(k){delete this[k];}
 appendChild(node){this.children.push(node);return node;}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(){this.children=[];}
}
const ids=["my-collection","collection-kind","collection-status","collection-items","collection-search","collection-more","collection-back","collection-refresh","status-dot","dl-btn"];
const elements=Object.fromEntries(ids.map(i=>[i,new El()]));
elements["collection-kind"].value="playlists"; elements["status-dot"].flags.add("connected"); elements["dl-btn"].dataset.state="idle";
const calls=[], queued=[], downloads=[];let allow=true;
const context={QG:{features:{search:{}}},document:{getElementById:i=>elements[i],createElement:()=>new El(),createElementNS:()=>new El()},window:{confirm:()=>allow}, URLSearchParams,
 api:{getJson:async url=>{calls.push(url);const p=new URL(url,"http://local").searchParams;
  if(p.get("playlist_id"))return {data:{ok:true,items:[{id:"8",type:"track",title:"Track",artist:"Artist",cover:"https://static.qobuz.com/test.jpg",quality:"HI-RES",maximum_bit_depth:24,maximum_sampling_rate:96000,duration_sec:196,release_year:"2023"}],next_offset:1,has_more:false}};
  const offset=Number(p.get("offset"));return {data:{ok:true,items:[{id:String(offset+1),type:"playlist",title:"Playlist "+offset,artist:"",tracks_count:3}],next_offset:offset+1,has_more:offset<1}};
 }},
 _queueHost:{addCollectionUrl:url=>queued.push(url)},_downloadStartPauseHost:{runStart:async(...a)=>downloads.push(a)}
};
const searchSrc=fs.readFileSync("upstream/qobuz_dl/gui/js/features/search/searchController.js","utf8");
const shared=searchSrc.slice(searchSrc.indexOf("  function _searchResultDisplayLines("),searchSrc.indexOf("  function _updateSearchResultsHeader("));
vm.runInNewContext('const g={core:{format:{formatAttachDur:n=>Math.floor(n/60)+":"+String(n%60).padStart(2,"0")}}};\n'+shared+'\nQG.features.search.buildCollectionRow=(r,a)=>_buildSearchResultRow(r,0,a);QG.features.search.catalogQualityTip=catalogQualityTip;',context);
vm.runInNewContext(code,context);
const tick=()=>new Promise(r=>setImmediate(r));
async function main(){
 context.bindMyCollection(Promise.resolve());
 assert.equal(calls.length,0);
 elements["my-collection"].open=true;elements["my-collection"].handlers.toggle();await tick();
 assert.equal(calls.length,1);assert.equal(elements["collection-items"].children.length,1);
 await elements["collection-more"].handlers.click();await tick();assert.equal(elements["collection-items"].children.length,2);
 const actions=elements["collection-items"].children[0].children[0].children[2].children;
 await actions[1].handlers.click();assert.deepEqual(queued,["https://play.qobuz.com/playlist/1"]);
 allow=false;await actions[2].handlers.click();assert.equal(downloads.length,0);
 allow=true;await actions[2].handlers.click();assert.equal(downloads[0][3],"https://play.qobuz.com/playlist/1");
 elements["dl-btn"].dataset.state="downloading";await actions[2].handlers.click();assert.equal(downloads.length,1);
 elements["dl-btn"].dataset.state="idle";
 actions[0].handlers.click();await tick();assert.match(calls.at(-1),/playlist_id=1/);
 const trackRow=elements["collection-items"].children[0].children[0];
 assert.equal(trackRow.children[0].src,"https://static.qobuz.com/test.jpg");
 const meta=trackRow.children[1].children.at(-1);
 assert.equal(meta.children[0].children[0].src,"/gui/hi-res.jpg");
 assert.match(meta.children[0]["data-tip"],/24-bit.*96 kHz/);
 assert.match(meta.children.at(-1).textContent,/3:16.*2023/);
 assert.match(context.QG.features.search.catalogQualityTip({quality:null}),/unknown/i);
 const trackActions=elements["collection-items"].children[0].children[0].children[2].children;
 await trackActions[1].handlers.click();assert.equal(downloads[1][3],"https://play.qobuz.com/track/8");
 elements["collection-back"].handlers.click();await tick();assert.equal(elements["collection-items"].children.length,1);
 elements["collection-search"].value="not present";elements["collection-search"].handlers.input();assert.equal(elements["collection-items"].children.length,0);
 assert.equal(context.collectionUrl({type:"track",id:"https://bad"}),"");
 console.log("Collection UI: lazy load, pagination, queue, isolated download, confirmation, busy guard, playlist browse and filter passed");
}
main().catch(e=>{console.error(e);process.exitCode=1;});
