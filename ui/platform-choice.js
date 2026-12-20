// Save Garage - platform choice for the experimental Xbox cloud transfer (pull request #120 by LotteWS). GNU GPL v3; see LICENSE.
// Shown only where the Xbox transfer can work (Windows: state.xboxCloud.supported), only on the Connect step, and only
// until a platform is chosen (kept in this browser). Everywhere else getPlatform() is 'playstation' and the PS5 flow
// is exactly as before. 1.60.1 (pcport-160, GitHub #394): app.js passes the screen a third way in, Open a save file from
// this computer (a PC port of the game, or a save from elsewhere), shown under the two consoles; it chooses no console.
// 1.61.0 (pairhints-161): a choice of Xbox kept in this browser where the Xbox transfer can't work (a Mac or Linux) is
// never used; wantedXbox() tells the Connect step, which then says Xbox saves need Save Garage on Windows.
(function (window, document) {
  'use strict';
  const KEY = 'save-garage-platform';
  const stored = () => { try { return window.localStorage.getItem(KEY); } catch { return null; } };
  let platform = ['xbox', 'playstation'].includes(stored()) ? stored() : null;
  let supported = false;
  let refresh = () => {};

  function platformChoiceHTML(other = '') {
    return `<div class="sgpm" data-sgpm-screen="platform">
      <section class="title-card st3-head"><span class="step-chips"><span class="chip"><span class="st3-here">You are here:</span> <span>Step 1</span></span></span><h1>Choose your console</h1>
        <p>Select a console to start a story save transfer. Xbox cloud transfer is experimental and requires Windows.</p></section>
      <div class="sgpm-platforms" role="group" aria-label="Choose your console">
        <button class="sgpm-choice" type="button" data-sgpm-choice="playstation">
          <img class="console-mark" src="art/playstation.svg" alt="" width="52" height="52">
          <span class="sgpm-name">PS5</span>
          <span class="sgpm-note">Pair with your PS5 over your home network.</span>
        </button>
        <button class="sgpm-choice" type="button" data-sgpm-choice="xbox">
          <img class="console-mark" src="art/xbox.svg" alt="" width="52" height="52">
          <span class="sgpm-name">Xbox Series X|S</span>
          <span class="risk caution"><svg aria-hidden="true"><use href="#i-sign-caution"/></svg>Experimental, tested by players, Windows only</span>
          <span class="sgpm-note">Through the Xbox app on this PC and your Xbox cloud saves.</span>
        </button>
      </div>${other}
    </div>`;
  }

  function selectPlatform(value) {
    if (![null, 'xbox', 'playstation'].includes(value)) throw new TypeError('Unknown platform');
    platform = value;
    try { value ? window.localStorage.setItem(KEY, value) : window.localStorage.removeItem(KEY); } catch { /* private window */ }
    document.dispatchEvent(new CustomEvent('sgpm:platform-selected', {detail: {platform: value}}));
    refresh();
  }

  document.addEventListener('click', event => {
    const button = event.target.closest?.('[data-sgpm-choice]');
    if (!button || button.disabled) return;
    event.preventDefault();
    selectPlatform(button.dataset.sgpmChoice === 'reset' ? null : button.dataset.sgpmChoice);
  });

  window.SGPlatformChoice = Object.freeze({
    // 'xbox' only on Windows, after the user chose it; otherwise 'playstation' (or null while the choice is open)
    getPlatform: () => !supported ? 'playstation' : platform,
    needsChoice: () => supported && !platform,
    wantedXbox: () => !supported && platform === 'xbox',      // Xbox chosen in this browser, where it can't work
    isSupported: () => supported,
    setSupported: value => { supported = value === true; },
    setRefresh: fn => { if (typeof fn !== 'function') throw new TypeError('refresh must be a function'); refresh = fn; },
    selectPlatform,
    platformChoiceHTML,
  });
})(window, document);
