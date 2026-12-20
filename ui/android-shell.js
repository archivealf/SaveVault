// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// Save Garage for Android: the page runs in the app's WebView, which can't save a file the page offers (a link with a
// download attribute, often to a blob: URL). With the app's bridge (window.SaveGarageAndroid) such a link's file goes
// to the app, which saves it in Downloads. Without the bridge (every computer) this does nothing.
(function () {
  'use strict';
  const bridge = window.SaveGarageAndroid;
  if (!bridge || window.__sgAndroidShell) return;
  window.__sgAndroidShell = true;
  document.documentElement.classList.add('sg-android');
  const blobs = new Map();                      // blob: URL -> the Blob it was made from
  const make = URL.createObjectURL.bind(URL);
  URL.createObjectURL = function (obj) {
    const url = make(obj);
    if (obj instanceof Blob) blobs.set(url, obj);
    return url;
  };
  const forget = URL.revokeObjectURL.bind(URL);
  URL.revokeObjectURL = function (url) { blobs.delete(url); forget(url); };

  function sendBlob(blob, name) {
    const reader = new FileReader();
    reader.onload = () => bridge.saveBase64(name, blob.type || 'application/octet-stream', String(reader.result).split(',')[1] || '');
    reader.onerror = () => bridge.saveFailed(name);
    reader.readAsDataURL(blob);
  }

  function take(a) {
    const href = a.href || '', name = a.getAttribute('download') || href.split('/').pop().split('?')[0] || 'download';
    if (href.startsWith('blob:') || href.startsWith('data:')) {
      const known = blobs.get(href);
      if (known) sendBlob(known, name);
      else fetch(href).then(r => r.blob()).then(b => sendBlob(b, name), () => bridge.saveFailed(name));
      return true;
    }
    if (href.startsWith(location.origin + '/')) { bridge.download(href, name); return true; }
    return false;
  }

  document.addEventListener('click', e => {
    const a = e.target && e.target.closest ? e.target.closest('a[download]') : null;
    if (a && take(a)) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (this.hasAttribute('download') && take(this)) return;
    return click.call(this);
  };
})();
