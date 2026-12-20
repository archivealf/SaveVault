// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
'use strict';
// The clothes picker's search (the wardrobe editor, ui/app.js w3ePicker): forgiving, so "fishnets" finds "Fishnet
// Tights (Black)" and "Fishnet leggings" (1.52.0). A query matches a garment when every word of it matches one of the
// garment's texts (its name in the page's language and in English, its colour, its category), in any order:
//  - case and accents don't count ("Bérets" is "berets"), and neither does punctuation ("t-shirt" is "t shirt");
//  - plurals and simple stems match their word ("fishnets" fishnet, "trousers" trouser, "jeans" jean, "dresses" dress);
//  - a word may be the start of a word ("sneak" sneakers), or, from 3 letters, any part of one ("shirt" in "t-shirt",
//    "stiefel" in "Wanderstiefel"; Chinese, Japanese and Korean have no spaces, so any length there);
//  - a few English words people use for the same thing count as the same (trousers and pants, grey and gray).
// 1.53.0 (players typed "1 hole pink ski mask with a smile" and got nothing):
//  - more of those: numbers and their words (1, one, single), smile and smiley, pink and magenta, hoodie and hooded,
//    and phrases a garment's name may say another way (ski mask and balaclava, gas mask and respirator);
//  - small typos match a whole word (one letter wrong from 4 letters, two from 8, the first letter right);
//  - filler words ("with", "a", "the", "outfit") don't count;
//  - compile(query, {partial: true}) also lets through garments that match most of the words (at least half, from two
//    words on), ranked after every garment that matches them all: test() then answers 1000 and more for all the words
//    (2000 and more when the query's words are in the name as typed), and less than 1000 for a partial match.
// compile(query) gives {words, test(texts or prep(texts)), full(score)}: test answers a score, 0 for no match (3 a whole
// word, 2 the start of one, 1 a part of one or a near spelling, summed over the query's words), so better matches can
// come first. Runs in the page and in Node (tests/test_garment_search.py, tests/test_garment_queries.py).
(() => {
  const FOLD = {'ß': 'ss', 'æ': 'ae', 'œ': 'oe', 'ø': 'o', 'ł': 'l', 'đ': 'd', 'ð': 'd', 'þ': 'th', 'ı': 'i'};
  const CJK = /[぀-ヿ㐀-鿿가-힯豈-﫿]/;
  // the same thing in other words (English: the game writes American English, Save Garage's own names British)
  const SAME = [['trouser', 'pant', 'slack', 'jean'], ['sneaker', 'trainer'], ['sweater', 'jumper', 'pullover'], ['grey', 'gray'],
    ['colour', 'color'], ['glass', 'spec', 'shade', 'sunglass'], ['tee', 'tshirt', 't shirt'], ['hoodie', 'hoody', 'hooded'],
    ['vest', 'gilet', 'waistcoat'], ['jewellery', 'jewelry'], ['armour', 'armor'], ['beanie', 'toque'], ['purse', 'handbag'],
    ['underwear', 'undie', 'brief', 'boxer', 'knicker'], ['swimsuit', 'swimwear', 'bikini'], ['legging', 'tight'],
    ['smile', 'smiley', 'smiling', 'grin'], ['pink', 'rose', 'magenta', 'fuchsia'], ['covid', 'surgical'],
    ['furry', 'mascot'], ['goggle', 'goggles'], ['balaclava', 'skimask'], ['respirator', 'gasmask'], ['nude', 'naked'],
    ['1', 'one', 'single'], ['2', 'two', 'double'], ['3', 'three', 'triple'], ['4', 'four'], ['5', 'five'], ['6', 'six'],
    ['7', 'seven'], ['8', 'eight'], ['9', 'nine'], ['10', 'ten']];
  const ALT = new Map();
  for (const g of SAME) for (const w of g) ALT.set(w, g);
  // phrases a name may say another way: a garment whose texts hold one of them has the others' words too
  const PHRASES = [['ski mask', 'balaclava', 'skimask'], ['gas mask', 'respirator', 'gasmask'], ['flip flop', 'flipflop'],
    ['covid mask', 'face mask', 'surgical mask'], ['tank top', 'tanktop', 'tank'], ['t shirt', 'tshirt'],
    ['hoodie', 'hooded sweatshirt', 'hooded top']];
  const STOP = new Set(['a', 'an', 'the', 'with', 'and', 'of', 'for', 'in', 'on', 'to', 'my', 'outfit', 'outfits', 'some', 'that', 'this']);

  // lower case, no accents, letters and digits only (others become spaces), one space between words. Every combining
  // mark goes, not only the Latin accents: NFKD splits Arabic letters with a hamza (أ, ؤ, ئ) and Japanese voiced kana
  // (が) into a letter and a mark, and a mark left in would become a space in the middle of the word
  function fold(s) {
    return String(s ?? '').toLowerCase().normalize('NFKD').replace(/\p{M}/gu, '')
      .replace(/[ßæœøłđðþı]/g, c => FOLD[c]).replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
  }
  // a word's plain forms: itself and its singular (English and the Romance languages' plural endings), and the words
  // that mean the same
  function stems(w) {
    const out = [w];
    const add = x => { if (x.length >= 3 && !out.includes(x)) out.push(x); };
    if (w.length > 3 && w.endsWith('s') && !/(ss|us|is)$/.test(w)) {
      add(w.slice(0, -1));                                   // boots boot, fishnets fishnet, jeans jean
      if (/ies$/.test(w)) add(w.slice(0, -3) + 'y');          // panties panty
      if (/(ches|shes|xes|zes|sses)$/.test(w)) add(w.slice(0, -2));   // watches watch, dresses dress
      if (/ves$/.test(w)) add(w.slice(0, -3) + 'f');          // scarves scarf
      if (/[^aeiou]es$/.test(w)) add(w.slice(0, -2));         // pantalones pantalon
    }
    for (const x of [...out]) for (const y of ALT.get(x) || []) { const z = y.replace(/ /g, ''); if (!out.includes(z)) out.push(z); }
    return out;
  }
  const words = s => fold(s).split(' ').filter(Boolean);

  // how many letters two words differ by (insert, delete, change), stopping past max
  function near(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return false;
    let prev = Array.from({length: b.length + 1}, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i];
      let low = i;
      for (let j = 1; j <= b.length; j++) {
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        low = Math.min(low, cur[j]);
      }
      if (low > max) return false;
      prev = cur;
    }
    return prev[b.length] <= max;
  }
  // the score of one query word in a text: 3 a whole word, 2 the start of one, 1 a part (3 letters or more, or CJK) or
  // a near spelling of a whole word (a typo)
  function score1(forms, hay) {
    let best = 0;
    for (const f of forms) {
      if (hay.stems.has(f)) return 3;
      if (best < 2 && f.length >= 1 && !/^\d+$/.test(f) && hay.words.some(w => w.startsWith(f))) best = 2;
      if (!best && (f.length >= 3 || CJK.test(f)) && hay.squash.includes(f)) best = 1;
    }
    const w = forms[0];
    if (!best && w.length >= 4 && !CJK.test(w)) {
      const max = w.length >= 8 ? 2 : 1;
      if (hay.words.some(x => x[0] === w[0] && x.length >= 3 && near(w, x, max))) best = 1;
    }
    return best;
  }
  // a garment's texts made ready to search (kept with the garment, so a search doesn't fold them again)
  function prep(texts) {
    let all = fold((Array.isArray(texts) ? texts : [texts]).filter(Boolean).join(' '));
    const extra = [];
    for (const g of PHRASES) if (g.some(p => ` ${all} `.includes(` ${p} `))) extra.push(...g);
    const ws = all.split(' ').filter(Boolean), more = extra.join(' ').split(' ').filter(Boolean);
    return {words: [...ws, ...more], stems: new Set([...ws, ...more].flatMap(stems)), squash: all.replace(/ /g, ''), all, prepped: true};
  }
  function compile(query, opts = {}) {
    const raw = words(String(query ?? '').replace(/^\s*0x/i, ''));
    const kept = raw.filter(w => !STOP.has(w));
    const qs = kept.length ? kept : raw;
    const forms = qs.map(stems), phrase = qs.join(' '), partial = !!opts.partial;
    const need = Math.max(1, Math.ceil(qs.length / 2));
    return {
      words: qs,
      partial,
      full: sc => !partial || sc >= 1000,
      test(texts) {
        if (!qs.length) return 1;
        const hay = texts?.prepped ? texts : prep(texts);
        let sum = 0, hit = 0;
        for (const f of forms) {
          const s = score1(f, hay);
          if (!s && !partial) return 0;
          if (s) { sum += s; hit++; }
        }
        if (!partial) return sum;
        if (hit === qs.length) return (qs.length > 1 && ` ${hay.all} `.includes(` ${phrase} `) ? 2000 : 1000) + sum * 10;
        return qs.length >= 2 && hit >= need ? hit * 40 + sum : 0;
      }};
  }
  const api = {fold, stems, words, prep, compile, near};
  if (typeof window !== 'undefined') window.SGSearch = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
