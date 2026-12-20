// Xbox cloud workflow by LotteWS (pull request #120). GNU GPL v3; see LICENSE.
// EXPERIMENTAL, Windows only. Tested on Xbox by players (LotteWS on an Xbox Series X, NeoK182, jays8043 and others),
// not by the Save Garage maintainer.
(function (window, document) {
  'use strict';
  const steps = [['connect','Connect'],['signin','Sign in'],['download','Download'],['operations','Operations'],['edit','Edit'],['send','Send back']];
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  // 1.60.0 (GitHub #375): the same words as the PS5 Done card's (ui/app.js PCT_NOTE)
  const PCT_NOTE = 'The percentage in a save’s title in the game’s save list, such as (71%), comes from the game. It changes only when the game saves again, so check your progress in the pause menu after you load.';
  const UPLOAD_WARNING = 'Uploading to Xbox will force Microsoft to close the game currently running on your console and update its save data. Save and close the game first. Otherwise, your current unsaved progress and autosave will be permanently lost.';
  const CONFIRM_EXTRA = 'This is experimental. It replaces your GTA VI cloud saves; Save Garage backs them up first, and Restore backup puts them back.';
  const PUTBACK_EXTRA = 'This is experimental. Save Garage backs up your cloud saves first, so Restore backup can undo it.';
  const uploadNotice = () => `<div class="callout danger sgxb-upload-warning">${esc(UPLOAD_WARNING)}</div>`;
  const active = () => window.SGPlatformChoice?.getPlatform() === 'xbox';
  const T = s => window.SGI18N?.tr(s) ?? s;
  const ic = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  let step = 'connect', bridge, state = {}, revision = '', message = '', understood = false;
  let failure = null;   // 1.53.0: what failed, as {code, detail, log}, for the page's problem card (window.SGProblem)
  let lastAction = null;   // 1.56.0: the action behind failure, so a card's Try again does it again (RETRYABLE)
  const RETRYABLE = ['signin', 'download', 'upload', 'restore'];
  // the codes a key file download ends with (engine/app.py xbox_fetch_keys): GitHub's answer or the network, the
  // revocation check Windows couldn't make, a file that isn't the one expected
  const KEY_FETCH_CODE = c => /^xbox_keys_/.test(c||'') || c==='tls_revocation_check';
  const ACCOUNT_CODES = ['xbox_game_not_played', 'xbox_cloud_not_found', 'xbox_cloud_denied', 'xbox_game_missing'];
  let requestPending = false, leaving = false;
  // Open a save from this computer (1.52.0, Pilliwinx): what /api/platform/inspect said of the file, folder or zip
  // (info), the save of it to use (save), the slot of this account to replace (container), and the read in progress
  let place = {};
  // Restore an older save (1.58.0, Discord thread 1580834813580021770): the backups kept on this PC (POST
  // /api/xbox-cloud/backups: kept.list, newest first), the saves ticked in each (ticked[id]: containers), whether the
  // older ones are shown, and keptRev, what the list was read for (a new download, a send, another account)
  let kept = {state: '', list: [], others: 0}, ticked = {}, keptMore = false, keptRev = '', keptScroll = false;
  const KEPT_SHOWN = 5;
  const cloud = () => state.xboxCloud || {};
  const busy = () => requestPending || state.job?.status === 'running';
  function button(action, text, disabled=false) {
    return `<button type="button" class="btn${['next','signin','confirm','download','editor','upload'].includes(action)?' primary':''}" data-xbox-action="${action}" ${disabled?'disabled':''}>${text}</button>`;
  }
  // 1.57.0 (GitHub #209, #285, abxenq): where the steps ask for the key file, Load the file myself sits next to its
  // download, for networks where the download fails (a blocked revocation check, a broken proxy). The picker, its way
  // round and its route are the page's own (ui/app.js keysPicker, keysManual, keysSend, through the bridge)
  const keysPicker = off => cloud().keys ? '' : bridge?.keysPicker?.(off) || '';
  function navMarkup() {
    const i=steps.findIndex(s=>s[0]===step);
    return `<nav class="sgxb-nav" aria-label="Xbox steps"><button class="btn quiet" data-xbox-go="${i?steps[i-1][0]:'platform'}">Previous</button><button class="btn quiet" data-xbox-go="platform">Choose your console</button><button class="btn quiet" data-xbox-go="${steps[Math.min(i+1,5)][0]}" ${i===0&&!understood?'disabled':''}>Next</button></nav>`;
  }
  function go(next) {
    if(next==='platform') {window.SGPlatformChoice.selectPlatform(null);return;}
    if(!steps.some(s=>s[0]===next)) return;
    if(next!=='connect'&&!understood) next='connect';
    step=next; message='';failure=null; bridge?.refresh();
    if(next==='edit'&&cloud().batch&&cloud().keys&&!cloud().editorActive&&!busy()) perform('editor');
  }
  function renderStatus(el) {
    const c=cloud();
    const text=c.connected?'Xbox cloud connected':c.identity?'Confirm your Xbox account':'Xbox cloud saves';
    const html=`<span class="pill"><span class="dot ${c.connected?'ok':'wait'}"></span>${text}</span>${c.identity?`<span class="pill" data-no-i18n>${esc(c.identity.gamertag)}</span>`:''}`;
    if(el.dataset.html!==html){el.innerHTML=html;el.dataset.html=html;}
  }
  function renderRoute(el) {
    const at=steps.findIndex(s=>s[0]===step);
    const html=steps.map(([id,name],i)=>`<li><button class="step ${step===id?'current':i<at?'done':''}" data-xbox-go="${id}" aria-current="${step===id?'step':'false'}" ${id!=='connect'&&!understood?'disabled':''}><span class="n">${i+1}</span>${name}</button></li>`).join('');
    const ol=el.querySelector('ol');
    if(ol.dataset.html!==html){ol.innerHTML=html;ol.dataset.html=html;ol.style.setProperty('--count',6);}
  }
  const percent = s => s.percent==null ? '' : esc(s.percent)+'%';
  // a story slot as the game numbers it (SARC0000 is Manual save 1, SARC0015 the Autosave); '' for any other name
  const slotName = slot => slot==='SARC0015' ? 'Autosave' : /^SARC[0-9]{4}$/.test(slot||'') ? 'Manual save '+(Number(slot.slice(4))+1) : '';
  // an ISO 8601 time as "6 Dec 2026, 07:27" in the page's language and this computer's time zone ('' when unknown)
  function when(iso) {
    const d=new Date(typeof iso==='string'?iso:NaN);
    if(isNaN(d))return '';
    try{return new Intl.DateTimeFormat(document.documentElement.lang||undefined,{dateStyle:'medium',timeStyle:'short'}).format(d);}
    catch{return d.toISOString().slice(0,16).replace('T',' ');}
  }
  // a labelled line of a save card: the label is translated, the value (a time, a name) is not
  const fact = (label, value) => value ? `<small class="sgxb-fact"><span>${label}</span> <span data-no-i18n>${esc(value)}</span></small>` : '';
  // savedAt: the time the game wrote into the save's own header; cloudAt: when the console last stored it in the cloud
  function saveList() {
    return `<div class="sgxb-saves">${(cloud().saves||[]).map(s=>`<div class="save"><span class="t" data-no-i18n>${esc(s.title||s.slot)}</span><strong data-no-i18n>${percent(s)}</strong>${slotName(s.slot)?`<small>${slotName(s.slot)}</small>`:`<small data-no-i18n>${esc(s.slot)}</small>`}${fact('Saved in the game:',when(s.savedAt))}${fact('Stored in the Xbox cloud:',when(s.cloudAt))}${s.replaced?`<small class="sgxb-replaced">Put here from this computer. It replaces the old save in this slot when you choose Send to Xbox.</small>${fact('From:',s.replaced.from)}`:''}</div>`).join('')}</div>`;
  }
  // Restore an older save (1.58.0): every download of this account kept on this PC, and the backup of the cloud each
  // send or restore made first, newest first. A save goes by its own name (the editor's name and note) or its mission,
  // with its slot, completion and the time the game saved it; the folder and the cloud's container names are only
  // under Show details. Ticked saves of one backup go back on the Xbox (putBack), in place of the saves in their slots.
  const KEPT_KIND = {download: 'Download of your cloud saves', 'before-send': 'Backup made before a send', 'before-restore': 'Backup made before a restore'};
  function keptSave(b, s) {
    const slot=slotName(s.slot), on=(ticked[b.id]||[]).includes(s.container);
    return `<li><label class="sgxb-kept-save"><input type="checkbox" data-xbox-kept="${esc(b.id)}" value="${esc(s.container)}" ${on?'checked':''} ${busy()?'disabled':''}>
      <span class="sgxb-kept-text"><span class="t" data-no-i18n>${esc(s.title||'')}</span>${s.note?.name?`<span class="sn-name" data-no-i18n>${esc(s.note.name)}</span>`:''}
      <span class="sgxb-kept-line">${slot?`<small class="sgxb-kept-slot">${slot}</small>`:''} <strong data-no-i18n>${percent(s)}</strong></span>
      ${fact('Saved in the game:',when(s.savedAt))}${s.note?.note?`<span class="sn-note" data-no-i18n>${esc(s.note.note)}</span>`:''}</span></label></li>`;
  }
  function keptItem(b) {
    const c=cloud(), picked=(ticked[b.id]||[]).filter(n=>b.saves.some(s=>s.container===n));
    const tags=[b.newest&&'<span class="dl-tag now">Newest</span>', b.open&&'<span class="dl-tag">Open now</span>',
      b.sent&&`<span class="dl-tag sent">${b.restore?'Read back after a restore':'Read back after a send'}</span>`].filter(Boolean).join('');
    const details=[b.folder,...b.saves.map(s=>`${s.slot}: ${s.container}`)].filter(Boolean).join('\n');
    return `<li class="sgxb-kept-item" data-kept-id="${esc(b.id)}"><div class="sgxb-kept-head"><strong class="sgxb-kept-when" data-no-i18n>${esc(when(b.createdAt)||b.id)}</strong> <span>${KEPT_KIND[b.kind]||KEPT_KIND.download}</span> <span class="dl-tags">${tags}</span></div>
      ${b.saves.length?`<ul class="sgxb-kept-saves">${b.saves.map(s=>keptSave(b,s)).join('')}</ul>
      <div class="row">${`<button type="button" class="btn" data-xbox-action="put-back" data-kept-id="${esc(b.id)}" ${busy()||!c.connected||!picked.length?'disabled':''}>${ic('restore')}Put the ticked saves back on Xbox</button>`}</div>`
      :'<p class="note">No story save Save Garage can read is in this one.</p>'}
      <details class="log"><summary>Show details</summary><pre tabindex="0" data-no-i18n>${esc(details)}</pre></details></li>`;
  }
  function keptPanel() {
    const c=cloud(), list=kept.list||[];
    const body = kept.state==='error' ? problemHtml(kept.fail||{code:'xbox_cloud_failed'},3)
      : kept.state!=='ready' ? `<p class="sgxb-status" role="status">${ic('spinner')}Reading the backups on this PC…</p>`
      : !list.length ? `<p class="note">${c.connected?'No download of this account on this PC yet. Choose Download saves: every download stays here.':'No Xbox download on this PC yet.'}</p>`
      : `<ol class="sgxb-kept-list">${list.slice(0,keptMore?list.length:KEPT_SHOWN).map(keptItem).join('')}</ol>${list.length>KEPT_SHOWN&&!keptMore?`<button type="button" class="btn quiet" data-xbox-action="kept-more">Show older backups</button>`:''}`;
    return `<section class="panel sgxb-kept" id="sgxb-kept" aria-labelledby="sgxb-kept-h"><h2 id="sgxb-kept-h">Restore an older save</h2>
      <p>Every download stays on this PC, and so does the backup Save Garage makes of your cloud saves before each send. Tick the saves to put back, in place of the saves in the same slots on your Xbox. Newest first.</p>
      ${c.connected?'':`<p class="sgxb-status sgxb-hint">${ic('info')}To put a save back, sign in first: Check Xbox account, then Use this account (step 2).</p>`}
      ${body}${kept.others?'<p class="note">Downloads of your other Xbox accounts stay on this PC too: sign in with that account to see them.</p>':''}</section>`;
  }
  async function loadKept() {
    if(!bridge||kept.state==='loading')return;
    kept={...kept,state:'loading'};
    try{const out=await bridge.request('/api/xbox-cloud/backups',{});kept={state:'ready',list:out.backups||[],others:out.others||0};}
    catch(e){kept={state:'error',list:[],others:0,fail:fail(e)};}
    bridge.refresh();
    if(keptScroll){keptScroll=false;setTimeout(()=>document.getElementById?.('sgxb-kept')?.scrollIntoView?.({block:'start'}),0);}
  }
  // the list again when what it shows may have changed: another download open, a send or restore done, another account
  function keptCheck() {
    const c=cloud(), rev=JSON.stringify([c.batch,c.identity?.xuid,c.transfer?.id,c.transfer?.status,state.job?.status==='running']);
    if(rev!==keptRev&&!busy()){keptRev=rev;loadKept();}
  }
  function openKept() { keptScroll=true; keptRev=''; if(understood&&step!=='download')go('download'); else bridge?.refresh(); }
  async function putBack(id) {
    const c=cloud(), b=(kept.list||[]).find(x=>x.id===id);
    const names=(ticked[id]||[]).filter(n=>b?.saves.some(s=>s.container===n));
    if(!b||!names.length||busy()||!c.connected)return;
    const which=b.saves.filter(s=>names.includes(s.container)).map(s=>`${T(slotName(s.slot)||s.slot)}: ${s.note?.name||s.title||''}${s.percent==null?'':' ('+s.percent+'%)'}`).join('\n');
    if(!window.confirm(T('These saves go back on your Xbox, in place of the saves in the same slots there:')+'\n'+which+'\n\n'+T(UPLOAD_WARNING)+'\n\n'+T(PUTBACK_EXTRA)))return;
    message='';failure=null;step='send';lastAction='put-back';
    requestPending=true;bridge.refresh();
    try {
      const out=await bridge.request('/api/xbox-cloud/putback',{confirmed:true,backup:id,containers:names});
      await waitJob(out.job);
      ticked[id]=[];
    } catch(e){message=errors[e.code]||e.message;failure=fail(e);}
    finally{requestPending=false;keptRev='';bridge.refresh();}
  }
  function localPanel() {
    return `<div class="callout info">Edits stay on this computer until you choose Send to Xbox.</div>`;
  }
  function editorSend() {
    return `${uploadNotice()}<div class="sgxb-editor-send">${button('send-edits','Send to Xbox',busy())}</div>`;
  }
  // Open a save from this computer: someone else's save (or the player's own from another platform) into one of this
  // account's cloud slots. The engine moves it into the slot (platforms.fit_slot); Send to Xbox sends it.
  function placePanel() {
    const c=cloud(), saves=c.saves||[], off=busy()||place.busy;
    if(!place.container||!saves.some(s=>s.container===place.container))place.container=saves[0]?.container;
    const target=saves.find(s=>s.container===place.container);
    const info=place.info, ok=(info?.saves||[]).filter(x=>x.supported);
    if(info&&!ok.some(x=>x.id===place.save))place.save=ok[0]?.id;
    const chosen=ok.find(x=>x.id===place.save);
    const label=x=>[x.title||x.name||x.slot||x.path||'',x.slot||'',x.percent==null?'':x.percent+'%'].filter(Boolean).join(' · ');
    const found = place.busy ? `<p class="sgxb-status">${ic('spinner')}Reading the file…</p>`
      : place.error ? problemHtml(place.fail||{code:'xbox_cloud_failed',detail:place.error},3)
      : info ? `${fact('File:',info.fileName)}${ok.length>1?`<label for="xbox-place-save">Save to put on your Xbox</label><select id="xbox-place-save">${ok.map(x=>`<option value="${x.id}" ${x.id===place.save?'selected':''}>${esc(label(x))}</option>`).join('')}</select>`:chosen?fact('Save to put on your Xbox:',label(chosen)):''}` : '';
    return `<div class="panel sgxb-place"><h2>Open a save from this computer</h2>
      <p>Someone else’s save, or your own from another platform: a file, the folder holding Save Game Data and Save Game Header, or a zip.</p>
      <div class="row"><label class="btn file-btn">${ic('upload')}<span>Choose a file</span><input type="file" id="xbox-place-file" hidden ${off?'disabled':''}></label><label class="btn file-btn">${ic('upload')}<span>Choose a folder</span><input type="file" id="xbox-place-folder" webkitdirectory hidden ${off?'disabled':''}></label></div>
      ${found}
      ${chosen?`<label for="xbox-place-slot">Slot to replace</label><select id="xbox-place-slot">${saves.map(s=>`<option value="${esc(s.container)}" ${s.container===place.container?'selected':''}>${esc(s.title||s.slot)} · ${esc(s.slot)}${s.percent==null?'':' · '+percent(s)}</option>`).join('')}</select>
      ${target?`<div class="callout sgxb-replace"><p>${fact('This slot will be replaced:',`${target.title||target.slot} · ${target.slot}`)}${c.identity?fact('Xbox account:',c.identity.gamertag):''}</p><p>The save there is replaced when you choose Send to Xbox. Your download stays as it was, and Send to Xbox downloads a fresh backup first, so Restore backup can put the old save back.</p></div>`:''}
      <p>Only the slot’s name and number change, so the game accepts the save in this slot. The game data stays exactly as it is.</p>
      <p class="note">Xbox saves carry no account signature that Save Garage knows of: they are sealed with the game’s own key, which is the same for every player. If the game also checks inside the save who made it, that can’t be changed here. This is experimental, and tested on an Xbox by a player: a heavily edited PS5 save put in a slot here loaded fine on a stock Xbox, with its 100% story, body changes, outfits and the Vicki look (the look needed the save loaded again, as on a PS5). Keep a copy of your save.</p>
      <div class="row">${!c.keys?button('keys','Download the key file',busy())+keysPicker(busy()):''}${button('place','Put it in this slot',off||!c.keys||!target)}</div>`:''}
    </div>`;
  }
  // Step 1: what this is, before anything happens. Nothing is contacted until "Check Xbox account" on step 2.
  function intro() {
    return `<section class="title-card st3-head"><span class="step-chips st3-xwhere"><span class="st3-here">You are here:</span> <span class="chip">Step 1 of 6</span></span><h1>Xbox cloud saves</h1>
      <p class="sgxb-tags"><span class="risk caution"><svg aria-hidden="true"><use href="#i-sign-caution"/></svg>Experimental, tested by players, Windows only</span></p>
      <p>Sign in to the Xbox app on this Windows PC. Your console does not need to be connected to this computer.</p>
      <p>Close the game on Xbox and wait for cloud synchronisation before downloading or sending saves.</p>
      <details class="other-save adv st3-fold"><summary>${ic('chevron-down')}Who tested this</summary><div class="adv-body"><p class="note">Tested on Xbox by players: LotteWS on an Xbox Series X; NeoK182 on Windows x64, whose money edits and 1010 x Grotti Collab re-offer worked; jays8043, whose 1010 x Grotti Collab event worked through the send-back to Xbox; ViolenTech, whose heavily edited PS5 save (100% story, body changes, outfits, the Vicki look) loaded on a stock Xbox through Open a save from this computer; and other players who report that it works.</p></div></details></section>
      <div class="panel sgxb-about st3-ready">
        <h2 class="st3-ready-h">Before you start</h2>
        <ul>
          <li>Save Garage uses the Xbox app’s own sign-in on this PC to read and replace GTA VI’s cloud saves. Microsoft doesn’t offer this to other apps, so it may stop working at any time.</li>
          <li>Only Microsoft is contacted: Save Garage reads your gamertag, finds GTA VI in your game history, and downloads or replaces GTA VI’s cloud saves. No password, token or other game’s saves are read or kept.</li>
          <li>Sending replaces your GTA VI cloud saves. Save Garage downloads a fresh backup of them first, and Restore backup puts them back.</li>
          <li>Known not to work on Xbox yet: 9,999 sticky bombs, and storing a police vehicle.</li>
        </ul>
        <label class="sgxb-ack"><input type="checkbox" data-xbox-ack ${understood?'checked':''}> I understand this is experimental, and I have a copy of my save</label>
        <div class="row">${button('app','Open Xbox app')}${button('next','Continue',!understood)}</div>
      </div>`;
  }
  // Why Send to Xbox has nothing to send, in plain words, or '' when it has (1.53.0; Discord, 6 Dec 2026: "FAIL
  // xbox_no_changes", and how to fix it). pending: the saves the engine would write; drafts not saved yet go first
  function nothingToSend() {
    const c=cloud();
    if(!c.batch)return 'Download Xbox saves first (step 3), then edit them.';
    if(c.pending||(c.editorActive&&bridge?.hasDrafts?.()))return '';
    return errors[c.sent?'xbox_sent_already':'xbox_no_changes'];
  }
  function sendPage() {
    const c=cloud(), t=c.transfer, job=state.job||{};
    const sending = busy() && (requestPending || /^xbox-(upload|restore|putback)$/.test(job.kind||''));
    // 1.57.0: another device holds the cloud's lock, and the send waits to ask again (job.wait: the seconds left)
    const lockWait = sending && job.stage==='xbox_lock_wait' && t?.lockWait;
    const status = lockWait ? `<div class="sgxb-status" role="status">${ic('spinner')}<p>Another device is using this save. Save Garage asks again in ${esc(job.wait ?? 0)} s (try ${esc(t.lockWait.try)} of ${esc(t.lockWait.tries)}).</p><p>Close GTA VI on your Xbox and on any PC now, and the send goes on by itself.</p>${button('stop-wait','Stop waiting')}</div>`
      : sending ? `<p class="sgxb-status">${ic('spinner')}Sending to Xbox…</p>`
      : t?.status==='verified' ? `<p class="sgxb-status sgxb-status--done">${ic('check-circle')}${t.putBack?'Put back and checked: the cloud has the saves you chose. Start GTA VI on the Xbox to load them.':t.restore?'Restored and checked: the cloud has your saves from before the send.':'Sent and checked: the cloud has your edited saves. Start GTA VI on the Xbox to load them.'}</p>${t.putBack||t.restore?'':`<p class="sgxb-pct-note">${esc(PCT_NOTE)}</p>`}`
      : t?.status==='error' || message ? `${problemHtml()||problemHtml({code:'xbox_cloud_failed'})}${c.canRestore?'<p>If anything was written, Restore backup puts back the saves from before this send.</p>':''}`
      : `<p class="sgxb-status">Nothing sent yet.</p>`;
    // TODO(pb-): use the shared problem card (pb- classes) once it lands; this hint line is the stopgap
    const why = sending||message ? '' : nothingToSend();
    const hint = why ? `<p class="sgxb-status sgxb-hint" role="status">${ic('info')}${esc(why)}</p>` : '';
    return `<section class="title-card st3-head"><span class="step-chips st3-xwhere"><span class="st3-here">You are here:</span> <span class="chip">Step 6 of 6</span></span><h1>Send back to Xbox</h1>
      <p>Save Garage checks that the cloud saves haven’t changed since your download, keeps a fresh backup, replaces only the saves you edited, then reads them back to check them.</p></section>
      ${uploadNotice()}
      <div class="panel sgxb-send">${status}${hint}
        <div class="row">${t?.status==='verified'&&!t.restore&&!c.pending?'':button('upload','Send to Xbox',busy()||!!why)}${c.canRestore?button('restore','Restore backup',busy()):''}${button('kept-open','Restore an older save',busy())}<button type="button" class="btn quiet" data-xbox-go="platform">Choose your console</button></div>
      </div>`;
  }
  function pageBody() {
    const c=cloud(), disabled=busy();
    if(step==='connect')return intro();
    if(step==='signin')return `<section class="title-card st3-head"><span class="step-chips st3-xwhere"><span class="st3-here">You are here:</span> <span class="chip">Step 2 of 6</span></span><h1>Sign in to Xbox</h1><p>Open the Xbox app to choose or change your account, then check the account here.</p><div class="row">${button('app','Open Xbox app')}${button('signin','Check Xbox account',disabled)}</div>${c.identity?`<div class="panel"><h2>Confirm your Xbox account</h2><p data-no-i18n>${esc(c.identity.gamertag)} · ${esc(c.identity.xuid)}</p><label for="xbox-title">Game</label><select id="xbox-title">${(c.games||[]).map(g=>`<option value="${esc(g.id)}">${esc(g.name)}</option>`).join('')}</select><div class="row">${button('confirm','Use this account',disabled||!c.games?.length)}</div>${!c.games?.length?`<p>${errors.xbox_game_missing}</p>`:c.games[0].inHistory===false?'<p class="note">Save Garage didn’t find GTA VI in this account’s Xbox game history. If your Xbox privacy settings hide your game history or achievements, it can’t be seen there. When you choose Use this account, Save Garage looks for its GTA VI cloud saves anyway.</p>':''}</div>`:''}</section>`;
    if(step==='download')return `<section class="title-card st3-head"><span class="step-chips st3-xwhere"><span class="st3-here">You are here:</span> <span class="chip">Step 3 of 6</span></span><h1>Download Xbox saves</h1><p>Download a complete backup of this account’s GTA VI cloud saves.</p><div class="row">${button('download','Download saves',disabled||!c.connected)}</div></section><div class="sgxb-download-content"><button type="button" class="btn" data-xbox-action="folder" ${c.batch?'':'disabled'}>${ic('data')}Open download directory</button><div class="sgxb-timestamp" data-no-i18n>${esc(c.batch||'')}</div><p>${!c.batch?(c.otherDownloads?'No download of this account yet. Downloads of your other Xbox accounts stay on this PC: sign in with that account to see its last one.':'No download yet'):c.restored?'Last download, kept on this computer. Download saves again before you send if you played since.':'Download complete'}</p></div>${saveList()}${keptPanel()}`;
    if(step==='operations')return `<section class="title-card st3-head"><span class="step-chips st3-xwhere"><span class="st3-here">You are here:</span> <span class="chip">Step 4 of 6</span></span><h1>Operations</h1><p>The original download is kept intact. Prepared files belong in its editable folder.</p><div class="row">${button('backup','Save timestamped backup',disabled||!c.batch)}${button('folder','Open download directory',!c.batch)}${button('backup-folder','Open backup directory',!c.backupFolder)}${button('kept-open','Restore an older save')}</div><p class="sgxb-path" data-no-i18n>${esc(c.backupFolder||c.folder||'')}</p><div class="row">${button('editor',c.keys?'Open editor':'Download format keys and open editor',disabled||!c.saves?.length)}${keysPicker(disabled)}</div></section>${saveList()}`;
    if(step==='edit')return `<section class="title-card st3-head"><span class="step-chips st3-xwhere"><span class="st3-here">You are here:</span> <span class="chip">Step 5 of 6</span></span><h1>Edit</h1><p>${c.batch?'Open the downloaded story saves in the editor.':'Download Xbox saves first.'}</p><div class="row">${button('editor',c.keys?'Open editor':'Download format keys and open editor',disabled||!c.saves?.length)}${keysPicker(disabled)}</div></section>`;
    return sendPage();
  }
  function update(st) {
    state=st;
    const c=cloud();
    revision=JSON.stringify([c,st.job?.id,st.job?.status,st.job?.stage,st.job?.stage==='xbox_lock_wait'?st.job?.wait:null,requestPending,message,understood]);
    if(!active()&&st.xboxCloudSession&&st.job?.status!=='running'&&!leaving){
      leaving=true;
      bridge?.request('/api/xbox-cloud/leave',{}).finally(()=>{leaving=false;});
    }
  }
  // under an Xbox error: what the job wrote (its error detail and log), behind a Show details button, so a report can
  // say what went wrong (Discord, 1.51.0: "Where is the error 'show details' here?")
  function errorDetails() {
    const j=state.job;
    if(!j?.kind?.startsWith('xbox-')||j.status!=='error')return '';
    const lines=[j.error?.detail,...(j.log||[]).map(l=>l.m)].filter(Boolean);
    return lines.length?`<details class="log"><summary>Show details</summary><pre tabindex="0" data-no-i18n>${esc(lines.join('\n'))}</pre></details>`:'';
  }
  // 1.53.0: an error is the page's problem card (window.SGProblem, ui/app.js): what went wrong, why, how to fix it, and
  // Show details with Copy details; this flow's own words for a code are its Why
  const fail = e => ({code: e?.code || 'xbox_cloud_failed', detail: e?.detail || (e?.code ? '' : e?.message || ''), log: e?.log || []});
  function problemHtml(err, level=2) {
    const j=state.job, P=window.SGProblem;
    let jobErr = j?.kind?.startsWith('xbox-')&&j.status==='error' ? {code:j.error?.code||'xbox_cloud_failed',detail:j.error?.detail,log:j.log||[]} : null;
    // an editor job that stopped at the key file is over once the key file is set up (Load the file myself, 1.57.0)
    if(jobErr&&cloud().keys&&j.kind==='xbox-editor'&&KEY_FETCH_CODE(jobErr.code))jobErr=null;
    let e = err || failure || jobErr || (message && step==='send' ? {code:'xbox_cloud_failed',detail:message} : null);
    if(!e)return '';
    // a key file that didn't come (any error: GitHub's answer, a blocked revocation check, a proxy, a wrong file): the
    // card says so, then the way round it, Load the file myself (GitHub #209, #285)
    const keys = !err&&keysFailed(e) ? bridge?.keysManual?.(busy()) || '' : '';
    // the account these are about, by its gamertag, on the card (1.57.0, fxtment, 1gorixxx)
    if(ACCOUNT_CODES.includes(e.code)&&cloud().identity?.gamertag)e={...e,account:cloud().identity.gamertag};
    // Try again: what failed, again (the action that set failure, else the failed job's kind); never for a place error
    const act = err ? null : failure ? lastAction : jobErr ? j.kind.slice(5) : null;
    const retry = RETRYABLE.includes(act) ? [act, 'Try again'] : null;
    if(!P)return `<p class="sgxb-status sgxb-status--error" role="alert">${ic('danger')}${esc(errors[e.code]||message||errors.xbox_cloud_failed)}</p>${errorDetails()}${keys}`;
    // os: the engine's (the Xbox flow runs only on Windows: cloud().supported), for the steps only Windows has (#264)
    return P.card(e,{level,ctx:{kind:'xbox',retry,os:cloud().supported?'win':'',errText:c=>errors[c]||bridge?.errText?.(c)||(c==='xbox_cloud_failed'&&message)||errors.xbox_cloud_failed}})+keys;
  }
  // whether what failed was the key file: an action that downloaded it (failure.keys, set in perform and loadKeys), a
  // key file code, or an editor job whose key download Windows stopped, while the key file still isn't set up
  function keysFailed(e) {
    if(cloud().keys)return false;
    if(/^xbox_keys_/.test(e.code||''))return true;
    if(failure)return failure.keys===true;
    return state.job?.kind==='xbox-editor'&&KEY_FETCH_CODE(e.code);
  }
  function errorText() {
    if(message)return message;
    const j=state.job;
    if(j?.kind?.startsWith('xbox-')&&j.status==='error')return errors[j.error?.code]||errors.xbox_cloud_failed;
    return '';
  }
  function renderInto(main) {
    if(step==='download')keptCheck();
    const key=[step,revision,understood,requestPending,message,JSON.stringify(place),JSON.stringify([kept,ticked,keptMore])].join('|');
    if(main.dataset.xboxKey!==key || !main.querySelector('[data-sgxb-screen]')) {
      main.dataset.xboxKey=key;
      const problem = step==='send'||step==='connect' ? '' : problemHtml();
      const note = step==='send'||step==='connect' ? '' : problem || `<p class="sgxb-message" role="status">${esc(errorText()||(busy()?'Working…':''))}</p>`;
      main.innerHTML=`<div class="sgxb-page" data-sgxb-screen="${step}">${navMarkup()}${pageBody()}${step==='operations'&&cloud().batch?placePanel():''}${note}</div>`;
    }
  }
  async function perform(action, data) {
    // Stop waiting for the cloud's lock (1.57.0): the send's job is running, so this is the one action taken then
    if(action==='stop-wait'){await bridge.request('/api/cancel',{}).catch(()=>{});return;}
    if(requestPending)return;
    if(action==='place'){await placeSave();return;}
    if(action==='next'){if(understood)go('signin');return;}
    if(['upload','send-edits'].includes(action)){await send(false);return;}
    if(action==='restore'){await send(true);return;}
    if(action==='kept-open'){openKept();return;}
    if(action==='kept-more'){keptMore=true;bridge.refresh();return;}
    if(action==='put-back'){await putBack(data?.keptId);return;}
    // the key file is downloaded by Download the key file, and by Download format keys and open editor when it is missing
    const fetchesKeys = action==='keys' || (action==='editor'&&!cloud().keys);
    requestPending=true;message='';failure=null;lastAction=action;bridge.refresh();
    try {
      if(action==='keys'){await bridge.request('/api/xbox/keys',{fetch:true});return;}
      let body={};
      if(action==='confirm')body.titleId=document.querySelector('#xbox-title')?.value||cloud().games?.[0]?.id;
      if(action==='editor')body.fetchKeys=true; // the button names the key file download
      if(action==='folder')body.which='download';
      if(action==='backup-folder'){action='folder';body.which='backup';}
      const out=await bridge.request('/api/xbox-cloud/'+action,body);
      if(out.job) {
        const origin=step;
        await waitJob(out.job);
        if(action==='confirm'&&step===origin)go('download');
        if(action==='editor'&&step===origin)go('edit');
      }
    } catch(e){message=errors[e.code]||e.message||errors.xbox_cloud_failed;failure={...fail(e),keys:fetchesKeys};}
    finally{requestPending=false;bridge.refresh();}
  }
  // Load the file myself (1.57.0, GitHub #209, #285): the key file the player saved from the browser, sent as the
  // fold-out below the file picker sends it (bridge.loadKeys, ui/app.js keysSend). On the Edit step the editor opens
  // next, as it does when the step is reached with the key file set up
  async function loadKeys(file) {
    if(busy()||!bridge?.loadKeys)return;
    requestPending=true;message='';failure=null;lastAction='keys';bridge.refresh();
    let ok=false;
    try {
      await bridge.loadKeys(file);
      message=step==='send'?'':'Key file ready';ok=true;   // on Send back a message is that step's error
      update(await bridge.request('/api/state').catch(()=>state));   // cloud.keys now, not at the next poll
    } catch(e){message=errText(e);failure={...fail(e),keys:true};}
    finally{requestPending=false;bridge.refresh();}
    if(ok&&step==='edit'&&cloud().batch&&cloud().keys&&!cloud().editorActive&&!busy())perform('editor');
  }
  // a file, or a folder made into one zip as the PS5 flow does (bridge.zipFolder): kept and read by /api/platform/inspect
  async function placeOpen(blob, name) {
    if(busy()||place.busy)return;
    place={container:place.container,busy:true};message='';failure=null;bridge.refresh();
    try {
      if(!blob||!blob.size)throw Object.assign(new Error(''),{code:'platform_no_saves'});
      const info=await bridge.request('/api/platform/inspect?'+new URLSearchParams({name}),blob);
      if(!info.supported)throw Object.assign(new Error(''),{code:info.why||'platform_no_saves'});
      place={container:place.container,info};
    } catch(e){place={container:place.container,error:errText(e),fail:fail(e)};}
    bridge.refresh();
  }
  async function placeFolder(files) {
    if(busy()||place.busy||!files?.length)return;
    place={container:place.container,busy:true};bridge.refresh();
    const got=await bridge.zipFolder([...files]);
    place={container:place.container};
    if(got.error){place.error=errText({code:got.error});place.fail={code:got.error};bridge.refresh();return;}
    placeOpen(got.zip,got.name);
  }
  async function placeSave() {
    const c=cloud(), target=(c.saves||[]).find(s=>s.container===place.container);
    if(!place.info||place.save==null||!target||busy())return;
    if(!window.confirm(T('This slot will be replaced:')+' '+(target.title||target.slot)+' · '+target.slot+'\n\n'+T('The save there is replaced when you choose Send to Xbox. Your download stays as it was, and Send to Xbox downloads a fresh backup first, so Restore backup can put the old save back.')))return;
    requestPending=true;message='';failure=null;bridge.refresh();
    try {
      const out=await bridge.request('/api/xbox-cloud/place',{upload:place.info.id,save:place.save,container:target.container});
      await waitJob(out.job);
      place={container:place.container};message='The save is in the slot. Choose Send to Xbox to put it on your Xbox.';
    } catch(e){message=errText(e);failure=fail(e);}
    finally{requestPending=false;bridge.refresh();}
  }
  // a code's text: the Xbox flow's own, else the page's (bridge.errText: the platform and file errors of Open a save)
  const errText = e => errors[e?.code] || bridge?.errText?.(e?.code) || e?.message || errors.xbox_cloud_failed;
  async function waitJob(id) {
    while(true) {
      await new Promise(r=>setTimeout(r,300));
      const st=await bridge.request('/api/state');update(st);
      if(st.job.id!==id)throw new Error('The operation changed. Check its result before retrying.');
      if(st.job.status==='running')continue;
      if(st.job.status!=='done'){const e=new Error(errors[st.job.error?.code]||errors.xbox_cloud_failed);e.code=st.job.error?.code;e.detail=st.job.error?.detail;e.log=st.job.log;throw e;}
      return;
    }
  }
  async function send(restore) {
    if(busy())return;
    // nothing to send: said on the Send back step, next to the button, before the warning about closing the game
    if(!restore&&nothingToSend()){message='';step='send';bridge.refresh();return;}
    if(!window.confirm(T(UPLOAD_WARNING)+'\n\n'+T(CONFIRM_EXTRA)))return;
    message='';failure=null;step='send';lastAction=restore?'restore':'upload';
    requestPending=true;bridge.refresh();
    try {
      if(!restore&&cloud().editorActive)await bridge.save();
      const out=await bridge.request('/api/xbox-cloud/'+(restore?'restore':'upload'),{confirmed:true});
      await waitJob(out.job);
    } catch(e){message=errors[e.code]||e.message;failure=fail(e);}
    finally{requestPending=false;bridge.refresh();}
  }
  const errors={
    xbox_windows_required:'Xbox cloud saves need Windows and the Xbox app.',
    xbox_game_missing:'Save Garage hasn’t checked an Xbox account for GTA VI yet. Choose Check Xbox account, then Use this account.',
    xbox_game_not_played:'GTA VI isn’t in this Xbox account’s game history, and its cloud has no GTA VI saves. Check that the Xbox app is signed in to the account you play GTA VI on, then choose Check Xbox account again. Downloads you already made stay on this PC.',
    xbox_not_connected:'Confirm your Xbox account first.',
    xbox_no_download:'Download Xbox saves first.',
    xbox_no_story_saves:'No editable GTA VI story saves were found in this download.',
    xbox_save_file_missing:'One of this download’s save files is missing from your computer, so that save couldn’t be opened. Nothing was sent, and no save was changed. Download your Xbox saves again, then try again. If it keeps happening, check whether your antivirus is removing files from the download.',
    xbox_keys_missing:'Download the format keys before opening or sending a story save.',
    xbox_only_story_saves:'Only recognised GTA VI story saves can be sent from this editor.',
    xbox_slot_mismatch:'A save in the editable folder belongs to another slot. Use Open a save from this computer instead: it makes the save fit the slot you choose.',
    xbox_no_such_slot:'That slot isn’t in this download any more. Download Xbox saves again.',
    xbox_no_such_save:'Choose a save from the file first.',
    xbox_no_restore:'There is no verified pre-upload backup to restore.',
    xbox_no_such_backup:'That backup isn’t on this PC any more. Its list is read again now: choose the saves again.',
    xbox_backup_other_account:'That backup is of another Xbox account. Sign in with that account to put its saves back.',
    xbox_readback_failed:'Cloud readback verification failed.',
    xbox_no_changes:'Nothing to send yet: you haven’t changed anything in this download. Open the editor, make your edits, choose Save edits to this save, then Send to Xbox.',
    xbox_sent_already:'Nothing new to send: your Xbox has these edits already. Start GTA VI on the Xbox to load them, or make more edits first.',
    xbox_confirm_needed:'Confirm the send first.',
    xbox_cloud_failed:'The Xbox cloud step failed. Check that the Xbox app is signed in, close and reopen Save Garage, then try again. If it fails again, restart the PC. Show details says what went wrong.',
    xbox_folder_failed:'The backup directory could not be selected.',
    xbox_open_folder_failed:'Save Garage couldn’t open the download folder. Download your Xbox saves again, then try again.',
    xbox_app_not_found:'Windows couldn’t find the Xbox app for your Windows account. Install or update the Xbox app and Gaming Services from the Microsoft Store, restart the PC, open the Xbox app once and sign in, then try again.',
    xbox_app_missing:'The Xbox app isn’t installed for your Windows account. Install it from the Microsoft Store, open it once and sign in, then try again.',
    xbox_helper_failed:'The Xbox app is installed, but Save Garage’s helper couldn’t start inside it. Security software or a Windows policy most likely blocked it. Allow Save Garage in your antivirus or security app, or start Save Garage once with Run as administrator, then try again.',
    xbox_gaming_services:'The Xbox app’s sign-in parts are missing or out of date. Update the Xbox app and Gaming Services in the Microsoft Store, restart the PC, then try again.',
    xbox_signed_out:'No account is signed in to the Xbox app. Open the Xbox app, sign in with the account that plays GTA VI, then try again.',
    xbox_account_changed:'The Xbox app is now signed in to a different account. Go back to Sign in and start again.',
    xbox_broker_timeout:'The Xbox app didn’t answer in time. Open the Xbox app, check that you’re signed in, then try again.',
    xbox_broker_failed:'The Xbox app couldn’t sign you in for Save Garage. Open the Xbox app, sign out and back in, then try again.',
    xbox_profile_check_failed:'The Xbox app is signed in, but Xbox Live didn’t accept its sign-in for Save Garage. Open the Xbox app, sign out, sign back in with the account that plays GTA VI, check that Windows sets the time automatically, restart the PC, then try again. If it still fails, Xbox Live may be having problems: wait an hour, then try again.',
    xbox_broker_closed:'The link to the Xbox app on this PC kept stopping, even when Save Garage started it again. Open the Xbox app, check that you’re signed in, then try again.',
    xbox_signin_expired:'The Xbox app’s sign-in ran out, and it didn’t give a new one when Save Garage asked. Open the Xbox app, sign out and back in, then try again.',
    xbox_cloud_denied:'Xbox cloud storage refused this account. Check that it’s the account that owns and plays GTA VI, then sign in again.',
    xbox_cloud_not_found:'Xbox cloud storage has no GTA VI saves for this account yet. On your Xbox, start GTA VI while online and save once, go to Home and wait a minute, then choose Check Xbox account again. Downloads you already made stay on this PC.',
    xbox_cloud_changed:'The cloud save changed after you downloaded it. Download it again, redo your edits, then send.',
    xbox_save_not_in_cloud:'This save isn’t in your Xbox cloud any more: it may have been deleted on the Xbox, or this download is older than your saves there. Nothing was sent, and no save was changed. Download your Xbox saves again, make your edits on the new download, then send.',
    xbox_save_ambiguous:'Xbox cloud storage lists this save more than once, so Save Garage can’t tell which one your Xbox uses. Nothing was sent, and no save was changed. Close GTA VI on your Xbox, wait a few minutes, download your Xbox saves again, then send.',
    xbox_service_busy:'Xbox cloud storage is busy or down right now. Wait a few minutes, then try again.',
    xbox_network:'Save Garage couldn’t open a connection to Xbox cloud storage from this computer, even after trying again. Check that this computer is online, turn off a VPN or proxy, allow Save Garage in your firewall or antivirus, then try again.',
    xbox_connection_dropped:'The connection to Xbox cloud storage kept breaking off part way, even on a new connection each time. Wait a minute, then try again.',
    xbox_cloud_locked:'Another device is using this save right now. Close GTA VI on your Xbox (and any PC running it). If it stays locked, start GTA VI once on the Xbox and quit it properly, send to another slot, or wait 10 minutes, then send again.',
    xbox_cloud_timeout:'Xbox cloud storage didn’t answer in time. Wait a minute, use a cable or a stronger Wi-Fi signal if you can, then try again.',
    xbox_windows_arm:'The Xbox app’s sign-in didn’t start for Save Garage on this Windows on ARM PC. Install the latest Windows updates, update the Xbox app and Gaming Services in the Microsoft Store, restart the PC, then try again. If it still fails, use a PC with an Intel or AMD processor.'
  };
  document.addEventListener('click', e=>{
    if(!active())return;
    const nav=e.target.closest('[data-xbox-go], [data-act="go"]');
    const target=nav&&(nav.dataset.xboxGo||nav.dataset.view);
    if(nav&&!nav.disabled&&(target==='platform'||steps.some(s=>s[0]===target))){e.preventDefault();e.stopImmediatePropagation();go(target);return;}
    const b=e.target.closest('[data-xbox-action]');
    if(b&&!b.disabled){e.preventDefault();e.stopImmediatePropagation();perform(b.dataset.xboxAction,b.dataset);}
  },true);
  document.addEventListener('change',e=>{
    if(!active())return;
    if(e.target.id==='xbox-place-file'){const f=e.target.files?.[0];if(f)placeOpen(f,f.name);}
    if(e.target.id==='xbox-place-folder')placeFolder(e.target.files);
    if(e.target.id==='xbox-place-save'){place.save=Number(e.target.value);bridge?.refresh();}
    if(e.target.id==='xbox-place-slot'){place.container=e.target.value;bridge?.refresh();}
    if(e.target.matches?.('[data-xbox-ack]')){understood=e.target.checked;bridge?.refresh();return;}
    if(e.target.matches?.('[data-xbox-kept]')){const id=e.target.dataset?.xboxKept, on=new Set(ticked[id]||[]);e.target.checked?on.add(e.target.value):on.delete(e.target.value);ticked[id]=[...on];bridge?.refresh();return;}
    if(e.target.matches?.('[data-xbox-keys-file]')){const f=e.target.files?.[0];e.target.value='';if(f)loadKeys(f);}
  });
  window.SGXboxFlow=Object.freeze({steps,errors,bind:b=>{bridge=b;},update,go,getStep:()=>step,renderInto,
    renderStatus,renderRoute,uploadNotice,uploadWarning:UPLOAD_WARNING,editorNav:navMarkup,editorSend,localPanel,openKept});
})(window,document);
