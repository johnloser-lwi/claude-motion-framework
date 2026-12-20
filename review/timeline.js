/* Full cut playback, color-coded regions and server-backed frame comments. */
"use strict";
const projectPath=location.pathname.match(/^\/p\/[a-f0-9]+\//)?.[0]||"/";
const local=path=>projectPath+path.slice(1);
const $ = id => document.getElementById(id);
const video = $("cut"), ink = $("ink");
const colors = { Green:"#1c9362", Purple:"#9950bf", Yellow:"#e5a313", Pink:"#ec5897",
                 Blue:"#308bea", Red:"#dc3939", Cyan:"#009ebb", Orange:"#ef8937" };
const defaultGroups = { Green:"Chapters", Purple:"Layouts", Yellow:"Graphics", Pink:"Highlights", Blue:"B-roll", Red:"Review" };
const legacyLink=location.hash.match(/^#\/m\/([^?]+)(?:\?(.*))?$/);
let params = new URLSearchParams(legacyLink ? legacyLink[2] : location.hash.slice(1));
if (legacyLink) params.set("id",decodeURIComponent(legacyLink[1]));
let data, fps, current, filter, visible = [], loop = null, comments = [], pending = [], stroke;
let drawing = false, tool = "pen", pinned = null, busy = false, lastFrame = -1;
// A region changes the playback limits only. Frame notes always refer to the original cut.
let region = null;
const rail = $("scrub");
const last = m => m.frame + m.duration - 1;
const contains = (m,f) => m && f>=m.frame && f<=last(m);

function error(e) {
  $("error").textContent = e.message || String(e);
  $("error").hidden = false;
}
async function api(url, body) {
  const res = await fetch(local(url), body && {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  const value = await res.json();
  if (!res.ok) throw Error(value.error || res.statusText);
  return value;
}
let groups;
function tc(f) {
  const [n,d,origin] = data.timebase;
  let v = origin+f;
  if (d) {
    const block = n*600-9*d;
    v += d*(9*Math.floor(v/block)+Math.floor(Math.max(0,v%block-d)/(60*n-d)));
  }
  const sec = Math.floor(v/n);
  return [Math.floor(sec/3600)%24, Math.floor(sec/60)%60, sec%60].map(pad).join(":")+(d?";":":")+pad(v%n);
}
function pad(n) { return String(n).padStart(2,"0"); }
function elapsed(f) {
  const sec=Math.floor(f/fps);
  return (sec>=3600?Math.floor(sec/3600)+":":"")+pad(Math.floor(sec/60)%60)+":"+pad(sec%60);
}
function frame() { return Math.max(0,Math.min(data.frames-1,Math.floor(video.currentTime*fps+.001))); }
function find(f) {
  return data.markers.findLast(m=>m.frame<=f && f<m.frame+m.duration);
}
function button(text, action) {
  const el=document.createElement("button");
  el.type="button"; el.textContent=text; el.onclick=action; return el;
}
function dot(color) {
  const el=document.createElement("i");
  el.style.backgroundColor=colors[color] || (CSS.supports("color",color)?color:"#74808a");
  return el;
}
function remember() {
  const hash = new URLSearchParams({id:data.id,f:frame(),color:filter||"All"});
  if (region) hash.set("region",data.markers.indexOf(region));
  positions.set(data.id,hash);
  if (location.hash!=="#"+hash) history.replaceState(null,"","#"+hash);
}
function stopLoop() { loop=null; $("loop").setAttribute("aria-pressed","false"); }
function canMove() {
  if (busy || video.readyState<1 || stroke) return false;
  if (pending.length) error(Error("Save or clear the drawing before leaving this frame."));
  return !pending.length;
}
function setRegion(m) {
  region=m || null;
  $("full").setAttribute("aria-pressed",!region);
  $("region").setAttribute("aria-pressed",!!region);
  $("regionBar").hidden=!region;
  $("player").classList.toggle("scoped",!!region);
  video.controls=!region&&!drawing;
  if (region) {
    rail.max=region.duration-1;
    rail.disabled=region.duration===1;
    $("position").style.minWidth=(2*String(region.duration).length+5)+"ch";
    showPins();
  }
}
function showPins() {
  $("pins").replaceChildren();
  if (!region) return;
  for (const c of comments) {
    if(c.resolved || !contains(region,c.frame)) continue;
    const pin=document.createElement("span");
    pin.style.left=100*(c.frame-region.frame)/Math.max(1,region.duration-1)+"%";
    $("pins").append(pin);
  }
}
function syncRange(f) {
  $("region").disabled=!data.markers.length || !video.readyState;
  $("region").title=current?"Use the full slider for this marker":"Jump to the next available marker";
  if (!region) return;
  const pos=Math.max(0, Math.min(region.duration-1,f-region.frame));
  rail.value=pos;
  rail.setAttribute("aria-valuetext","Frame "+(pos+1)+" of "+region.duration+", "+tc(region.frame+pos));
  $("position").textContent=(pos+1)+" / "+region.duration+" f";
  $("play").textContent=reverse||!video.paused?"Pause":pos===region.duration-1?"Replay":"Play";
}
function seek(f) {
  if (!canMove()) return;
  drawMode(false); stopLoop(); pausePlayback();
  const target=Math.min(region?last(region):data.frames-1,Math.max(region?region.frame:0,f));
  video.currentTime=(target+.22)/fps;
  update(true);
}
function jump(f,m=find(f)) {
  if (!canMove()) return;
  if (region) setRegion(m);
  seek(f);
}
// Chrome has no negative playback rate. Seek by elapsed time, skipping
// intermediate frames when decoding takes longer than a frame.
let reverse=null;
function stopReverse(){
  if(!reverse)return;
  reverse=null;
  $("direction").hidden=true;
  syncRange(frame());
  if(!video.seeking)remember();
}
function pausePlayback(){
  stopReverse();
  video.pause();
}
function shuttle(key){
  if(key==="k"){
    pausePlayback();
    video.defaultPlaybackRate=video.playbackRate=1;
    $("speed").value="1";
    return;
  }
  if(busy||stroke||pending.length||!video.videoWidth)return;
  drawMode(false);
  if(key==="j"){
    const rate=Math.min(8,reverse?reverse.rate*2:1);
    video.pause();
    video.defaultPlaybackRate=video.playbackRate=1;
    $("speed").value="1";
    reverse={from:frame(),start:performance.now(),rate};
    $("direction").hidden=false;
    $("direction").textContent="◀ Reverse "+rate+"×";
    syncRange(frame());
    return;
  }
  const rate=reverse||video.paused?1:Math.min(8,video.playbackRate*2);
  stopReverse();
  video.defaultPlaybackRate=video.playbackRate=rate;
  $("speed").value=String(rate);
  if(region&&frame()>=last(region))video.currentTime=(region.frame+.22)/fps;
  video.play().catch(error);
}
function reverseTick(){
  if(video.seeking)return;
  const range=loop||region, first=range?.frame??0;
  let target=reverse.from-Math.floor((performance.now()-reverse.start)*fps*reverse.rate/1000);
  if(loop&&target<first)target=last(loop)-(first-target-1)%loop.duration;
  const end=target<=first&&!loop;
  target=Math.max(first,target);
  if(target!==frame())video.currentTime=(target+.22)/fps;
  if(end)stopReverse();
}

function togglePlay() {
  if (!canMove()) return;
  if (reverse||!video.paused) return pausePlayback();
  if (region && frame()>=last(region)) video.currentTime=(region.frame+.22)/fps;
  video.play().catch(error);
}
function prepareRange() {
  $("region").onclick=()=>{
    if (region || busy || !video.readyState) return;
    const f=frame(), active=find(f);
    const m=active || visible.find(c=>c.frame>f) || visible.at(-1);
    if (!m || (!active&&!canMove())) return;
    if (loop && loop!==m) stopLoop();
    setRegion(m);
    if (!active) seek(m.frame);
    update(true);remember();
  };
  $("full").onclick=()=>{
    if (!region) return;
    stopLoop();setRegion(null);update(true);remember();
  };
  rail.oninput=()=>{
    if (region) seek(region.frame+rail.valueAsNumber);
    syncRange(frame());
  };
  rail.onpointerdown=()=>{if (canMove()) pausePlayback()};
  $("play").onclick=togglePlay;
  video.onclick=()=>{if(region) togglePlay()};
  $("sound").onclick=()=>{video.muted=!video.muted};
  video.onvolumechange=()=>{$("sound").textContent=video.muted?"Unmute":"Mute"};
  $("expand").hidden=!document.fullscreenEnabled;
  $("expand").onclick=()=>{
    const task=document.fullscreenElement?document.exitFullscreen():$("player").requestFullscreen();
    task.catch(error);
  };
  document.addEventListener("fullscreenchange",()=>{
    $("expand").title=document.fullscreenElement?"Exit full screen":"Full screen";
    $("expand").setAttribute("aria-label",$("expand").title);
  });
}
function filters() {
  const keys = ["All",...new Set(data.markers.map(m=>m.color))];
  for (const key of keys) {
    const count=data.markers.filter(m=>key==="All"||key===m.color).length;
    const b=button((groups[key]||key)+" "+count,()=>select(key));
    if (key!=="All") b.prepend(dot(key));
    b.dataset.key=key;
    document.querySelector("nav").append(b);
  }
  select(keys.includes(params.get("color"))?params.get("color"):"All");
}
function select(key) {
  filter=key;
  for (const b of document.querySelectorAll("nav button")) b.setAttribute("aria-pressed",b.dataset.key===key);
  visible=data.markers.filter(m=>key==="All"||m.color===key);
  $("markers").replaceChildren();
  for (const m of visible) {
    const stamp=document.createElement("time");stamp.textContent=elapsed(m.frame);stamp.prepend(dot(m.color));
    m.button=button(m.name,()=>jump(m.frame,m));m.button.prepend(stamp);m.button.title=tc(m.frame);
    $("markers").append(m.button);
  }
  if (!visible.length) $("markers").textContent="No markers on this cut.";
  update(true); if(video.readyState) remember();
}
function step(direction) {
  if(data.clip) {
    const list=filteredClips(), i=list.indexOf(stackFor(data.id));
    const next=i<0?(direction>0?list[0]:list.at(-1)):list[i+direction];
    if(next)openItem(next.versions[0].id);
    return;
  }
  const t=frame();
  const i=visible.indexOf(current);
  const m=i!==-1?visible[i+direction]:direction>0?visible.find(c=>c.frame>t):visible.findLast(c=>c.frame<t);
  if (m) jump(m.frame,m);
}
function update(force=false) {
  const f=frame(), cue=region || find(f);
  if (lastFrame===f && !force) return;
  lastFrame=f;
  $("clock").textContent="TC "+tc(f);
  if(data.clip) {
    $("clock").textContent=data.image?"Still":"Clip "+tc(f);
    if(video.paused) paint();
    return;
  }
  $("loop").disabled=!cue;
  if (cue!==current || force) {
    current=cue;
    $("heading").textContent=cue?.name || "Between markers";
    $("description").textContent=cue?.note || "";
    $("category").textContent=cue ? (groups[cue.color]||cue.color)+"  /  "+tc(cue.frame)+" – "+tc(cue.frame+cue.duration) : "Full timeline";
    for (const m of visible) m.button.setAttribute("aria-current",m===cue);
    if (visible.includes(cue)) {
      const box=$("markers"), row=cue.button.getBoundingClientRect(), area=box.getBoundingClientRect();
      if(row.top<area.top || row.bottom>area.bottom) box.scrollTop+=row.top-area.top-(area.height-row.height)/2;
    }
  }
  syncRange(f);
  if (video.paused) paint();
}
function enforceRange() {
  if (reverse||video.seeking) return;
  const f=frame();
  if (loop && f>last(loop)) video.currentTime=(loop.frame+.22)/fps;
  else if (region && (f>last(region) || (!loop && f===last(region)))) {
    pausePlayback();
    if (f>last(region)) video.currentTime=(last(region)+.22)/fps;
  } else if (region && f<region.frame) video.currentTime=(region.frame+.22)/fps;
}
function tick() {
  if(reverse)reverseTick();
  else if (data && !loading && !video.paused && !video.seeking) {
    enforceRange();
    update();
  }
  requestAnimationFrame(tick);
}
function paint() {
  const saved=comments.filter(c=>!c.resolved && c.frame<=frame() && (c.frame_end??c.frame)>=frame()).flatMap(c=>c.drawing||[]);
  const marks=drawing?[...pending,...(stroke?[stroke]:[])]:video.paused?saved:[];
  drawShapes(ink.getContext("2d"),ink.width,ink.height,marks,true);
}
function drawMode(on) {
  if (!on && pending.length) return;
  if (on) {pausePlayback();stopLoop();}
  drawing=on;
  $("stage").classList.toggle("drawing",on);
  $("toolbar").hidden=!on;video.controls=!on&&!region;
  $("draw").setAttribute("aria-pressed",on);
  paint();
}
function prepareDrawing() {
  $("draw").onclick=()=>drawMode(!drawing);
  for (const b of document.querySelectorAll("[data-tool]")) b.onclick=()=>{
    tool=b.dataset.tool;
    for(const x of document.querySelectorAll("[data-tool]")) x.setAttribute("aria-pressed",x===b);
  };
  const pos=e=>{
    const r=ink.getBoundingClientRect();
    return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(t=>+Math.min(1,Math.max(0,t)).toFixed(5));
  };
  ink.onpointerdown=e=>{
    if (e.button!==0||!drawing||busy||video.seeking||stroke) return;
    ink.setPointerCapture(e.pointerId);
    pinned=frame();
    stroke={tool,color:$("color").value,w:.005,pts:[pos(e)]};
  };
  ink.onpointermove=e=>{
    if(!stroke) return;
    if(tool==="pen") stroke.pts.push(pos(e)); else stroke.pts[1]=pos(e);
    paint();
  };
  ink.onpointerup=ink.onpointercancel=()=>{
    if(stroke?.pts.length>1) pending.push(stroke);
    stroke=null;paint();
  };
  $("undo").onclick=()=>{pending.pop();paint()};
  $("clear").onclick=()=>{pending=[];stroke=null;paint();$("error").hidden=true};
}
const attachments=[];
function addFiles(list) {
  if (!data || loading || busy || !list?.length) return;
  pausePlayback();
  for (const file of list) {
    if (file.size>2*1024**3 || attachments.length>=50) {
      error(Error("Maximum 50 files per note and 2 GB per file."));
      break;
    }
    const item={file};
    attachments.push(item);
    const remove=button(file.name+" ×",()=>{
      if(busy) return;
      attachments.splice(attachments.indexOf(item),1);
      remove.remove();
    });
    $("uploads").append(remove);
  }
}
async function upload() {
  for(const item of attachments){
    if (item.uploaded) continue;
    const res=await fetch(local("/api/attach?")+new URLSearchParams({id:data.id,name:item.file.name}),{method:"POST",body:item.file});
    if (!res.ok) throw Error("Could not attach "+item.file.name);
    item.uploaded=await res.json();
  }
  return attachments.map(a=>a.uploaded);
}
async function changeNote(c,update) {
  const id=data.id;
  try {
    const response=await api("/api/update",{id:data.id,cid:c.id,author:localStorage.getItem("review.name")||"Reviewer",...update});
    if(data.id===id) renderNotes(response.review);
  } catch(err) {error(err)}
}
function replyTo(c,row) {
  if (row.querySelector("form")) return;
  pausePlayback();
  const form=document.createElement("form"), input=document.createElement("input");
  form.className="replyForm"; input.required=true; input.placeholder="Reply to this note";
  const send=button("Reply",null); send.type="submit";
  form.append(input, send, button("Cancel",()=>form.remove()));
  form.onsubmit=async e=>{
    e.preventDefault(); if(!input.value.trim())return;
    send.disabled=true; await changeNote(c,{reply:input.value.trim()});send.disabled=false;
  };
  row.append(form);input.focus();
}
function renderNotes(rev) {
  comments=rev.comments || [];
  $("saved").replaceChildren();
  $("count").textContent=comments.length+" saved";
  for(const c of [...comments].sort((a,b)=>a.frame-b.frame)) {
    const row=document.createElement("article"), actions=document.createElement("div"); actions.className="control";
    const b=button(tc(c.frame)+"   "+(c.text || (c.drawing?.length?"Drawing":"Attachment")),()=>jump(c.frame));
    row.append(b,actions);
    actions.append(button("Reply",()=>replyTo(c,row)),button(c.resolved?"Reopen":"Resolve",()=>changeNote(c,{resolved:!c.resolved})));
    for(const att of c.attachments||[]){
      const a=document.createElement("a");
      a.href=local("/att/")+encodeURIComponent(att.file.split("/").pop())+"?"+new URLSearchParams({id:data.id,dl:"1"});
      a.textContent=att.name; a.download=att.name;actions.append(a);
    }
    for(const reply of c.replies||[]){
      const r=document.createElement("div");r.className="reply";r.textContent=reply.author+" · "+reply.text;row.append(r);
    }
    if (c.resolved) {const done=document.createElement("span");done.textContent="Resolved"; row.append(done);}
    if(c.snapshot) {
      const snap=document.createElement("a");
      snap.href=local("/snap/")+encodeURIComponent(c.snapshot.split("/").pop())+"?id="+encodeURIComponent(data.id);
      snap.target="_blank";snap.rel="noopener";snap.textContent="Snapshot";
      actions.append(snap);
    }
    $("saved").append(row);
  }
  showPins();paint();
}
async function save(e) {
  e.preventDefault();
  const text=$("note").value.trim();
  if(busy || (!text&&!pending.length&&!attachments.length)) return;
  if(!data.image && (video.seeking||video.readyState<2)) return error(Error("Wait for the selected frame to load."));
  pausePlayback();
  const f=frame();
  if (pending.length && pinned!==f) return error(Error("The drawing belongs to "+tc(pinned)+". Return to that frame first."));
  busy=true;$("save").disabled=true;$("note").disabled=true;
  try {
    const snap=document.createElement("canvas");snap.width=ink.width;snap.height=ink.height;
    const ctx=snap.getContext("2d");ctx.drawImage(data.image?$("still"):video,0,0,snap.width,snap.height);
    drawShapes(ctx,snap.width,snap.height,pending,false);
    const comment={text,frame:f,time:f/fps,author:localStorage.getItem("review.name")||"Reviewer",drawing:pending};
    comment.attachments=await upload();
    const result=await api("/api/comment",{id:data.id,comment,snapshot:snap.toDataURL("image/png")});
    pending=[];attachments.length=0;$("uploads").replaceChildren();$("note").value="";$("error").hidden=true;
    drawMode(false);renderNotes(result.review);
  }catch(err){error(err)}
  finally{busy=false;$("save").disabled=false;$("note").disabled=false}
}
// One-time transfer from a browser-only player. No other tab or origin is queried.
async function importNotes(file) {
  if (!file || busy) return;
  pausePlayback();
  busy=true;
  $("save").disabled=$("import").disabled=true;
  $("error").hidden=true;
  try {
    const source=JSON.parse(await file.text());
    if (!Array.isArray(source.notes)) throw Error("Select the JSON text notes from the browser-only player.");
    if (Number(source.frames)!==data.frames || !Number.isFinite(+source.fps) || Math.abs(+source.fps-fps)>.001)
      throw Error("These notes have a different cut length or frame rate.");
    const notes=source.notes.map(({frame,tc:stamp,note})=>{
      if (!Number.isInteger(frame)||frame<0||frame>=data.frames||(stamp && stamp!==tc(frame))||typeof note!=="string"||!note.trim())
        throw Error("Check the original note text, frames and starting timecode before importing.");
      return {frame,text:note.trim(),time:frame/fps,author:localStorage.getItem("review.name")||"Reviewer"};
    });
    const media=await api("/api/media?id="+encodeURIComponent(data.id));
    let review=media.review,added=0;
    for (const note of notes) {
      if ((review.comments||[]).some(c=>c.frame===note.frame && c.text===note.text)) continue;
      review=(await api("/api/comment",{id:data.id,comment:note})).review;
      added++;
      renderNotes(review);
    }
    renderNotes(review);
    $("count").textContent+=" · "+added+" imported";
  } catch(err) {error(err)}
  finally {
    busy=false;
    $("save").disabled=$("import").disabled=false;
  }
}
function download() {
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([JSON.stringify({id:data.id,cut:data.title,fps:data.fps,frames:data.frames,comments},null,2)],{type:"application/json"}));
  link.download=data.id.split("/").pop().split(":").pop()+"-notes.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
}
let catalog, loading=false, syncing=false;
const positions=new Map(), modes=new Map();
const stackFor=id=>catalog.clips.find(s=>s.versions.some(v=>v.id===id));
const isCut=id=>catalog.cuts.some(c=>c.id===id);
const dirty=()=>busy||stroke||pending.length||attachments.length||$("note").value.trim()||$("saved").querySelector("form");
let clipFilter="All";
function clipFilters(){
  const nav=document.querySelector("nav");
  const keys=["All","Updated",...new Set(catalog.clips.map(s=>s.color||"Uncategorized"))];
  if(!keys.includes(clipFilter))clipFilter="All";
  nav.replaceChildren();
  for(const key of keys){
    const count=catalog.clips.filter(s=>matchesClip(s,key)).length;
    const name=key==="All"||key==="Updated"?key:catalog.groups?.[key]||defaultGroups[key]||key;
    const b=button(name+" "+count,()=>{
      clipFilter=key;
      for(const item of nav.children)item.setAttribute("aria-pressed",item===b);
      clipRows();
    });
    if(key!=="All")b.prepend(dot(key==="Updated"?"#ffbf66":key));
    b.setAttribute("aria-pressed",key===clipFilter);
    nav.append(b);
  }
  clipRows();
}
function matchesClip(s,key){
  return key==="All"||(key==="Updated"?s.updated:(s.color||"Uncategorized")===key);
}
const filteredClips=()=>catalog.clips.filter(s=>matchesClip(s,clipFilter)&&(s.folder+"/"+s.name).toLowerCase().includes($("search").value.trim().toLowerCase()));
function clipRows(){
  const box=$("markers");
  box.replaceChildren();
  const active=stackFor(data.id);
  for(const s of filteredClips()){
    const chosen=s===active;
    const row=button((s.folder?s.folder+" / ":"")+s.name,()=>openItem(chosen?data.id:s.versions[0].id));
    const label=document.createElement("span");
    label.className="clipName";label.textContent=row.textContent;
    row.replaceChildren(dot(s.color||"Uncategorized"),label);
    row.title=catalog.groups?.[s.color]||defaultGroups[s.color]||s.color||"Uncategorized";
    if(s.updated){
      const badge=document.createElement("span");
      badge.className="updated";badge.textContent="Updated";row.append(badge);
    }
    const count=document.createElement("time");
    count.textContent=s.versions.length===1?"1 version":s.versions.length+" versions";
    row.append(count);row.setAttribute("aria-current",chosen);box.append(row);
  }
  if(!box.children.length)box.textContent="No matching clips.";
}
function controls(){
  const clip=data?.clip, id=data?.id;
  $("timelineMode").disabled=!catalog.current||loading;
  $("clipMode").disabled=!catalog.clips.length||loading;
  $("timelineMode").setAttribute("aria-pressed",!!id&&!clip);
  $("clipMode").setAttribute("aria-pressed",!!clip);
  const versions=clip?stackFor(id)?.versions||[]:catalog.cuts;
  $("version").replaceChildren(...versions.map((v,i)=>new Option(v.name+(i===0?" · Latest":"")+(v.updated?" · Updated":""),v.id)));
  $("version").value=id||"";
  $("version").disabled=loading||!versions.length;
  $("latest").hidden=!versions.length||versions[0].id===id;
  $("latest").disabled=loading;
  $("latest").onclick=()=>openItem(versions[0].id);
  $("updated").hidden=!versions.find(v=>v.id===id)?.updated;
  if(clip)clipFilters();
}
async function syncCatalog(manual=false){
  if(syncing||loading)return;
  if(manual)$("error").hidden=true;
  syncing=true;
  try{
    const next=manual?await api("/api/refresh",{}):await api("/api/review?revision="+(catalog?.revision||""));
    if(!next.cuts||loading)return;
    const first=!catalog;
    if(data&&!next.cuts.some(c=>c.id===data.id)&&!next.clips.some(s=>s.versions.some(v=>v.id===data.id))){
      error(Error("The active file was removed. Restore the reviewed version before continuing."));
      return;
    }
    catalog=next;
    controls();
    if(data){
      $("notice").textContent="Review updated. Your selection is unchanged.";
      return;
    }
    const requested=first&&params.get("id");
    if(requested&&!isCut(requested)&&!stackFor(requested)){
      error(Error("The linked round is unavailable. Choose a mode to open another version."));
      return;
    }
    const id=requested||catalog.current||catalog.clips[0]?.versions[0].id;
    if(id)await openItem(id,true);
    else $("notice").textContent="Waiting for a cut or clip. Refresh after adding media.";
  }finally{syncing=false}
}
async function openItem(id,initial=false){
  if(loading||!id)return;
  if(data?.id===id){controls();return}
  if(dirty()){
    controls();error(Error("Save or clear your draft, drawing, files or reply before switching."));return;
  }
  if(!isCut(id)&&!stackFor(id)){
    error(Error("This version is unavailable. Select another cut or clip."));return;
  }
  loading=true;controls();
  $("error").hidden=true;
  if(data){pausePlayback();remember()}
  const layout=document.querySelector(".layout");
  layout.inert=true;
  try{
    const query="?id="+encodeURIComponent(id);
    const media=await api("/api/media"+query);
    let preview=media.preview;
    const deadline=Date.now()+300000;
    while(preview&&preview.state!=="ready"){
      if(Date.now()>deadline)throw Error("Preview is still processing. Try this version again later.");
      if(preview.state==="failed")throw Error(preview.error||"Preview failed");
      $("notice").textContent="Preparing preview · "+Math.round(100*(preview.progress||0))+"%";
      await new Promise(resolve=>setTimeout(resolve,700));
      preview=await api("/api/preview"+query);
    }
    const image=media.info.kind==="image";
    const next=isCut(id)?await api("/api/timeline"+query):{
      client:catalog.client,id,title:media.name,clip:true,image,markers:[],groups:{},
      frames:image?1:media.info.frames,fps:image?"1":media.info.fps_exact,
      timebase:[Math.round(media.info.fps||1),0,0]
    };
    if(!next.id||!next.frames||!next.fps)throw Error("Check the selected media and refresh.");
    const targetParams=initial?params:positions.get(id)||new URLSearchParams();
    video.onpause=video.onseeked=video.onloadedmetadata=video.onloadeddata=video.onerror=null;
    video.removeAttribute("src");video.load();
    const still=$("still");
    still.onload=still.onerror=null;still.removeAttribute("src");
    data=next;params=targetParams;
    modes.set(!!data.clip,id);
    const [n,d=1]=data.fps.split("/").map(Number);fps=n/d;
    groups={...defaultGroups,...data.groups};
    current=pinned=null;lastFrame=-1;visible=[];comments=[];filter="All";
    stopLoop();setRegion(null);drawMode(false);
    $("notice").textContent="";
    $("title").textContent=data.title;document.title=data.title+" • Review";
    $("client").textContent=data.client||"Motion review";
    $("spec").textContent=image?"Still":Number(fps.toFixed(3))+" fps";
    $("saved").replaceChildren();$("count").textContent="";
    $("save").disabled=$("import").disabled=true;
    $("scope").hidden=$("loop").hidden=$("import").hidden=!!data.clip;
    $("search").hidden=!data.clip;
    const nav=document.querySelector("nav");
    nav.replaceChildren();nav.hidden=false;
    nav.setAttribute("aria-label",data.clip?"Filter clips by category or updates":"Filter by marker");
    for(const key of ["category","heading","description"])$(key).hidden=!!data.clip;
    for(const key of ["back","ahead","speed"])$(key).disabled=image;
    document.querySelector("footer").textContent=data.clip?"Arrow keys switch clips. Choose Version to revisit an earlier render.":"Arrow keys jump between cues. Comma and period step one frame. Use the marker slider for precise scrubbing.";
    $("shortcuts").hidden=image;
    if(!data.clip)filters();
    still.hidden=!image;video.hidden=image;
    layout.hidden=false;
    const ready=(width,height)=>{
      const aspect=width/height;
      video.style.aspectRatio=String(aspect);
      $("player").style.maxWidth=(aspect*66)+"vh";
      ink.width=Math.min(1920,width);ink.height=Math.round(ink.width/aspect);
      renderNotes(media.review);
      const target=Number(params.get("f"));
      const marker=data.markers[params.get("region")];
      if(contains(marker,target))setRegion(marker);
      if(!image&&Number.isInteger(target)&&target>0)seek(target);
      update(true);remember();
    };
    const enable=()=>{$("save").disabled=$("import").disabled=busy;update(true)};
    const failed=()=>error(Error("This version could not be played. Check the local media."));
    if(image){
      still.onload=()=>{ready(still.naturalWidth,still.naturalHeight);enable()};
      still.onerror=failed;still.src=local("/media/")+encodeURIComponent(id);
    }else{
      video.onloadedmetadata=()=>ready(video.videoWidth,video.videoHeight);
      video.onloadeddata=enable;video.onerror=failed;
      video.onpause=video.onseeked=()=>{enforceRange();update(true);if(!reverse&&!video.seeking)remember()};
      video.defaultPlaybackRate=video.playbackRate=Number($("speed").value);
      video.src=local("/media/")+encodeURIComponent(id);video.preload="auto";
    }
  }catch(err){$("notice").textContent="";error(err)}
  finally{loading=false;layout.inert=false;controls()}
}
async function init() {
  prepareDrawing();prepareRange();
  window.addEventListener("hashchange",()=>{
    const link=new URLSearchParams(location.hash.slice(1));
    if(!catalog||!link.has("id"))return;
    if(loading||dirty()){
      if(data)remember();
      error(Error("Finish the current review action before opening a link."));return;
    }
    if(data?.id===link.get("id")){
      setRegion(null);
      const target=Number(link.get("f")||0);
      const marker=data.markers[link.get("region")];
      if(contains(marker,target))setRegion(marker);
      if(Number.isInteger(target))seek(target);
    }else{
      params=link;openItem(link.get("id"),true);
    }
  });
  for(const select of document.querySelectorAll("select"))select.addEventListener("change",()=>select.blur());
  $("refresh").hidden=location.protocol==="https:";
  $("refresh").onclick=()=>syncCatalog(true).catch(error);
  $("timelineMode").onclick=()=>{
    if(region){$("full").click();return}
    openItem(isCut(modes.get(false))?modes.get(false):catalog.current);
  };
  $("clipMode").onclick=()=>openItem(stackFor(modes.get(true))?modes.get(true):catalog.clips[0]?.versions[0].id);
  $("version").onchange=e=>openItem(e.target.value);
  $("search").oninput=clipRows;
  video.onratechange=()=>{
    const rate=String(video.playbackRate);
    if([...$("speed").options].some(o=>o.value===rate))$("speed").value=rate;
  };
  $("speed").onchange=()=>{stopReverse();video.defaultPlaybackRate=video.playbackRate=Number($("speed").value)};
  video.ontimeupdate=()=>{if(!video.paused)enforceRange()};
  video.onplay=()=>{if(video.paused)return;stopReverse();if(pending.length)pausePlayback();else drawMode(false);syncRange(frame())};
  video.onended=()=>{if(loop){video.currentTime=(loop.frame+.22)/fps;video.play().catch(error)}};
  $("prev").onclick=()=>step(-1);$("next").onclick=()=>step(1);
  $("ahead").onclick=()=>seek(frame()+1);$("back").onclick=()=>seek(frame()-1);
  $("loop").onclick=()=>{
    stopReverse();
    if(loop) return stopLoop();
    if(!current||!canMove()) return;
    drawMode(false);loop=current;$("loop").setAttribute("aria-pressed",true);
    video.currentTime=(loop.frame+.22)/fps;video.play().catch(error);
  };
  $("attach").onclick=()=>{pausePlayback();$("files").click()};
  $("files").onchange=()=>{addFiles($("files").files);$("files").value=""};
  document.addEventListener("paste",e=>{if (e.clipboardData.files.length) {e.preventDefault();addFiles(e.clipboardData.files)}});
  document.addEventListener("dragover",e=>e.preventDefault());
  document.addEventListener("drop",e=>{e.preventDefault();addFiles(e.dataTransfer.files)});
  $("note").onfocus=()=>pausePlayback();
  $("import").onclick=()=>{pausePlayback();$("legacy").click()};
  $("legacy").onchange=()=>{importNotes($("legacy").files[0]);$("legacy").value=""};
  $("feedback").onsubmit=save;$("download").onclick=download;
  let holdingK=false;
  document.addEventListener("keyup",e=>{if(e.key.toLowerCase()==="k")holdingK=false});
  window.addEventListener("blur",()=>{holdingK=false});
  document.addEventListener("keydown",e=>{
    if(!data||loading)return;
    const key=e.key.toLowerCase();
    if(!data.image&&["j","k","l"].includes(key)&&!e.metaKey&&!e.ctrlKey&&!e.altKey&&!e.isComposing&&
       !e.target.closest("textarea,input:not([type=range]),[contenteditable],select")){
      e.preventDefault();
      if(e.repeat)return;
      if(key==="k")holdingK=true;
      if(holdingK&&key!=="k"){
        if(!busy&&!stroke&&!pending.length&&video.videoWidth){
          pausePlayback();drawMode(false);
          const bounds=loop||region;
          const target=Math.min(bounds?last(bounds):data.frames-1,
                                Math.max(bounds?.frame??0,frame()+(key==="j"?-5:5)));
          video.currentTime=(target+.22)/fps;
          update(true);
        }
      }else shuttle(key);
      return;
    }
    if (region && e.code==="Space" && !e.target.closest("textarea,video,select,input:not([type=range]),form,article") && !e.metaKey && !e.ctrlKey && !e.altKey) {
      e.preventDefault();if (!e.repeat) togglePlay();return;
    }
    if ((e.target===rail||e.target===video) && (e.key==="," || e.key===".")) {
      e.preventDefault();seek(frame()+(e.key==="."?1:-1));return;
    }
    if(e.target.closest("textarea,input,video,select") || e.metaKey || e.ctrlKey || e.altKey) return;
    const act={ArrowLeft:"prev",ArrowRight:"next",",":"back",".":"ahead",d:"draw"}[e.key];
    if(act){e.preventDefault();$(act).click()}
  });
  window.addEventListener("focus",async ()=>{
    if(!data||loading||dirty())return;
    const id=data.id;
    try {
      const m=await api("/api/media?id="+encodeURIComponent(id));
      if(data.id===id&&!loading&&!dirty())renderNotes(m.review);
    } catch(err){error(err)}
  });
  window.addEventListener("beforeunload",e=>{if(dirty()){e.preventDefault();e.returnValue=""}});
  await syncCatalog();
  setInterval(()=>syncCatalog().catch(error),2000);
  requestAnimationFrame(tick);
}
init().catch(error);
