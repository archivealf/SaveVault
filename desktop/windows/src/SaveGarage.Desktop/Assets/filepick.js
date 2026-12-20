// Save Garage for Windows: the page's file and folder choosers open the app's own Windows dialog (WebHost.cs, FilePick.cs).
// WebView2's built-in chooser opens nothing at all in some setups: Save Garage started with Run as administrator, which
// the Xbox page suggests when the Xbox app's link keeps failing, is one (WebView2 doesn't support running elevated;
// Discord thread 1581627112396165261, 1.60.1). So the app shows the Open dialog itself and hands what was chosen to the
// page as file system handles; the page's own change handlers then run as after the built-in chooser.
// Only once the app has shown, when the page loads, that a file it hands over reads here ("hello"); until then, and
// whenever the app says it can't ("builtin"), the built-in chooser opens as before.
// Messages, page to app: open {id, folder, multiple, accept, title}, ready, notready {why}, broken {why}.
//           app to page: hello [a file handle], files {id} [file handles], folder {id} [a folder handle], cancel {id},
//                        builtin {id}.
(() => {
  const wv = window.chrome && window.chrome.webview;
  if (!wv || location.protocol !== 'http:' || location.hostname !== '127.0.0.1' || window.SGNativePick) return;
  let ready = false, seq = 0, bypass = null;
  const waiting = new Map();
  const post = m => { try { wv.postMessage(m); } catch (e) { /* the app is going away */ } };
  const why = e => String((e && (e.name ? e.name + ': ' : '') + (e.message || '')) || e).slice(0, 300);
  const isPicker = el => el instanceof HTMLInputElement && el.type === 'file';

  // what the button says ("Choose a folder"), as the dialog's title
  const title = input => {
    const label = input.labels && input.labels[0];
    return String((label ? label.textContent : input.title) || '').replace(/\s+/g, ' ').trim().slice(0, 120);
  };

  // the page may have drawn itself again while the dialog was open (the Xbox page does, on every refresh): the same
  // chooser, by its id or its data- attributes, in the page as it is now
  const current = input => {
    if (input.isConnected) return input;
    if (input.id) { const el = document.getElementById(input.id); return isPicker(el) ? el : null; }
    const data = [...input.attributes].filter(a => a.name.startsWith('data-'));
    if (!data.length) return null;
    const sel = 'input[type="file"]' + data.map(a => `[${a.name}="${CSS.escape(a.value)}"]`).join('');
    return document.querySelector(sel);
  };

  // the built-in chooser, for this one click (the click's user activation still holds for a few seconds)
  const builtin = input => {
    input = current(input);
    if (!input || input.disabled) return;
    bypass = input;
    try { input.click(); } finally { bypass = null; }
  };

  // the files of a chosen folder, as <input webkitdirectory> gives them: every file below it, each with
  // webkitRelativePath "<folder>/<sub folders>/<name>"
  async function walk(dir, prefix, out) {
    for await (const h of dir.values()) {
      const path = prefix + h.name;
      if (h.kind === 'directory') { await walk(h, path + '/', out); continue; }
      try {
        const f = await h.getFile();
        Object.defineProperty(f, 'webkitRelativePath', {value: path, configurable: true, enumerable: true});
        out.push(f);
      } catch (e) { /* a file Windows won't let anyone read (in use, say): left out */ }
    }
  }

  async function deliver(input, folder, handles) {
    const files = [];
    try {
      if (folder) await walk(handles[0], handles[0].name + '/', files);
      else for (const h of handles) if (h) files.push(await h.getFile());
    } catch (e) {
      post({sgPick: 'broken', why: why(e)});
      alert('Save Garage couldn’t read what you chose (' + why(e) + '). Choose it again.');
      return;
    }
    input = current(input);
    if (!input || input.disabled || (!files.length && !folder)) return;
    const dt = new DataTransfer();
    for (const f of files) dt.items.add(f);
    // the input's own list, as after the built-in chooser; where that loses the folder paths, the files as they are
    delete input.files;
    let set = false;
    try {
      input.files = dt.files;
      set = input.files.length === files.length && (!folder || !files.length || input.files[0].webkitRelativePath === files[0].webkitRelativePath);
    } catch (e) { /* set below */ }
    if (!set) Object.defineProperty(input, 'files', {configurable: true, get: () => files});
    input.dispatchEvent(new Event('input', {bubbles: true}));
    input.dispatchEvent(new Event('change', {bubbles: true}));
  }

  async function check(h) {
    try {
      const text = await (await h.getFile()).text();
      if (text.trim() !== 'Save Garage') throw new Error('read ' + JSON.stringify(text.slice(0, 20)));
      ready = true;
      post({sgPick: 'ready'});
    } catch (e) {
      ready = false;
      post({sgPick: 'notready', why: why(e)});
    }
  }

  // after the page's own click handlers (bubbling, on window): a click one of them cancelled stays cancelled, and the
  // chooser's own click (a label's, or a script's input.click()) is turned into the app's dialog
  window.addEventListener('click', e => {
    const input = e.target;
    if (!ready || !isPicker(input) || input.disabled || e.defaultPrevented || input === bypass) return;
    e.preventDefault();
    const id = ++seq;
    waiting.set(id, input);
    post({sgPick: 'open', id, folder: input.hasAttribute('webkitdirectory'), multiple: input.multiple,
          accept: input.accept || '', title: title(input)});
  });

  wv.addEventListener('message', e => {
    const m = e.data;
    if (!m || typeof m !== 'object' || typeof m.sgPick !== 'string') return;
    const objects = Array.from(e.additionalObjects || []);
    if (m.sgPick === 'hello') { if (objects[0]) check(objects[0]); return; }
    const input = waiting.get(m.id);
    if (!input) return;
    waiting.delete(m.id);
    if (m.sgPick === 'builtin') builtin(input);
    else if (m.sgPick === 'files' || m.sgPick === 'folder') deliver(input, m.sgPick === 'folder', objects);
    else if (m.sgPick === 'cancel') { const el = current(input); if (el) el.dispatchEvent(new Event('cancel', {bubbles: true})); }
  });

  window.SGNativePick = Object.freeze({get ready() { return ready; }});
})();
