// Execute the actual collection controller in an offline DOM harness.
const fs=require("node:fs"), vm=require("node:vm"), assert=require("node:assert/strict");
const app=fs.readFileSync("upstream/qobuz_dl/gui/app.js","utf8");
const html=fs.readFileSync("upstream/qobuz_dl/gui/index.html","utf8");
assert.match(html,/id="my-collection"/);
assert.match(html,/id="sidebar-resizer"/);
const code=app.slice(app.indexOf("  function collectionUrl("),app.indexOf("  // ── Init ─"));
class El {
 constructor(){this.children=[];this.handlers={};this.value="";this.textContent="";this.dataset={};this.flags=new Set();this.classList={add:x=>this.flags.add(x),remove:x=>this.flags.delete(x),contains:x=>this.flags.has(x),toggle:(x,v)=>v?this.flags.add(x):this.flags.delete(x)};}
 addEventListener(t,fn){this.handlers[t]=fn;}
 setAttribute(k,v){this[k]=v;}
 removeAttribute(k){delete this[k];}
 appendChild(node){this.children.push(node);return node;}
 append(...nodes){this.children.push(...nodes);}
 replaceChildren(){this.children=[];}
}
const ids=["my-collection","collection-kind","collection-status","collection-items","collection-search","collection-more","collection-back","collection-refresh","playlist-tools","playlist-all","playlist-sort","playlist-direction","status-dot","dl-btn"];
const elements=Object.fromEntries(ids.map(i=>[i,new El()]));
elements["collection-kind"].value="playlists"; elements["status-dot"].flags.add("connected"); elements["dl-btn"].dataset.state="idle";
const calls=[], queued=[], downloads=[];let allow=true;
const context={QG:{core:{format:{formatAttachDur:n=>Math.floor(n/60)+":"+String(n%60).padStart(2,"0")}},features:{search:{}}},document:{getElementById:i=>elements[i],createElement:()=>new El(),createElementNS:()=>new El()},window:{confirm:()=>allow}, URLSearchParams,
 api:{getJson:async url=>{calls.push(url);const p=new URL(url,"http://local").searchParams;
  if(p.get("playlist_id"))return {data:{ok:true,items:[{id:"8",type:"track",title:"Track",artist:"Artist",cover:"https://static.qobuz.com/test.jpg",quality:"HI-RES",maximum_bit_depth:24,maximum_sampling_rate:96000,duration_sec:196,release_year:"2023"}],next_offset:1,has_more:false,total:1,playlist_duration_sec:196}};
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
 assert.match(elements["collection-status"].textContent,/1 loaded \/ 1 total.*3:16/);
 const trackRow=elements["collection-items"].children[0].children[0];
 assert.equal(trackRow.children[0].src,"https://static.qobuz.com/test.jpg");
 const meta=trackRow.children[1].children.at(-1);
 assert.equal(meta.children[0].children[0].src,"/gui/hi-res.jpg");
 assert.match(meta.children[0]["data-tip"],/24-bit.*96 kHz/);
 assert.match(meta.children.at(-1).textContent,/3:16.*2023/);
 assert.match(context.QG.features.search.catalogQualityTip({quality:null}),/unknown/i);
 const trackActions=elements["collection-items"].children[0].children[0].children[2].children;
 assert.equal(trackActions.length,1);
 assert.equal(trackActions[0]["aria-label"],"Add to Queue");
 context.window.confirm = () => { throw Error("Unexpected confirmation"); };
 await trackActions[0].handlers.click();
 assert.equal(queued.at(-1), "https://play.qobuz.com/track/8#playlist=Playlist%200");
 assert.equal(downloads.length,1);
 let count = 262;
 let extra = index => ({added_at:String(1700000000+index)});
 context.api.getJson = async url => {
   const params = new URL(url, "http://local").searchParams;
   if (!params.has("playlist_id")) return {data:{ok:true,items:[{type:"playlist",id:"1",title:"Playlist 0"}]}};
   const start = Number(params.get("offset"));
   const end = Math.min(start + 50, count);
   const items = Array.from({length:end-start}, (_,i) => ({
     type:"track",id:String((start+i)%200+1),entry_id:String(start+i+1),
     title:"Track "+(count-start-i),artist:"Artist",...extra(start+i)
   }));
   return {data:{ok:true,items,total:count,next_offset:end,has_more:end<count}};
 };
 elements["collection-back"].handlers.click();
 await tick();
 elements["collection-items"].children[0].children[0].children[2].children[0].handlers.click();
 await tick();
 assert.equal(elements["collection-items"].children.length,50);
 elements["playlist-all"].handlers.click();
 await tick();
 assert.equal(elements["collection-items"].children.length,262);
 const sorting = elements["playlist-sort"];
 sorting.value="title";
 sorting.handlers.change();
 const firstUrl = () => elements["collection-items"].children[0].dataset.queueUrl;
 assert.match(firstUrl(),/track\/62#/);
 elements["playlist-direction"].handlers.click();
 assert.match(firstUrl(),/track\/1#/);
 count++;
 elements["collection-refresh"].handlers.click();
 await tick();
 assert.equal(elements["collection-items"].children.length,263);
 assert.equal(sorting.value,"title");
 assert.match(firstUrl(),/track\/1#/);
 sorting.value="added";
 sorting.handlers.change();
 assert.match(firstUrl(),/track\/63#/);
 elements["playlist-direction"].handlers.click();
 assert.match(firstUrl(),/track\/1#/);
 count=3;
 async function checkOrder(metadata, expected) {
   extra=metadata;
   elements["collection-refresh"].handlers.click();
   await tick();
   const order = () => elements["collection-items"].children.map(row=>Number(row.dataset.queueUrl.match(/track\/(\d+)/)[1]));
   assert.deepEqual(order(), expected);
   elements["playlist-direction"].handlers.click();
   assert.deepEqual(order(), expected.slice().reverse());
   elements["playlist-direction"].handlers.click();
 }
 await checkOrder(i=>({added_at:["2025-01-03T00:00:00Z","1735689600","1735776000000"][i]}),[2,3,1]);
 await checkOrder(i=>({entry_id:["102","7","45"][i]}),[2,3,1]);
 assert.match(elements["collection-status"].textContent,/estimated by entry ID/);
 await checkOrder(i=>({entry_id:null}),[1,2,3]);
 assert.match(elements["collection-status"].textContent,/estimated by playlist position/);
 await checkOrder(i=>({added_at:"1735689600"}),[1,2,3]);
 console.log("R22 added dates, ties, missing dates, direction and queue-only action passed");
 elements["collection-back"].handlers.click();await tick();assert.equal(elements["collection-items"].children.length,1);
 elements["collection-search"].value="not present";elements["collection-search"].handlers.input();assert.equal(elements["collection-items"].children.length,0);
 assert.equal(context.collectionUrl({type:"track",id:"https://bad"}),"");
 console.log("Collection UI: lazy load, pagination, queue, isolated download, confirmation, busy guard, playlist browse and filter passed");
}
main().catch(e=>{console.error(e);process.exitCode=1;});

const resizeCode=app.slice(app.indexOf("  function bindSidebarResize("),app.indexOf("  function collectionUrl("));
const panel=new El(), handle=new El();panel.clientWidth=1200;let sidebarWidth="";
panel.style={setProperty:(name,value)=>{assert.equal(name,"--sidebar-w");sidebarWidth=value;}};
panel.getBoundingClientRect=()=>({left:0});
let stored="0.5";const win={addEventListener:(name,fn)=>{win[name]=fn;}};
const resizeCtx={document:{getElementById:id=>id==="app"?panel:handle},localStorage:{getItem:()=>stored,setItem:(key,v)=>{stored=v;}},window:win};
vm.runInNewContext(resizeCode,resizeCtx);resizeCtx.bindSidebarResize();
assert.equal(sidebarWidth,"600px");
panel.clientWidth=1400;win.resize();assert.equal(sidebarWidth,"700px");
handle.handlers.keydown({key:"ArrowRight",preventDefault(){}});assert.equal(sidebarWidth,"735px");assert.equal(Number(stored),.525);
panel.clientWidth=880;win.resize();assert.equal(sidebarWidth,"440px");
console.log("R18 sidebar proportional resize, persisted ratio and minimum content width passed");
