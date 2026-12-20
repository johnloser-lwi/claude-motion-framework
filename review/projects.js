"use strict";
const $=id=>document.getElementById(id);
let projects=[],updatedOnly=false,pending=false,last="";
const plural=(n,kind)=>n+" "+kind+(n===1?"":"s");
function render(){
  const term=$("search").value.trim().toLowerCase();
  const visible=projects.filter(p=>(!updatedOnly||p.updated)&&
    [p.name,p.title,p.client].join(" ").toLowerCase().includes(term));
  visible.sort((a,b)=>($("order").value==="recent"&&((b.modified||0)-(a.modified||0)))||
    a.name.localeCompare(b.name,undefined,{numeric:true}));
  $("total").textContent=projects.length;
  $("updates").textContent="Updated  "+projects.filter(p=>p.updated).length;
  $("grid").replaceChildren();
  $("empty").hidden=!!visible.length;
  $("empty").querySelector("h2").textContent=projects.length?"No matching projects":"Your review workspace is ready";
  $("empty").querySelector("p").textContent=projects.length?"Try a different name or filter.":"Ask your agent to open a review from a Motion Kit. Each connected project will appear here.";
  for(const p of visible){
    const el=$("card").content.firstElementChild.cloneNode(true);
    const set=(selector,text)=>el.querySelector(selector).textContent=text;
    el.href=p.url;
    set("h2",p.name);
    set(".placeholder",p.name.substring(0,2).toUpperCase());
    if(p.cover){
      const img=el.querySelector("img");
      img.onerror=()=>img.remove();
      img.src=p.url+"thumb/"+encodeURIComponent(p.cover)+"?t="+p.modified;
    }
    set(".badge",p.error?"Offline":p.updated?"Updated":"");
    set(".subtitle",p.error||[p.client,p.title].filter(x=>x&&x!==p.name).join(" · ")||(p.clips?"Individual renders":"Waiting for media"));
    set(".counts",p.error?"Check the project folder":[plural(p.cuts,"cut"),plural(p.clips,"clip")].join("  ·  "));
    if(p.modified){
      const date=new Date(p.modified*1000);
      const time=el.querySelector("time");
      time.dateTime=date.toISOString(); time.title=date.toLocaleString();
      time.textContent=date.toLocaleDateString(undefined,{month:"short",day:"numeric"})+" · "+date.toLocaleTimeString(undefined,{hour:"numeric",minute:"2-digit"});
    }
    if(p.error){el.removeAttribute("href");set(".arrow","")}
    $("grid").append(el);
  }
}
async function refresh(){
  if(pending||$("restart").disabled)return;
  pending=true;
  try{
    const response=await fetch("/api/projects");
    if(!response.ok)throw Error();
    const data=await response.json(),key=JSON.stringify(data);
    if(last!==key){last=key;projects=data.projects;render()}
    $("state").textContent="Local server";$("state").className="live";
  }catch{$("state").textContent="Reconnecting";$("state").className=""}
  finally{pending=false}
}
for(const id of ["all","updates"])$(id).onclick=()=>{
  updatedOnly=id==="updates";
  $("all").setAttribute("aria-pressed",!updatedOnly);
  $("updates").setAttribute("aria-pressed",updatedOnly);
  render();
};
$("search").oninput=render;
$("order").onchange=render;
window.addEventListener("focus",refresh);
refresh();setInterval(refresh,4000);
if(location.protocol==="http:"){
  const dialog=document.querySelector("dialog");
  $("devices").hidden=$("restart").hidden=false;
  $("restart").onclick=async()=>{
    const button=$("restart");
    button.disabled=$("devices").disabled=true;
    try{
      const health=async()=> (await fetch("/api/health",{cache:"no-store",signal:AbortSignal.timeout(2000)})).json();
      const before=await health(), sharing=await (await fetch("/api/devices")).json();
      const warning=sharing.active?" Sharing will turn off. "+plural(sharing.paired,"paired device")+" will need a new link.":"";
      if(!confirm("Restart Motion Review? Save drafts first. Projects and saved comments will stay in place."+warning))return;
      button.textContent="Restarting…";
      $("state").textContent="Reconnecting";
      const res=await fetch("/api/restart",{method:"POST",headers:{"Content-Type":"application/json","X-Motion-Review":"dashboard"},
        body:JSON.stringify({instance:before.instance,sharing})});
      const status=await res.json();
      if(!res.ok)throw Error(status.error);
      for(let i=0;i<40;i++){
        await new Promise(resolve=>setTimeout(resolve,400));
        try{
          const after=await health();
          if(after.service===before.service&&after.instance!==before.instance&&after.build===status.build){
            location.reload();return;
          }
        }catch{/* The local listener is restarting. */}
      }
      throw Error("Could not reconnect. Open Motion Review from Spotlight.");
    }catch(err){alert(err.message)}
    finally{button.textContent="Restart server";button.disabled=$("devices").disabled=false;refresh()}
  };
  async function device(action=""){
    try{
      const res=await fetch("/api/devices"+action,action?{method:"POST",headers:{"X-Motion-Review":"dashboard"}}:{});
      const info=await res.json();
      if(!res.ok)throw Error(info.error);
      if(info.url){
        $("invite").hidden=false;$("link").value=info.url;
        $("copy").textContent="Copy link";
        document.querySelector("code").textContent=info.fingerprint.toUpperCase().match(/../g).join(":");
        $("sharing").textContent="Sharing is on. Creating another link replaces the unused one.";
        $("stop").hidden=false;
      }else{
        $("sharing").textContent=info.active?"Sharing is on · "+info.paired+" connected":"Sharing is off";
        $("stop").hidden=!info.active;
        if(!info.active){$("invite").hidden=true;$("link").value=""}
      }
    }catch(err){$("sharing").textContent=err.message}
  }
  $("devices").onclick=()=>{dialog.showModal();device()};
  $("create").onclick=()=>device("/invite");
  $("stop").onclick=()=>device("/stop");
  $("close").onclick=()=>dialog.close();
  $("copy").onclick=async()=>{
    $("link").select();
    try{await navigator.clipboard.writeText($("link").value);$("copy").textContent="Copied"}
    catch{$("sharing").textContent="Press Command-C to copy the selected link."}
  };
}
