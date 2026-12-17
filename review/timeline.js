/* Full cut playback, color-coded regions and server-backed frame comments. */
"use strict";
const $ = id => document.getElementById(id);
const video = $("cut"), ink = $("ink");
const colors = { Green:"#1c9362", Purple:"#9950bf", Yellow:"#e5a313", Pink:"#ec5897",
                 Blue:"#308bea", Red:"#dc3939", Cyan:"#009ebb", Orange:"#ef8937" };
const groups = { Green:"Chapters", Purple:"Layouts", Yellow:"Graphics", Pink:"Highlights", Blue:"B-roll", Red:"Review" };
const params = new URLSearchParams(location.hash.slice(1));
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
  const res = await fetch(url, body && {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  const value = await res.json();
  if (!res.ok) throw Error(value.error || res.statusText);
  return value;
}
function theme() {
  const root = document.documentElement.style;
  const {paper, ink, ...accents} = data.colors;
  const luminance = hex => [1,3,5].map(i => parseInt(hex.slice(i,i+2),16)/255)
    .map(v => v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4)
    .reduce((s,v,i) => s + v*[.2126,.7152,.0722][i], 0);
  if (paper && ink) {
    const [low,high] = [paper,ink].map(luminance).sort((a,b)=>a-b);
    if ((high+.05)/(low+.05) >= 4.5) Object.assign(accents, {paper,ink});
  }
  for (const [key,val] of Object.entries(accents)) root.setProperty("--"+key,val);
  for (const weight of data.fonts) {
    const face = new FontFace("KitReview", "url(/timeline-font/"+weight+")", {weight});
    document.fonts.add(face);
    face.load().catch(()=>error(Error("Check the local review font at weight "+weight)));
  }
}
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
  const hash = new URLSearchParams({f:frame(),color:filter});
  if (region) hash.set("region",data.markers.indexOf(region));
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
  $("play").textContent=!video.paused?"Pause":pos===region.duration-1?"Replay":"Play";
}
function seek(f) {
  if (!canMove()) return;
  drawMode(false); stopLoop(); video.pause();
  const target=Math.min(region?last(region):data.frames-1,Math.max(region?region.frame:0,f));
  video.currentTime=(target+.22)/fps;
  update(true);
}
function jump(f,m=find(f)) {
  if (!canMove()) return;
  if (region) setRegion(m);
  seek(f);
}
function togglePlay() {
  if (!canMove()) return;
  if (!video.paused) return video.pause();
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
  rail.onpointerdown=()=>{if (canMove()) video.pause()};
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
  if (video.seeking) return;
  const f=frame();
  if (loop && f>last(loop)) video.currentTime=(loop.frame+.22)/fps;
  else if (region && (f>last(region) || (!loop && f===last(region)))) {
    video.pause();
    if (f>last(region)) video.currentTime=(last(region)+.22)/fps;
  } else if (region && f<region.frame) video.currentTime=(region.frame+.22)/fps;
}
function tick() {
  if (!video.paused && !video.seeking) {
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
  if (on) {video.pause();stopLoop();}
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
  if (busy || !list?.length) return;
  video.pause();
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
    const res=await fetch("/api/attach?"+new URLSearchParams({id:data.id,name:item.file.name}),{method:"POST",body:item.file});
    if (!res.ok) throw Error("Could not attach "+item.file.name);
    item.uploaded=await res.json();
  }
  return attachments.map(a=>a.uploaded);
}
async function changeNote(c,update) {
  try {
    const response=await api("/api/update",{id:data.id,cid:c.id,author:localStorage.getItem("review.name")||"Reviewer",...update});
    renderNotes(response.review);
  } catch(err) {error(err)}
}
function replyTo(c,row) {
  if (row.querySelector("form")) return;
  video.pause();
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
      a.href="/att/"+encodeURIComponent(att.file.split("/").pop())+"?"+new URLSearchParams({id:data.id,dl:"1"});
      a.textContent=att.name; a.download=att.name;actions.append(a);
    }
    for(const reply of c.replies||[]){
      const r=document.createElement("div");r.className="reply";r.textContent=reply.author+" · "+reply.text;row.append(r);
    }
    if (c.resolved) {const done=document.createElement("span");done.textContent="Resolved"; row.append(done);}
    if(c.snapshot) {
      const snap=document.createElement("a");
      snap.href="/snap/"+encodeURIComponent(c.snapshot.split("/").pop())+"?id="+encodeURIComponent(data.id);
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
  if(video.seeking||video.readyState<2) return error(Error("Wait for the selected frame to load."));
  video.pause();
  const f=frame();
  if (pending.length && pinned!==f) return error(Error("The drawing belongs to "+tc(pinned)+". Return to that frame first."));
  busy=true;$("save").disabled=true;$("note").disabled=true;
  try {
    const snap=document.createElement("canvas");snap.width=ink.width;snap.height=ink.height;
    const ctx=snap.getContext("2d");ctx.drawImage(video,0,0,snap.width,snap.height);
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
  video.pause();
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
  link.href=URL.createObjectURL(new Blob([JSON.stringify({cut:data.title,fps:data.fps,frames:data.frames,comments},null,2)],{type:"application/json"}));
  link.download="timeline-notes.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
}
async function init() {
  if (location.hash.startsWith("#/")) {location.replace("/library"+location.hash);return}
  data=await api("/api/timeline");
  if(!data.id) throw Error("No timeline configured for this server.");
  const [n,d=1]=data.fps.split("/").map(Number); fps=n/d;
  theme();Object.assign(groups,data.groups);
  $("title").textContent=data.title;document.title=data.title+" • Timeline review";
  $("client").textContent=data.client||"Timeline review";
  $("spec").textContent="Full cut  /  "+Number(fps.toFixed(3))+" fps";
  const mediaURL="/api/media?id="+encodeURIComponent(data.id);
  const media=await api(mediaURL);
  filters();prepareDrawing();prepareRange();
  video.onloadedmetadata=()=>{
    const aspect=video.videoWidth/video.videoHeight;
    video.style.aspectRatio=String(aspect);
    $("player").style.maxWidth=(aspect*66)+"vh";
    ink.width=Math.min(1920,video.videoWidth);ink.height=Math.round(ink.width/aspect);
    renderNotes(media.review);
    const target=Number(params.get("f"));
    const savedMarker=data.markers[params.get("region")];
    if (contains(savedMarker,target)) setRegion(savedMarker);
    if (Number.isInteger(target) && target>0) seek(target);
  };
  video.onloadeddata=()=>{$("save").disabled=$("import").disabled=busy;update(true)};
  video.onerror=()=>error(Error("The cut could not be played. Check the local MP4."));
  video.onpause=video.onseeked=()=>{enforceRange();update(true);if(!video.seeking)remember()};
  video.ontimeupdate=()=>{if(!video.paused)enforceRange()};
  video.onplay=()=>{if(pending.length)video.pause();else drawMode(false);syncRange(frame())};
  video.onended=()=>{if(loop){video.currentTime=(loop.frame+.22)/fps;video.play().catch(error)}};
  video.src="/media/"+encodeURIComponent(data.id);video.preload="auto";
  $("prev").onclick=()=>step(-1);$("next").onclick=()=>step(1);
  $("ahead").onclick=()=>seek(frame()+1);$("back").onclick=()=>seek(frame()-1);
  $("loop").onclick=()=>{
    if(loop) return stopLoop();
    if(!current||!canMove()) return;
    drawMode(false);loop=current;$("loop").setAttribute("aria-pressed",true);
    video.currentTime=(loop.frame+.22)/fps;video.play().catch(error);
  };
  $("attach").onclick=()=>{video.pause();$("files").click()};
  $("files").onchange=()=>{addFiles($("files").files);$("files").value=""};
  document.addEventListener("paste",e=>{if (e.clipboardData.files.length) {e.preventDefault();addFiles(e.clipboardData.files)}});
  document.addEventListener("dragover",e=>e.preventDefault());
  document.addEventListener("drop",e=>{e.preventDefault();addFiles(e.dataTransfer.files)});
  $("note").onfocus=()=>video.pause();
  $("import").onclick=()=>{video.pause();$("legacy").click()};
  $("legacy").onchange=()=>{importNotes($("legacy").files[0]);$("legacy").value=""};
  $("feedback").onsubmit=save;$("download").onclick=download;
  document.addEventListener("keydown",e=>{
    if (region && e.code==="Space" && !e.target.closest("textarea,video,input:not([type=range]),form,article") && !e.metaKey && !e.ctrlKey && !e.altKey) {
      e.preventDefault();if (!e.repeat) togglePlay();return;
    }
    if (e.target===rail && (e.key==="," || e.key===".")) {
      e.preventDefault();seek(frame()+(e.key==="."?1:-1));return;
    }
    if(e.target.closest("textarea,input,video") || e.metaKey || e.ctrlKey || e.altKey) return;
    const act={ArrowLeft:"prev",ArrowRight:"next",",":"back",".":"ahead",d:"draw"}[e.key];
    if(act){e.preventDefault();$(act).click()}
  });
  window.addEventListener("focus",()=>{if(!busy&&!$("saved").querySelector("form"))api(mediaURL).then(m=>{
    if(!busy&&!$("saved").querySelector("form"))renderNotes(m.review);
  }).catch(error)});
  window.addEventListener("beforeunload",e=>{if(busy||pending.length||attachments.length||$("note").value.trim()||$("saved").querySelector("form")){e.preventDefault();e.returnValue=""}});
  requestAnimationFrame(tick);
}
init().catch(error);
