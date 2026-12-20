"use strict";

const $ = id => document.getElementById(id);
const token = document.querySelector("meta[name=vault-token]").content;
const state = {slots:[], filter:"All", selected:null, detail:null, mode:"copy", tab:"files", inspectSeq:0, refreshSeq:0, busy:false};
const cel = (tag, value, cls) => {
  const el = document.createElement(tag);
  if (value !== undefined) el.textContent = String(value);
  if (cls) el.className = cls;
  return el;
};
function btn(value, cls, handler) {
  const el = cel("button", value, cls);
  el.type = "button";
  el.addEventListener("click", () => Promise.resolve().then(handler).catch(e=>toast(e.message,true)));
  return el;
}
function setPressed(el, active) { el.setAttribute("aria-pressed", String(active)); }
const fmt = bytes => bytes === 0 ? "0 B" : bytes < 1024 ? bytes+" B" : bytes < 1048576 ? (bytes/1024).toFixed(1)+" KiB" : bytes<1073741824?(bytes/1048576).toFixed(1)+" MiB":(bytes/1073741824).toFixed(2)+" GiB";
const date = t => new Date(t).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
const slot = id => state.slots.find(s=>s.id===id);
const sameScope = (a,b) => ["platform","profile","build"].every(k=>a[k]===b[k]);
let toastTimer;
function toast(message,error=false) {
  const t=$("toast");t.textContent=message;t.classList.toggle("error",error);t.hidden=false;
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.hidden=true,error?9000:4500);
}
function url(route,query={}) {const q=new URLSearchParams(query);return "/api/vault/"+route+(q.size?"?"+q.toString():"");}
async function call(route,body,query) {
  const request = {headers:{"X-Vault-Token":token}};
  if (body!==undefined) {request.method="POST";request.headers["Content-Type"]="application/json";request.body=JSON.stringify(body);}
  const res = await fetch(url(route,query),request);
  if (!res.ok) {
    let message="Local request failed ("+res.status+").";
    try {message=(await res.json()).error||message;} catch {}
    const err=new Error(message);err.status=res.status;throw err;
  }
  return res.json();
}
async function download(kind,id,path) {
  const res=await fetch(kind==="story"?url("export-story",{snapshot:id,path}):url("export",{snapshot:id,kind}),{headers:{"X-Vault-Token":token}});
  if(!res.ok) {const a=await res.json();throw new Error(a.error||"Export failed.");}
  const match=res.headers.get("Content-Disposition")?.match(/filename\*=UTF-8''(.+)$/);
  const name=match?decodeURIComponent(match[1]):"snapshot";
  const blob=await res.blob(), temp=URL.createObjectURL(blob), a=cel("a");
  a.href=temp;a.download=name;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(temp),30000);
  toast("Verified export prepared.");
}
function emptyList() {
  const wrap=cel("div",undefined,"empty"), inside=cel("div");
  inside.append(cel("div","▤","empty-mark"),cel("b",state.slots.length?"No matching saves":"Import a story save"),
      cel("p",state.slots.length?"Try a different platform or search term.":"Choose accessible local files or a folder. The original bytes will be preserved in a snapshot."));
  if(!state.slots.length)inside.append(btn("Import local save","primary",()=>showImport(false)));
  wrap.append(inside);return wrap;
}
function renderList() {
  const search=$("search").value.trim().toLowerCase();
  const items=state.slots.filter(s=>(state.filter==="All"||s.platform===state.filter)&&
      (!search||[s.name,s.title,s.profile,s.build].some(t=>t.toLowerCase().includes(search))));
  $("resultCount").textContent=items.length+" "+(items.length===1?"slot":"slots");
  const area=$("slotList");area.replaceChildren();
  if(!items.length){area.append(emptyList());return;}
  for(const s of items){
    const row=cel("button",undefined,"slot");row.type="button";row.classList.toggle("selected",s.id===state.selected);
    row.setAttribute("aria-pressed",String(s.id===state.selected));
    const icon=cel("span",undefined,"platform-icon "+(s.platform==="PS5"?"ps-icon":"xb-icon"));
    icon.setAttribute("role","img");
    icon.setAttribute("aria-label",s.platform);
    const names=cel("span");names.append(cel("span",s.name,"slot-title"),cel("span",s.title+" · "+s.profile+" · "+s.build,"slot-meta"));
    const right=cel("span",undefined,"slot-right");right.append(cel("b",fmt(s.bytes)),cel("span","Rev "+s.revision));
    row.append(icon,names,right);row.onclick=()=>selectSlot(s.id).catch(e=>toast(e.message,true));area.append(row);
  }
}
function populateSelectors() {
  for(const select of [$("sourceSelect"),$("targetSelect")]){
    const previous=select.value;select.replaceChildren(new Option("Choose a slot",""));
    for(const s of state.slots) select.append(new Option(s.name+" · "+s.platform+" · "+s.profile,s.id));
    if(state.slots.some(s=>s.id===previous))select.value=previous;
  }
  if(!$("sourceSelect").value&&state.selected)$("sourceSelect").value=state.selected;
  if(!$("targetSelect").value)$("targetSelect").value=state.slots.find(s=>s.id!==$("sourceSelect").value&&sameScope(s,slot($("sourceSelect").value)||s))?.id||"";
  updateTransfer();
}
function updateTransfer() {
  const a=slot($("sourceSelect").value),b=slot($("targetSelect").value),desc=$("transferSummary");
  let valid=false, warning=false, message="";
  if(!a||!b) message="Select two local slots.";
  else if(a.id===b.id) {message="Choose two different slots.";warning=true;}
  else if(!sameScope(a,b)){message="Platform, profile alias and build must match. Cross-platform conversion is unavailable.";warning=true;}
  else if(a.snapshot===b.snapshot){message="Both slots already contain the same snapshot.";warning=true;}
  else {valid=true;message=state.mode==="copy"?"The destination will receive the source snapshot. The source and previous destination are preserved.":"The two slots will exchange snapshots atomically. Both previous versions stay in history.";}
  desc.textContent=message;desc.classList.toggle("warning",warning);$("transferBtn").disabled=!valid;
}
function summary() {
  $("allCount").textContent=$("slotTotal").textContent=state.slots.length;
  $("psCount").textContent=state.slots.filter(s=>s.platform==="PS5").length;
  $("xbCount").textContent=state.slots.filter(s=>s.platform!=="PS5").length;
  renderList();populateSelectors();
}
async function refresh(id=state.selected) {
  const seq=++state.refreshSeq, data=await call("state");
  if(seq!==state.refreshSeq)return;
  state.slots=data.slots;
  $("storageTotal").textContent=fmt(data.storage);
  state.selected=slot(id)?.id||state.slots[0]?.id||null;
  summary();await loadDetails(state.selected);
}
async function selectSlot(id) {
  state.selected=id;renderList();await loadDetails(id);
}
function detailsClear() {
  state.detail=null;
  $("details").hidden=true;$("detailActions").hidden=true;$("detailEmpty").hidden=false;
  $("verification").hidden=true;$("detailLabel").textContent="Select a save to inspect it";
}
async function loadDetails(id) {
  const seq=++state.inspectSeq;detailsClear();
  if(!id)return;
  const data=await call("inspect",undefined,{slot:id});
  if(seq!==state.inspectSeq||id!==state.selected)return;
  state.detail=data;$("detailEmpty").hidden=true;$("details").hidden=false;$("detailActions").hidden=false;
  $("detailLabel").textContent=data.slot.name+" · Revision "+data.slot.revision;
  const meta=$("meta");meta.replaceChildren();
  const add=(label,value,full=false)=>{const d=cel("div",undefined,full?"full":"");d.append(cel("span",label),cel("b",value));meta.append(d);};
  add("Story label",data.slot.title);add("Platform",data.slot.platform);add("Profile alias",data.slot.profile);add("Game build",data.slot.build);
  add("File count",data.slot.file_count);add("Payload size",fmt(data.slot.bytes));add("Last changed",date(data.slot.updated));add("Snapshot fingerprint",data.slot.fingerprint.slice(0,16)+"…");
  if(data.slot.notes)add("Notes",data.slot.notes,true);
  renderDetails();
}
function makeTable(headers,rows) {
  const table=cel("table"),thead=cel("thead"),tr=cel("tr");
  for(const h of headers)tr.append(cel("th",h));thead.append(tr);table.append(thead);
  const body=cel("tbody");
  for(const r of rows){const row=cel("tr");
    for(const value of r){const td=cel("td");if(value instanceof Node)td.append(value);else td.textContent=value;row.append(td);}
    body.append(row);
  }
  table.append(body);return table;
}
function renderDetails(){
  if(!state.detail)return;const d=state.detail;
  setPressed($("filesTab"),state.tab==="files");setPressed($("historyTab"),state.tab==="history");
  const area=$("detailTable");area.replaceChildren();
  if(state.tab==="files")area.append(makeTable(["Relative path","SHA-256","Size"],d.files.map(f=>[f.path,cel("span",f.hash,"mono"),fmt(f.size)])));
  else area.append(makeTable(["Snapshot / event","Recorded","Action"],d.history.map(h=>{
    const description=cel("div");description.append(cel("b",h.title),cel("div",h.kind+" · "+h.fingerprint.slice(0,10),"slot-meta"));
    const actions=cel("div",undefined,"actions");
    const restore=btn(h.snapshot===d.slot.snapshot?"Active":"Restore","secondary",()=>confirmRestore(d.slot,h));restore.disabled=h.snapshot===d.slot.snapshot;
    actions.append(restore,btn("↓","secondary",()=>download("pack",h.snapshot)));
    return [description,date(h.time),actions];
  })));
}
function modal(title,content) {
  $("modalTitle").textContent=title;$("modalContent").replaceChildren(content);
  if(!$("modal").open)$("modal").showModal();
}
function closeModal(){if(!state.busy&&$("modal").open)$("modal").close();}
$("closeModal").onclick=closeModal;
$("modal").addEventListener("cancel",e=>{if(state.busy)e.preventDefault();});
function errorArea(){const e=cel("div",undefined,"modal-error");e.hidden=true;return e;}
function field(title, id, placeholder, options={}) {
  const wrapper=cel("div",undefined,"field"+(options.full?" full":"")),lab=cel("label",title);
  lab.htmlFor=id;let input;
  if(options.choices){input=cel("select");for(const v of options.choices)input.append(new Option(v,v));}
  else {input=cel(options.textarea?"textarea":"input");input.placeholder=placeholder||"";input.maxLength=options.textarea?1000:100;input.required=!options.optional;}
  input.id=id;if(options.value!=null)input.value=options.value;
  wrapper.append(lab,input);return {wrapper,input};
}
function submitButton(text,form,error,action){
  const b=cel("button",text,"primary");b.type="submit";
  form.addEventListener("submit",async e=>{
    e.preventDefault();if(state.busy)return;
    error.hidden=true;state.busy=true;b.disabled=true;const original=b.textContent;b.textContent="Working…";
    try {await action();state.busy=false;closeModal();}
    catch(err){error.textContent=err.message;error.hidden=false;if(err.status===409)refresh().catch(()=>{});}
    finally{state.busy=false;b.disabled=false;b.textContent=original;}
  });return b;
}
function modalForm(hint){
  const form=cel("form");form.append(cel("p",hint,"modal-hint"));
  const error=errorArea(),footer=cel("div",undefined,"modal-actions");
  footer.append(btn("Cancel","secondary",closeModal));return {form,error,footer};
}
async function asBase64(file) {
  return new Promise((resolve,reject)=>{
    const reader=new FileReader();reader.onerror=()=>reject(new Error("Could not read "+file.name));
    reader.onload=()=>resolve(reader.result.slice(reader.result.indexOf(",")+1));
    reader.readAsDataURL(file);
  });
}
function showImport(pack){
  const {form,error,footer}=modalForm(pack?"Restore a snapshot exported by Save Vault. Its original metadata and files are verified on import.":"Import a save you can already access on this computer. These are local workspace slots; no account or console communication happens.");
  const grid=cel("div",undefined,"form-grid");
  const n=field("Workspace slot name","importName","e.g. Chapter 3 backup",{full:pack});
  grid.append(n.wrapper);let p,profile,build,title,notes;
  if(!pack){
    p=field("Platform","importPlatform","",{choices:["PS5","Xbox Series X|S"],value:state.filter==="Xbox Series X|S"?"Xbox Series X|S":"PS5"});
    profile=field("Profile alias","importProfile","e.g. My console");
    build=field("Installed game build","importBuild","e.g. 1.003.001");
    title=field("Story label","importTitle","e.g. Before finale",{full:true});
    notes=field("Notes (optional)","importNotes","Chapter, mission or context",{optional:true,textarea:true,full:true});
    grid.append(p.wrapper,profile.wrapper,build.wrapper,title.wrapper,notes.wrapper);
  }
  form.append(grid);
  const files=cel("input"),dir=cel("input");files.type=dir.type="file";files.hidden=dir.hidden=true;
  files.multiple=!pack;dir.multiple=true;dir.setAttribute("webkitdirectory","");
  if(pack)files.accept=".svpack,application/zip";
  let selected=[];
  const tools=cel("div",undefined,"file-tools"),listing=cel("div","No local files selected","file-selection");
  const choose=btn(pack?"Choose backup":"Choose files","secondary",()=>files.click());
  choose.id="chooseFiles";tools.append(choose);
  if(!pack){const pick=btn("Choose folder","secondary",()=>dir.click());pick.id="chooseFolder";tools.append(pick);}
  function fileChange(list,folder) {
    selected=Array.from(list).map(f=>({file:f,name:(folder?f.webkitRelativePath.split("/").slice(1).join("/"):f.name).normalize("NFC")}));
    listing.textContent=selected.length?selected.length+" file(s) · "+fmt(selected.reduce((n,x)=>n+x.file.size,0))+" · "+selected.slice(0,5).map(x=>x.name).join(", ")+(selected.length>5?" …":""):"No files selected";
    if(!n.input.value&&selected.length)n.input.value=selected[0].name.split("/").pop().replace(/\.[^.]+$/,"").slice(0,100);
    if(title&&!title.input.value)title.input.value=n.input.value;
  }
  files.onchange=()=>fileChange(files.files,false);dir.onchange=()=>fileChange(dir.files,true);
  form.append(files,dir,tools,listing,error,footer);
  footer.append(submitButton(pack?"Import backup":"Create slot",form,error,async()=>{
    if(!selected.length)throw new Error("Choose a local file or folder.");
    const cap=(pack?65.5:64)*1024*1024;
    if(selected.length>512||selected.reduce((s,x)=>s+x.file.size,0)>cap)throw new Error("Import exceeds the file count or byte limit.");
    let result;
    if(pack)result=await call("import-pack",{name:n.input.value,data:await asBase64(selected[0].file)});
    else {
      const payload=[];
      for(const x of selected)payload.push({name:x.name,data:await asBase64(x.file)});
      result=await call("import",{meta:{name:n.input.value,platform:p.input.value,profile:profile.input.value,build:build.input.value,title:title.input.value,notes:notes.input.value},files:payload});
    }
    state.filter="All";document.querySelectorAll("[data-filter]").forEach(x=>x.classList.toggle("active",x.dataset.filter==="All"));
    $("search").value="";await refresh(result.id);toast("Snapshot imported and hash-verified.");
  }));
  modal(pack?"Import backup":"Import a local save",form);
}
async function showStoryEditor(initialPath="") {
  if(!state.detail)return;
  const id=state.detail.slot.id;
  const info=await call("editor",undefined,{slot:id});
  if(state.selected!==id)return;
  const outer=cel("div");
  const summary=cel("p",info.slot.name+" · "+info.slot.platform+" · "+info.slot.build+" · revision "+info.slot.revision,"modal-hint");
  outer.append(summary);
  if(!info.candidates.length){
    outer.append(cel("div","No plaintext JSAV story file found. Import an already-decrypted standalone JSAV payload. Protected console containers, cloud files and wrapped saves cannot be edited here.","explain warning"));
    modal("Story editor",outer);return;
  }
  const file=cel("select");file.setAttribute("aria-label","Plaintext save file");
  for(const name of info.candidates)file.append(new Option(name,name));
  if(info.candidates.includes(initialPath))file.value=initialPath;
  outer.append(file);
  const deck=cel("div");outer.append(deck);
  let generation=0;
  async function load(){
    const seq=++generation, path=file.value;
    deck.replaceChildren(cel("p","Checking JSAV structure…","modal-hint"));
    try{
      const data=await call("editor",undefined,{slot:id,path});
      if(seq!==generation)return;
      draw(data,path);
    }catch(e){
      if(seq===generation)deck.replaceChildren(cel("div",e.message,"modal-error"));
    }
  }
  function draw(data,path){
    deck.replaceChildren();deck.dataset.path=path;
    const doc=data.document, pending=new Map();
    const heading=cel("div",undefined,"editor-heading");
    heading.append(cel("b",doc.format+" · "+doc.blocks+" verified index entries"),
      btn("Export JSAV ↓","secondary",()=>download("story",data.slot.snapshot,path)));
    deck.append(heading);
    const hint=cel("div","Edits apply only to this plaintext file. Raw appearance and gameplay fields have unknown meanings unless identified. Use values valid for this character and build. Wallet cash is capped at $20,000; bank balances and mirrored stats are unchanged.","explain warning");
    deck.append(hint);
    if(!doc.groups.some(g=>g.fields.length)){
      deck.append(cel("p","No supported field signatures were found. The file remains unchanged.","modal-hint"));return;
    }
    const tabs=cel("div",undefined,"editor-tabs");
    const filter=cel("input");filter.type="search";filter.placeholder="Filter field name, hash, path or value";
    filter.setAttribute("aria-label","Filter editable fields");
    const list=cel("div",undefined,"editor-list"), foot=cel("div",undefined,"modal-actions");
    const error=errorArea(), status=cel("span","0 pending changes","modal-hint");
    let active=doc.groups.find(g=>g.fields.length);
    const apply=btn("Save changes","primary",async()=>{
      if(state.busy||!pending.size)return;
      if(!confirm("Create a new local snapshot with "+pending.size+" field edit(s)? The previous snapshot is kept in version history."))return;
      state.busy=true;apply.disabled=true;error.hidden=true;
      try{
        const res=await call("edit-story",{slot:id,revision:data.slot.revision,path,changes:[...pending].map(([id,value])=>({id,value}))});
        await refresh(id);state.busy=false;closeModal();toast(res.changed+" field(s) changed · previous snapshot preserved.");
      }catch(e){error.textContent=e.message;error.hidden=false;}
      finally{state.busy=false;apply.disabled=!pending.size;}
    });
    function showStatus(){
      status.textContent=pending.size+" pending change"+(pending.size===1?"":"s");
      apply.disabled=!pending.size||state.busy;
    }
    function render(){
      list.replaceChildren();
      tabs.querySelectorAll("button").forEach(b=>setPressed(b,b.dataset.group===active.id));
      const query=filter.value.trim().toLowerCase();
      const fields=active.fields.filter(f=>!query||[f.name,f.path,f.value].some(x=>x.toLowerCase().includes(query)));
      if(!fields.length)list.append(cel("p","No matching editable values.","modal-hint"));
      for(const f of fields){
        const row=cel("div",undefined,"editor-row"), desc=cel("div");
        const label=cel("label",f.name);label.htmlFor="edit-"+f.id;
        desc.append(label,cel("div",f.path,"mono editor-path"),cel("small","Original: "+f.value));
        const control=cel("div",undefined,"editor-control");
        let input;
        if(f.kind==="wheel"){
          input=cel("select");for(const option of f.options)input.append(new Option(option.label,option.value));
        }else if(f.kind==="bool"){
          input=cel("select");input.append(new Option("true","true"),new Option("false","false"));
        }else{
          input=cel("input");input.type="text";input.maxLength=80;
          input.inputMode=f.kind==="int"?"numeric":f.kind==="float"?"decimal":"text";
          if(f.min!==undefined)input.title="Allowed: "+f.min+" to "+f.max;
        }
        input.id="edit-"+f.id;input.value=pending.get(f.id)??f.value;
        function changed(){if(input.value===f.value)pending.delete(f.id);else pending.set(f.id,input.value);showStatus();}
        input.oninput=changed;input.onchange=changed;control.append(input);
        if(f.kind==="hash"){
          // Reuse same-width hash values seen at the same relative field
          // (array indices differ, object member chain remains the same).
          const shape=x=>x.replace(/\/\d+(?=\/|$)/g,"/[]");
          const values=[...new Set(active.fields.filter(x=>x.kind==="hash"&&x.id!==f.id&&x.value.length===f.value.length&&shape(x.path)===shape(f.path)).map(x=>x.value))].slice(0,100);
          if(values.length){
            const donor=cel("select");donor.setAttribute("aria-label","Use observed appearance ID");
            donor.append(new Option("Use observed ID…",""));for(const v of values)donor.append(new Option(v,v));
            donor.onchange=()=>{if(donor.value){input.value=donor.value;changed();}donor.value="";};
            control.append(donor);
          }
        }
        row.append(desc,control);list.append(row);
      }
      if(active.limited||doc.limited)list.append(cel("p","Field list capped for this document.","modal-hint"));
    }
    for(const g of doc.groups){
      const button=btn(g.name+" ("+g.fields.length+")","secondary",()=>{active=g;render();});
      button.dataset.group=g.id;button.disabled=!g.fields.length;tabs.append(button);
    }
    filter.oninput=render;
    foot.append(status,btn("Discard edits","secondary",()=>{pending.clear();render();showStatus();}),apply);
    deck.append(tabs,filter,list,error,foot);
    render();showStatus();
  }
  file.onchange=()=>{if(deck.querySelector(".editor-row")&&!confirm("Switch the save file and discard any unsaved changes?")){file.value=deck.dataset.path||info.candidates[0];return;}load();};
  modal("Story save editor",outer);
  await load();
}
async function showCapture() {
  const data=await call("live");
  if(!data.slots.length){toast("Open or download a decrypted story save in the full editor first.",true);return;}
  const {form,error,footer}=modalForm("Capture the full editor’s saved plaintext story bytes. Unsaved drafts are not captured. This makes a separate local snapshot, not a console transfer.");
  const picker=cel("select");
  picker.setAttribute("aria-label","Open story save");
  for(const s of data.slots)picker.append(new Option(s.title+" · "+s.name+(s.modified?" · edited":""),s.file));
  const platform=field("Platform","capturePlatform","",{choices:["PS5","Xbox Series X|S"],value:data.platform||"PS5"});
  platform.input.disabled=!!data.platform;
  const profile=field("Profile alias","captureProfile","My profile"), build=field("Game build","captureBuild","Installed game build");
  const name=field("Archive slot name","captureName","",{value:data.slots[0].title.slice(0,100)});
  picker.onchange=()=>{name.input.value=data.slots.find(s=>s.file===picker.value).title.slice(0,100);};
  form.append(picker,platform.wrapper,profile.wrapper,build.wrapper,name.wrapper,error,footer);
  footer.append(submitButton("Capture snapshot",form,error,async()=>{
    const result=await call("capture",{selection:data.selection,file:picker.value,meta:{platform:platform.input.value,profile:profile.input.value,build:build.input.value,name:name.input.value,title:name.input.value,notes:"Captured from full editor"}});
    await refresh(result.id);toast("Saved plaintext captured in the archive.");
  }));
  modal("Capture open save",form);
}
async function showFullEditor(){
  const d=state.detail;if(!d)return;
  const {form,error,footer}=modalForm("Open an independent plaintext copy in the full editor. This does not restore or send anything to a console. Close any standalone file already open there first.");
  const f=cel("select");f.setAttribute("aria-label","Story payload");
  for(const item of d.files)f.append(new Option(item.path,item.path));
  form.append(f,error,footer);
  footer.append(submitButton("Open copy",form,error,async()=>{
    await call("open-full",{slot:d.slot.id,revision:d.slot.revision,path:f.value});
    location.href="/";
  }));
  modal("Open in full editor",form);
}
function showName(action) {
  const d=state.detail;if(!d)return;const s=d.slot,branch=action==="branch";
  const {form,error,footer}=modalForm(branch?"Create another local slot sharing this immutable snapshot. Renaming or transferring either slot will keep both histories.":"Change the workspace label. File names and snapshot bytes stay unchanged.");
  const f=field("Slot name","newName","",{value:branch?(s.name+" copy").slice(0,100):s.name});
  form.append(f.wrapper,error,footer);
  footer.append(submitButton(branch?"Duplicate slot":"Save name",form,error,async()=>{
    const v=await call(action,{slot:s.id,revision:s.revision,name:f.input.value});
    await refresh(v.id);toast(branch?"Slot duplicated.":"Slot renamed.");
  }));
  modal(branch?"Duplicate snapshot":"Rename slot",form);
}
async function reviewTransfer() {
  const a=slot($("sourceSelect").value),b=slot($("targetSelect").value),mode=state.mode;
  if(!a||!b||a.id===b.id||!sameScope(a,b))return;
  const comparison=await call("compare",undefined,{source:a.id,destination:b.id});
  if(comparison.source_revision!==a.revision||comparison.destination_revision!==b.revision) {await refresh();throw new Error("Slots changed. Review the refreshed selection.");}
  const {form,error,footer}=modalForm(mode==="copy"?"Copy "+a.name+" into "+b.name+". The source and previous destination stay available.":"Exchange "+a.name+" and "+b.name+". Both previous versions stay available.");
  const changes=comparison.files.filter(f=>f.status!=="same").length;
  form.append(cel("b",changes+" changed file path(s) · "+comparison.files.length+" total"));
  const diff=cel("div",undefined,"comparison scroll-table");
  diff.append(makeTable(["Path","Source","Destination"],comparison.files.map(f=>[f.path,cel("span",f.source?fmt(f.source.size):"—","status-"+f.status),f.destination?fmt(f.destination.size):"—"])));
  form.append(diff,cel("p","Comparison uses payload hashes. The app cannot verify that the game will accept a save.","modal-hint"),error,footer);
  footer.append(submitButton(mode==="copy"?"Copy snapshot":"Exchange snapshots",form,error,async()=>{
    await call("transfer",{source:a.id,destination:b.id,source_revision:a.revision,destination_revision:b.revision,mode});
    await refresh(b.id);toast(mode==="copy"?"Local slot copied.":"Local slots exchanged.");
  }));
  modal("Confirm local "+mode,form);
}
function confirmRestore(s,h){
  const {form,error,footer}=modalForm("Restore the snapshot recorded on "+date(h.time)+" ("+h.title+"). The currently active version will stay in history.");
  form.append(error,footer);
  footer.append(submitButton("Restore snapshot",form,error,async()=>{
    await call("restore",{slot:s.id,snapshot:h.snapshot,revision:s.revision});await refresh(s.id);toast("Previous snapshot restored.");
  }));
  modal("Restore version",form);
}
function showGuide(){
  const content=cel("div",undefined,"guide");
  const entries=[
    ["Local vault","This app handles already-accessible files. It does not decrypt, reassign accounts, connect to Xbox cloud storage or make a protected native PS5 save importable. A backup archive is for this app."],
    ["Xbox Series X|S","Use the same Xbox profile on both consoles. Save in story mode, quit the game, let the upload finish, then start the game on the destination console. If a conflict appears, verify the dates and progress before choosing a copy."],
    ["PS5 / PS5 Pro","Use the same PlayStation account and supported console data transfer or PlayStation Plus cloud storage. Native PS5 saves cannot be individually copied to USB using the PS4 save-copy feature. Full USB console restoration erases existing console data."],
    ["Compatibility","A local slot label does not alter embedded game ownership, slot identity, encryption or game build. This vault does not convert Xbox saves into PS5 saves. Keep an independent, official backup."]
  ];
  for(const [heading,body] of entries){content.append(cel("h3",heading),cel("p",body));}
  modal("Supported console transfer methods",content);
}
document.querySelectorAll("[data-filter]").forEach(el=>el.onclick=()=>{state.filter=el.dataset.filter;document.querySelectorAll("[data-filter]").forEach(e=>e.classList.toggle("active",e===el));renderList();});
$("search").oninput=renderList;
$("sourceSelect").onchange=$("targetSelect").onchange=updateTransfer;
$("copyMode").onclick=()=>{state.mode="copy";setPressed($("copyMode"),true);setPressed($("exchangeMode"),false);updateTransfer();};
$("exchangeMode").onclick=()=>{state.mode="exchange";setPressed($("copyMode"),false);setPressed($("exchangeMode"),true);updateTransfer();};
$("transferBtn").onclick=()=>reviewTransfer().catch(e=>toast(e.message,true));
$("importBtn").onclick=()=>showImport(false);$("importPackBtn").onclick=()=>showImport(true);$("guideBtn").onclick=showGuide;
$("renameBtn").onclick=()=>showName("rename");$("branchBtn").onclick=()=>showName("branch");
$("filesTab").onclick=()=>{state.tab="files";renderDetails();};$("historyTab").onclick=()=>{state.tab="history";renderDetails();};
$("captureBtn").onclick=()=>showCapture().catch(e=>toast(e.message,true));
$("fullEditBtn").onclick=()=>showFullEditor().catch(e=>toast(e.message,true));
$("editorBtn").onclick=()=>showStoryEditor().catch(e=>toast(e.message,true));
$("verifyBtn").onclick=async()=>{
  const id=state.detail?.slot.snapshot;if(!id)return;
  try{const result=await call("verify",undefined,{snapshot:id});if(state.detail?.slot.snapshot!==id)return;
    $("verification").textContent="SHA-256 verified · "+result.files+" files · "+result.fingerprint;$("verification").hidden=false;toast("Snapshot verified.");
  }catch(e){toast(e.message,true);}
};
$("exportPackBtn").onclick=()=>state.detail&&download("pack",state.detail.slot.snapshot).catch(e=>toast(e.message,true));
$("exportRawBtn").onclick=()=>state.detail&&download("raw",state.detail.slot.snapshot).catch(e=>toast(e.message,true));
async function showCompareLab(){
  if(!state.slots.length)throw new Error("Import a snapshot first.");
  const box=cel("div",undefined,"lab"), choices=cel("div",undefined,"lab-grid"), out=cel("div");
  const slots=state.slots.slice(), selectors=[];
  for(let i=0;i<2;i++){
    const group=cel("div",undefined,"field"), pick=cel("select"), rev=cel("select");
    pick.setAttribute("aria-label",i?"Right slot":"Left slot");rev.setAttribute("aria-label",i?"Right revision":"Left revision");
    for(const s of slots)pick.append(new Option(s.name+" · "+s.platform,s.id));
    pick.value=slots[i%slots.length].id;
    let seq=0;
    const load=async()=>{const id=++seq;rev.disabled=true;rev.replaceChildren();const d=await call("inspect",undefined,{slot:pick.value});if(id!==seq)return;
      const seen=new Set();for(const h of d.history){if(seen.has(h.snapshot))continue;seen.add(h.snapshot);rev.append(new Option(h.kind+" · "+date(h.time)+" · "+h.snapshot.slice(0,8),h.snapshot));}
      rev.value=d.slot.snapshot;rev.disabled=false;};
    pick.onchange=()=>{out.replaceChildren();load().catch(e=>toast(e.message,true));};
    rev.onchange=()=>out.replaceChildren();
    group.append(cel("label",i?"Right snapshot":"Left snapshot"),pick,rev);choices.append(group);selectors.push({rev,load});
  }
  const run=btn("Compare verified snapshots","primary",async()=>{
    if(selectors.some(s=>s.rev.disabled||!s.rev.value))throw new Error("Wait for the revision lists.");
    const q={left:selectors[0].rev.value,right:selectors[1].rev.value};
    run.disabled=true;
    try{
      const data=await call("compare-detail",undefined,q);
      const files=cel("div",undefined,"lab-files"), file=cel("select"), detail=cel("div"), page=cel("div",undefined,"lab-page"), semantic=cel("div");
      const fieldDiff=btn("Compare decoded field positions","secondary",async()=>{
        const path=file.value;fieldDiff.disabled=true;
        try{const d=await call("compare-detail",undefined,{...q,path,offset:"0",fields:"1"});if(file.value!==path)return;
          const table=cel("div",undefined,"lab-files");table.append(makeTable(["Field / path","Left","Right"],d.fields.map(f=>[f.name+" · "+f.path,f.left??"—",f.right??"—"])));
          semantic.replaceChildren(cel("p",d.fields.length+" changed field positions. Matching paths are not proof of item identity."+(d.fields_limited?" Some fields are omitted by parser limits or ambiguity.":""),"modal-hint"),table);
        }finally{fieldDiff.disabled=false;}
      });fieldDiff.disabled=!data.compatible;
      file.setAttribute("aria-label","File to compare");
      for(const f of data.files)file.append(new Option(f.status.toUpperCase()+" · "+f.path,f.path));
      const fileTable=makeTable(["File","Change","Left","Right"],data.files.map(f=>[f.path,f.status,f.left?fmt(f.left.size):"—",f.right?fmt(f.right.size):"—"]));
      files.append(fileTable);out.replaceChildren(cel("p",data.compatible?"Matching platform, profile and build.":"Different scopes — read-only inspection, no conversion.","modal-hint"),files,file,detail,page,fieldDiff,semantic);
      let seq=0;
      async function showPage(offset=0){
        const request=++seq, path=file.value;if(!path)return;
        const info=data.files.find(f=>f.path===path);detail.replaceChildren(cel("p","Left SHA-256: "+(info.left?.hash||"Absent"),"lab-hash"),cel("p","Right SHA-256: "+(info.right?.hash||"Absent"),"lab-hash"));
        const res=await call("compare-detail",undefined,{...q,path,offset:String(offset)});
        if(request!==seq)return;
        const p=res.page, l=p.left.match(/../g)||[],r=p.right.match(/../g)||[], t=cel("div",undefined,"lab-hex");
        for(let i=0;i<Math.max(l.length,r.length);i+=16){
          const line=cel("div",undefined,"lab-hex-row");line.append(cel("span",(offset+i).toString(16).padStart(8,"0")));
          for(const bytes of [l,r]){const side=cel("div",undefined,"lab-hex-side");for(let j=i;j<Math.min(i+16,Math.max(l.length,r.length));j++){const v=cel("span",bytes[j]||"--");if(l[j]!==r[j])v.className="lab-changed";side.append(v);}line.append(side);}
          t.append(line);
        }
        const prev=btn("Previous","secondary",()=>showPage(offset-256)),next=btn("Next","secondary",()=>showPage(offset+256));
        prev.disabled=offset===0;next.disabled=offset+256>=p.total;
        const jump=cel("input");jump.type="number";jump.min="0";jump.max=String(Math.max(0,Math.ceil(p.total/256)-1));jump.value=String(offset/256);jump.setAttribute("aria-label","Page number (zero based)");
        const go=btn("Go to page","secondary",()=>{const n=Number(jump.value);if(!Number.isSafeInteger(n)||n<0||n>Number(jump.max))throw new Error("Invalid page.");return showPage(n*256);});
        const nav=cel("div",undefined,"lab-nav");nav.append(prev,next,jump,go);
        page.replaceChildren(cel("p","Byte offset 0x"+offset.toString(16)+" · "+p.changed+" differing bytes on this page · "+fmt(p.total),"modal-hint"),cel("p","Offset / left bytes / right bytes","modal-hint"),t,nav);
      }
      file.onchange=()=>{semantic.replaceChildren();showPage().catch(e=>toast(e.message,true));};if(data.files.length)await showPage();
    }finally{run.disabled=false;}
  });
  box.append(choices,run,out);modal("Compare saves",box);
  await Promise.all(selectors.map(s=>s.load()));
}
async function showBatchLab(){
  const box=cel("div",undefined,"lab"), picker=cel("div",undefined,"lab-files"), rows=cel("div"), status=cel("p",undefined,"modal-hint");
  const chosen=new Map(), slots=state.slots.slice();let generation=0;
  if(slots.length<2)throw new Error("Import at least two matching saves first.");
  for(const s of slots){
    const label=cel("label",undefined,"lab-check"), c=cel("input");c.type="checkbox";
    c.onchange=()=>{generation++;rows.replaceChildren();apply.disabled=true;
      if(c.checked){if(chosen.size>=8||[...chosen.values()].some(x=>!sameScope(x,s))){c.checked=false;toast("Choose up to eight slots with the same platform, profile and build.",true);return;}chosen.set(s.id,s);}
      else chosen.delete(s.id);status.textContent=chosen.size+" selected";};
    label.append(c,cel("span",s.name+" · "+s.platform+" · "+s.profile+" · "+s.build));picker.append(label);
  }
  let edits=[];
  const apply=btn("Commit batch","primary",async()=>{
    if(state.busy)return;
    const submitted=edits.map(e=>e.read());
    const review=edits.map((e,i)=>e.label()+": "+submitted[i].changes[0].value).join("\n");
    if(!confirm("Apply these changes atomically? Originals remain in history.\n"+review))return;
    state.busy=true;apply.disabled=true;
    try{const result=await call("batch-edit",{edits:submitted});state.busy=false;closeModal();toast(result.changed+" fields saved across "+result.results.length+" slots.");await refresh();}
    finally{state.busy=false;apply.disabled=false;}
  });apply.disabled=true;
  const prepare=btn("Load editable fields","secondary",async()=>{
    if(chosen.size<2)throw new Error("Select at least two slots.");
    const gen=++generation;apply.disabled=true;rows.replaceChildren();edits=[];
    const cards=[];
    for(const s of chosen.values()){
      const info=await call("editor",undefined,{slot:s.id});
      if(gen!==generation)return;
      if(!info.candidates.length)throw new Error(s.name+" has no supported story file.");
      const card=cel("div",undefined,"lab-edit"), file=cel("select"), field=cel("select"), value=cel("input"), old=cel("p",undefined,"modal-hint");
      file.setAttribute("aria-label",s.name+" file");field.setAttribute("aria-label",s.name+" field");value.setAttribute("aria-label",s.name+" new value");value.maxLength=80;
      for(const f of info.candidates)file.append(new Option(f,f));
      let fields=[],rev=info.slot.revision,seq=0,loadedPath="";
      function selectField(){const f=fields.find(x=>x.id===field.value);old.textContent=f?"Current: "+f.value+" · "+f.path:"No supported numeric fields";value.value=f?.value||"";value.disabled=!f;}
      async function load(){
        const n=++seq;field.disabled=true;value.disabled=true;loadedPath="";
        const p=file.value,d=await call("editor",undefined,{slot:s.id,path:p});if(n!==seq||gen!==generation)return;
        if(d.slot.revision!==rev)throw new Error(s.name+" changed. Reload batch fields.");
        fields=d.document.groups.flatMap(g=>g.fields).filter(f=>["int","float","bool","hash"].includes(f.kind));
        field.replaceChildren(...fields.map(f=>new Option(f.name+" · "+f.path,f.id)));field.disabled=false;loadedPath=p;selectField();
      }
      field.onchange=selectField;file.onchange=()=>load().catch(e=>toast(e.message,true));
      card.append(cel("b",s.name+" · rev "+rev),file,field,old,value);cards.push(card);
      await load();if(gen!==generation)return;
      edits.push({label:()=>s.name+" / "+(fields.find(x=>x.id===field.value)?.name||"")+" ("+(fields.find(x=>x.id===field.value)?.value||"")+") → new value",
        read:()=>{const f=fields.find(x=>x.id===field.value);if(!f||field.disabled||loadedPath!==file.value||!value.value.trim()||value.value===f.value)throw new Error("Choose a changed value in "+s.name+".");return {slot:s.id,revision:rev,path:file.value,changes:[{id:f.id,value:value.value}]};}});
    }
    if(gen===generation){rows.replaceChildren(...cards);apply.disabled=false;}
  });
  box.append(cel("p","Choose 2–8 archived slots. Each slot is edited independently; nothing is uploaded to either console. Raw fields are inferred types, not confirmed gameplay meanings.","modal-hint"),picker,status,prepare,rows,apply);
  modal("Batch edit saves",box);
}
$("compareLabBtn").onclick=()=>showCompareLab().catch(e=>toast(e.message,true));
$("batchLabBtn").onclick=()=>showBatchLab().catch(e=>toast(e.message,true));

refresh().catch(e=>toast(e.message,true));
