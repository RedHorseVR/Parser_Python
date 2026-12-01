"""The Chatbot panel (Z 2.19.55): the project's chat page in a web view, inside the Chatbot tab of the bottom area of Zygote. It lives only there.
(Up to Z 2.19.54 the chat had a window of its own; that code is parked in app\\parked\\chatbot_window\\ and nothing in Zygote uses it.)

A thin bar above the page (nothing is laid over the page), the most used button on the left: Get ZIP, Build ZIP, Send ZIP, Paste email, and (until it moves to the
settings) the Auto install tick. Zygote hands the Make ZIP file to the page's own upload box (the page asks for a file, Zygote answers with the path: no mouse drop).
A download is caught through the web view's own messages (never by watching a folder); Get ZIP (or the ticked box) uses the SAME path as a dropped ZIP.
Every message between the page and Zygote is said out loud (`heard`: a toast and a Log line) so the person can see what the page says and what Zygote hears.
The bar shows no text of its own. The labels and the tips of the buttons are all in the constants below (one place to tune them).

Processes (approved 2026-11-26): one panel per project window; the web engine starts its own helper processes (about three) only when the Chatbot button is pressed;
closing the tab ends them. There is no idle shutdown (Luis's flagged exception: this is a panel he works in, not a server; it closes with Zygote)."""
import base64
import functools
import json
from pathlib import Path

import shiboken6
from PySide6.QtCore import QSize, QEvent, QObject, QUrl, Qt, Signal
from PySide6.QtGui import QIcon, QKeyEvent
from PySide6.QtWidgets import QComboBox, QStackedLayout, QApplication, QCheckBox, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView

from functional import core
from ui_ux.chatbot_setup import ChatbotSetup
from ui_ux.callout import LitHint
from ui_ux.project_watcher import ProjectWatcher
from ui_ux.tool_row import ToolRow

ICON_MARGIN = 4                                         # the free space between a picture and the edge of its button (pixels)
ICON_RATIO = 27 / 24                                    # the pictures are 27 wide and 24 high: the extra width is the gap before the word
UPDATE_PICTURE = 'get_zip.svg'      # Z 2.19.83: Update core shows the same Z with the down arrow as Get ZIP (both bring something down)
BAR_PICTURES = ('get_zip.svg', 'build_mode.svg', 'send_zip.svg')      # the pictures of the three building buttons, in bar order
UPDATE_CORE_LABEL = 'Update core'
UPDATE_CORE_TIP = ('This project\'s Zygote core is behind the installed Zygote. You do not have to update it now, but do it soon, to have the latest Zygote. The same as Project > Update project\'s core. Nothing is sent to your chatbot.')
CHATBOT_LIST_TIP = 'The chatbots of this project. Pick one to switch to it: the chat address the project saved for it opens. Add a chatbot... opens the picker.'
ADD_CHATBOT = 'Add a chatbot…'
GET_ZIP_LABEL = 'Get ZIP'                           # the labels of the buttons: changed here, in this one place
SEND_ZIP_LABEL = 'Send ZIP'
BUILD_MODE_LABEL = 'Build ZIP'
GET_ZIP_TIP = "When your chatbot has made a new ZIP: install it into this project. Project > Revert project undoes it."
# Z 2.19.84: the bubbles of the yellow buttons (hover only); the Send ZIP bubble is built by core.send_callout (Z 2.19.85)
GET_CALLOUT = 'This downloads the newest Zygote your chatbot made. It then installs it into your project.'
UPDATE_CALLOUT = "This updates Zygote's core in your project. Nothing is sent to the chatbot."
SEND_ZIP_TIP = "Give your chatbot your latest changes, so it works from what you have now. A fresh ZIP is made first when the project changed since the last one."
SEND_LIT_NOTHING = ''                                     # the hover has no extra line while the chat is in step
AUTO_INSTALL_TIP = 'On: a new Zygote ZIP from your chatbot is installed as soon as it is downloaded. Off: it waits for Get ZIP.'
AUTO_SEND_TIP = 'On: Zygote presses Enter for you after it types the Send ZIP line. Off: you read the line and press Enter.'
GET_NO_CARD = 'No Zygote ZIP found on this page. Are you signed in? You only get a Zygote back after you send one.'
NO_BOX_HINT = 'You may not be signed in.'                   # said after every message that could not find the chat's box
NOT_SIGNED_IN = 'Your chatbot is not signed in. Sign in, then press Send ZIP.'
INSTALL_ASK = 'Install this ZIP over the current version?\nYou can always revert it with Project history.'
INSTALL_REMEMBER = 'Remember my answer (Yes turns Auto install on)'
BUILD_MODE_TEXT = 'build zip in text mode'                       # what the button types into the page's box
BUILD_MODE_TIP = f'When you want your chatbot to start building: stops the voice conversation (when the page has a stop control), types "{BUILD_MODE_TEXT}" into the page\'s box and presses Enter.'
BUILD_MODE_STOP_NOT_FOUND = 'Could not find stop button'
# The page scripts. FINDER is one function that finds a control of the chat page by the clues of data\chat_clues.json (the same code for the download button, the stop
# control and the message box). It answers a dict: {found, label, score, sure, ambiguous, pressed}. The clues and the numbers are data, never in this code.
FINDER = r'''function (cfg) {
  function visible(el) {
    var r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) { return false; }
    var s = getComputedStyle(el);
    return s.visibility !== 'hidden' && s.display !== 'none';
  }
  function boxes() {
    var list = document.querySelectorAll('[contenteditable="true"], textarea, input[type="text"]'), best = null;
    for (var i = 0; i < list.length; i++) {
      if (visible(list[i]) && (!best || list[i].getBoundingClientRect().bottom > best.getBoundingClientRect().bottom)) { best = list[i]; }
    }
    return best;
  }
  var box = boxes();
  if (cfg.kind === 'box') {
    if (!box) { return {found: false}; }
    box.focus();
    var range = document.createRange();
    range.selectNodeContents(box);
    range.collapse(false);
    var picked = window.getSelection();
    if (picked) { picked.removeAllRanges(); picked.addRange(range); }
    return {found: true, label: 'message box', score: 1, sure: true, ambiguous: false, pressed: false};
  }
  var spec = cfg.spec, boxRect = box ? box.getBoundingClientRect() : null, scored = [];
  var controls = document.querySelectorAll('button, [role="button"], a[href], a[download]');
  for (var i = 0; i < controls.length; i++) {
    var el = controls[i];
    if (!visible(el)) { continue; }
    var own = (el.getAttribute('aria-label') || el.getAttribute('title') || el.textContent || '').replace(/\s+/g, ' ').trim().toLowerCase();
    var all = [el.getAttribute('aria-label'), el.getAttribute('title'), el.textContent, el.getAttribute('download'), el.getAttribute('href')].join(' ').replace(/\s+/g, ' ').toLowerCase().slice(0, 200);
    var score = 0;
    for (var k = 0; k < spec.clues.length; k++) {
      var word = spec.clues[k].text.toLowerCase();
      var whole = new RegExp('(^|[^a-z0-9])' + word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '($|[^a-z0-9])');
      if (whole.test(all)) { score += spec.clues[k].weight; }
      if (own === word) { score += spec.exact; }
    }
    if (score > 0 && boxRect) {
      var r = el.getBoundingClientRect();
      if (Math.abs((r.top + r.bottom) / 2 - (boxRect.top + boxRect.bottom) / 2) < boxRect.height / 2 + 40) { score += spec.near_box; }
    }
    score = Math.round(Math.min(score, 1) * 1000) / 1000;                       // no 0.8999999 from adding decimals
    if (score >= spec.min) { scored.push({el: el, score: score, label: own.slice(0, 60), named: !!cfg.guard_word && new RegExp('(^|[^a-z0-9])' + cfg.guard_word + '($|[^a-z0-9])').test(own)}); }
  }
  if (cfg.guard) {                                                              // a control counts only when it sits in a box (up to 8 levels up, a small one) that carries the card's own words: name and version together
    var rule = new RegExp(cfg.guard.source, 'i'), near = [];
    for (var g = 0; g < scored.length; g++) {
      var box = scored[g].el;
      for (var up = 0; box && up < 8; up++) {
        var words = (box.textContent || '').replace(/[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\ue000-\uf8ff]/g, '').replace(/\s+/g, ' '), numbers = words.match(/\d+(?:\.\d+)+/g) || [], other = false;
        for (var v = 0; v < numbers.length; v++) { if (numbers[v] !== cfg.guard.version) { other = true; } }
        if (words.length > 200 || other) { break; }                            // too big, or it holds another version too: that box is more than this one card
        if (rule.test(words)) { near.push(scored[g]); break; }
        box = box.parentElement;
      }
    }
    scored = near;
  }
  if (!scored.length) { return {found: false, count: 0}; }
  function rendered(el) {                                                       // drawn on the page (not in a closed side panel pushed out of the window): the scroll position does not matter
    var r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.right + window.scrollX > 0 && r.left + window.scrollX < (window.innerWidth || 800);       // by the place on the page, not the scroll position (a page with no window size yet counts as 800 wide)
  }
  var pick = scored[scored.length - 1], ambiguous = false, marked = [pick], hiddenCount = 0;
  if (cfg.kind === 'download') {
    var drawn = [];
    for (var n = 0; n < scored.length; n++) { if (rendered(scored[n].el)) { drawn.push(scored[n]); } }
    hiddenCount = scored.length - drawn.length;
    if (drawn.length) {
      marked = drawn;
      pick = drawn[0];
      for (var q = 1; q < drawn.length; q++) { if (drawn[q].el.getBoundingClientRect().top > pick.el.getBoundingClientRect().top) { pick = drawn[q]; } }          // the lowest of them: the newest
    }
  } else {
    pick = scored[0];
    for (var j = 1; j < scored.length; j++) { if (scored[j].score > pick.score) { pick = scored[j]; } }
    for (var m = 0; m < scored.length; m++) { if (scored[m] !== pick && Math.abs(scored[m].score - pick.score) < 0.001) { ambiguous = true; } }
    marked = [pick];
  }
  var sure = (pick.score >= cfg.press_at || (!!cfg.guard && pick.named)) && !ambiguous && rendered(pick.el), pressed = false;       // a control labelled with the guard word (download) inside the box of the card's own name and version needs no score
  if ((cfg.act === 'press' || cfg.act === 'press_only') && sure) { pick.el.click(); pressed = true; }
  else if (cfg.act === 'highlight' || cfg.act === 'press') {
    var before = [];
    for (var h = 0; h < marked.length; h++) {                                  // every match is outlined; the picked one is also scrolled into the middle
      before.push(marked[h].el.style.outline);
      marked[h].el.style.outline = '4px solid #ff9800';
      marked[h].el.style.outlineOffset = '2px';
    }
    document.addEventListener('mousedown', function () { for (var u = 0; u < marked.length; u++) { marked[u].el.style.outline = before[u]; } }, {once: true, capture: true});
    pick.el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});          // into the middle of the viewport, at once, across every scrolling parent
  }
  var rect = pick.el.getBoundingClientRect();
  var shown = rect.width > 0 && rect.height > 0 && rect.bottom > 0 && rect.right > 0 && rect.top < (window.innerHeight || 600) && rect.left < (window.innerWidth || 800);
  return {found: true, label: pick.label, score: Math.round(pick.score * 100) / 100, sure: sure, ambiguous: ambiguous, pressed: pressed, count: scored.length, shown: shown, marked: marked.length, hidden: hiddenCount};
}'''

# The ZIP cards of the chat (no timer: the page's own change events). A card is the box that shows a file name and "ZIP". The page only READS: the box is known by the project's own
# name and a version number together (the name is the letters before the numbers of the project's own version, space, underscore, dash or line break between: never a fixed list),
# so a "Download app" control never matches. Every card gets a plain outline. The newest card (the highest version) is told to Zygote (ZYGOTE_ZIP:{"version": digits or null}); ZYGOTE decides
# whether it is newer than the project (ONE compare, in Python: core.version_key) and says (want) how it is outlined: 'yellow' = newer, waiting; 'green' = being taken; 'none' = plain.
# The download button inside the card may be drawn only while the mouse is over it: "go" asks the page to show it (the same mouse-over) and presses it the moment it exists.
CARDS_SCRIPT = r'''(function () {
  if (window.__zygoteCards) { return; }
  var find = ''' + FINDER + r''', download = __DOWNLOAD__;                                   // the finder that always found the download button (the clues are data), with the card's own words as the guard
  var told = '?', mode = 'none', waiting = null, name = __NAME__;
  var join = '[\\s_\\-\\u00a0]*';                                                 // a space, an underscore, a dash or a line break between the name and the numbers
  var pattern = new RegExp((name ? name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + join : '') + '(\\d+(?:\\.\\d+)+)', 'i');
  function sure(text) { return /^zip$/i.test(text) || /\.zip$/i.test(text); }
  function textOf(el) {                                                         // the words of a box: its text pieces with ONE space between (a card's name, version and ZIP are separate pieces), the invisible marks the page puts around the file name gone, once
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null), pieces = [], node;
    while ((node = walker.nextNode())) { pieces.push(node.nodeValue || ''); }
    return pieces.join(' ').replace(/[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad\ue000-\uf8ff]/g, '').replace(/\s+/g, ' ').trim();
  }
  function rootOf(node) {                                                       // the whole card: from the words up while the parent holds nothing more than the same words (the download button is only a picture)
    var top = node.parentElement;
    while (top && top.parentElement && !pattern.test(textOf(top))) { top = top.parentElement; if (textOf(top).length > 120) { return null; } }
    if (!top) { return null; }
    var base = textOf(top).length;
    for (var up = 0; top.parentElement && up < 6; up++) {
      var next = top.parentElement;
      if (next === document.body || textOf(next).length > base + 2) { break; }
      top = next;
    }
    return top;
  }
  function regionOf(el) {                                                       // the scrolling box the element lives in (the message list, or a side panel); the page itself when none scrolls
    for (var box = el; box && box !== document.body && box !== document.documentElement; box = box.parentElement) {
      var flow = getComputedStyle(box).overflowY;
      if ((flow === 'auto' || flow === 'scroll') && box.scrollHeight > box.clientHeight + 1) { return box; }
    }
    return document.body;
  }
  function cards() {
    var found = [], walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null), node;
    while ((node = walker.nextNode())) {
      if (!sure((node.nodeValue || '').trim())) { continue; }
      var root = rootOf(node), words = root ? textOf(root) : '', version = pattern.exec(words);
      if (root && version && found.indexOf(root) < 0) { found.push({root: root, node: node, version: version[1], words: words.trim().slice(0, 80)}); }
    }
    var size = found.map(function (one) { return textOf(regionOf(one.root)).length; }), most = Math.max.apply(null, size.concat([0]));
    return found.filter(function (one, i) { return size[i] >= most * 0.5; });          // the chat is the region with the words of the whole conversation: a file shown again in a side panel (its region holds almost no text) is not a card
  }
  function later(a, b) {                                                        // true when version a is newer than version b (numbers, part by part): used to PICK the newest card on the page only
    var x = a.split('.'), y = b.split('.');
    for (var i = 0; i < Math.max(x.length, y.length); i++) {
      var p = parseInt(x[i] || '0', 10), q = parseInt(y[i] || '0', 10);
      if (p !== q) { return p > q; }
    }
    return false;
  }
  function newest() {                                                           // the card with the highest version; the same version: the lowest one on the page
    var all = cards(), best = null;
    for (var i = 0; i < all.length; i++) {
      if (!best || later(all[i].version, best.version) ||
          (!later(best.version, all[i].version) && all[i].root.getBoundingClientRect().top >= best.root.getBoundingClientRect().top)) { best = all[i]; }
    }
    return best;
  }
  var styled = [];                                                              // the boxes Zygote outlined before: one that is no longer a card (the page drew the card inside another box) loses its outline
  function outline(chosen) {                                                    // every ZIP card has a plain outline (the chat becomes a list of versions); every card of the chosen (newest) version is stronger
    var all = cards(), roots = [], strong = [], i, j;
    for (i = 0; i < all.length; i++) { roots.push(all[i].root); }
    for (i = 0; i < styled.length; i++) { if (roots.indexOf(styled[i]) < 0) { styled[i].style.outline = ''; styled[i].style.outlineOffset = ''; } }
    for (i = 0; i < all.length; i++) {
      var same = chosen && mode !== 'none' && all[i].version === chosen.version, inside = false;
      for (j = 0; same && j < all.length; j++) { if (j !== i && all[j].version === chosen.version && all[j].root !== all[i].root && all[j].root.contains(all[i].root)) { inside = true; } }
      var style = all[i].root.style;
      style.outline = same && !inside ? '4px solid ' + (mode === 'green' ? '#2ecc40' : '#ffd400') : '2px solid #8a8a8a'; style.outlineOffset = '3px';
    }
    styled = roots;
  }
  function scan() {
    var card = newest(), now = card ? card.version : null;
    outline(card);
    if (now !== told) { told = now; console.log('ZYGOTE_ZIP:' + JSON.stringify({version: now})); }
  }
  function guard(version) {                                                     // the card's own words: its name (the project's), the separators and its version
    var safe = function (text) { return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); };
    return {source: (name ? safe(name) + join : '') + safe(version), version: version};
  }
  function pressIt(card, act) {                                                 // the old finder, asked only about controls that sit with THIS card's words (a card of another version never)
    return find({kind: 'download', act: act, spec: download.spec, press_at: download.press_at, guard_word: download.guard_word, guard: guard(card.version)});
  }
  function listing(card) {                                                      // what the card holds, for the Zygote log when no download is pressed: every element in it
    var list = [];
    Array.prototype.forEach.call(card.root.querySelectorAll('*'), function (el) {
      if (list.length < 40) {
        list.push(el.tagName.toLowerCase() + ' | role=' + (el.getAttribute('role') || '') + ' | label=' + (el.getAttribute('aria-label') || '') + ' | title=' + (el.getAttribute('title') || '') + ' | testid=' + (el.getAttribute('data-testid') || '') +
                  ' | cursor=' + getComputedStyle(el).cursor + ' | class=' + String(el.getAttribute('class') || '').slice(0, 40));
      }
    });
    return list;
  }
  function cards_hover(root) {
    ['pointerover', 'pointerenter', 'mouseover', 'mouseenter', 'mousemove'].forEach(function (name) { root.dispatchEvent(new MouseEvent(name, {bubbles: true, view: window})); });
  }
  window.__zygoteCards = {
    want: function (how) { mode = how; outline(newest()); },
    look: function () {                                                         // what the newest card says: nothing is scrolled, pressed or decided here
      var card = newest();
      return card ? {found: true, version: card.version, words: card.words} : {found: false};
    },
    go: function (auto) {                                                       // Zygote decided: this card is taken. Scroll to it; with Auto install press its download (a download drawn only later is pressed by the observer)
      var card = newest();
      if (!card) { return {found: false}; }
      card.root.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
      var answer = {found: true, version: card.version, words: card.words, pressed: false, waiting: false, controls: []};
      if (!auto) { return answer; }
      var done = pressIt(card, 'press');
      if (!done.pressed) { cards_hover(card.root); done = pressIt(card, 'press'); }
      if (done.pressed) { answer.label = done.label; answer.pressed = true; return answer; }
      if (done.found) { answer.control = {label: done.label, score: done.score, sure: done.sure}; }                  // found, not pressed: Zygote says so truthfully
      if (waiting) { waiting.disconnect(); }
      waiting = new MutationObserver(function () {
        var late = pressIt(card, 'press_only');
        if (late.pressed) { waiting.disconnect(); waiting = null; console.log('ZYGOTE_CARD:' + JSON.stringify({pressed: true, label: late.label, words: card.words})); }
      });
      waiting.observe(document.body, {childList: true, subtree: true, attributes: true});
      answer.waiting = true;
      answer.controls = listing(card);
      return answer;
    }
  };
  function mark(text) { return /zip/i.test(text) || /\d+\.\d+\.\d+/.test(text); }                // a word of a card: "zip" or a version
  function interesting(nodes) {
    for (var i = 0; i < nodes.length; i++) {
      var n = nodes[i];
      if (n.nodeType === 1 && (n.matches('a, button, [role="button"]') || n.querySelector('a, button, [role="button"]') || mark(n.textContent || ''))) { return true; }
      if (n.nodeType === 3 && mark(n.nodeValue || '')) { return true; }
    }
    return false;
  }
  new MutationObserver(function (changes) {                                     // a card is drawn in pieces (its box, then its words): every piece that carries a card word asks for a new look
    for (var i = 0; i < changes.length; i++) {
      var change = changes[i];
      if (change.type === 'characterData' ? mark(change.target.nodeValue || '') : interesting(change.addedNodes)) { scan(); return; }
    }
  }).observe(document.body, {childList: true, subtree: true, characterData: true});
  scan();
})()'''
CARDS_LOOK_SCRIPT = 'JSON.stringify(window.__zygoteCards ? window.__zygoteCards.look() : {found: false})'
CARDS_GO_SCRIPT = 'JSON.stringify(window.__zygoteCards ? window.__zygoteCards.go(__AUTO__) : {found: false})'
CARDS_WANT_SCRIPT = 'if (window.__zygoteCards) { window.__zygoteCards.want("__HOW__"); }'


def cards_script(version):
    """The card script for a project whose own version text is `version` ("VFlow_2.0.243"): the letters before its numbers are the name a card must carry ('' = numbers alone)."""
    clues = core.chat_clues()
    return CARDS_SCRIPT.replace('__NAME__', json.dumps(core.card_name_of(version))).replace('__DOWNLOAD__', json.dumps({'spec': clues['kinds'].get('download'), 'press_at': clues['press_at_with_guard'], 'guard_word': clues['guard_word']}))


# Build ZIP: press the voice conversation's stop control when it is a sure match, then focus the page's message box, put the text in it. It answers by a console message.
BUILD_MODE_SCRIPT = '(function () {\n  var find = ' + FINDER + ', cfg = __CONFIG__, text = __TEXT__;\n' + r'''  var stopped = find(cfg);
  function finish() {
    var box = find({kind: 'box'}), typed = false;
    if (box.found) { typed = document.execCommand('insertText', false, text); }
    console.log('ZYGOTE_BUILD:' + JSON.stringify({stopped: stopped.pressed, found: stopped.found, score: stopped.score, typed: typed}));
  }
  if (stopped.pressed) { var watcher = new MutationObserver(function () { watcher.disconnect(); finish(); }); watcher.observe(document.body, {childList: true, subtree: true}); }
  else { finish(); }
})()'''

# Get ZIP with no ZIP waiting: find the newest download control (highlight it, or press it when Auto send is on and the match is sure)
FIND_SCRIPT = 'JSON.stringify((' + FINDER + ')(__CONFIG__))'                 # the page answers as text (a plain object comes back empty from runJavaScript)


# Follow the bottom (no timer: the page's own change events). While the chat is at its bottom, new text keeps it there; one wheel-up or arrow-up stops it, and
# reaching the bottom again (or the right-click item "Go to the bottom of the page") starts it again.
FOLLOW_SCRIPT = r'''(function () {
  if (window.__zygoteFollow) { return; }
  var user = true, paused = false, cache = null, found = 0;           // user: the Auto-scroll choice; paused: the reader scrolled up (until he is at the bottom again)
  function scrolls(el) { var s = getComputedStyle(el); return (s.overflowY === 'auto' || s.overflowY === 'scroll') && el.scrollHeight > el.clientHeight + 50 && el.clientHeight > 100; }
  function biggest() {                                                // the chat's scrolling area: the biggest one the page has
    var all = document.querySelectorAll('div, main, section'), best = null;
    for (var i = 0; i < all.length; i++) { if (scrolls(all[i]) && (!best || all[i].clientHeight * all[i].clientWidth > best.clientHeight * best.clientWidth)) { best = all[i]; } }
    return best || document.scrollingElement;
  }
  function area() {                                                   // looked for again when it is gone, or at most every third of a second (a time stamp, no timer)
    var now = Date.now();
    if (!cache || !document.contains(cache) || !scrolls(cache) || now - found > 300) { cache = biggest(); found = now; }
    return cache;
  }
  function composer() {                                               // the text box the person types in: the lowest visible textarea or editable box that is wide enough
    var all = document.querySelectorAll('textarea, [contenteditable="true"], [contenteditable=""]'), best = null, low = -1;
    for (var i = 0; i < all.length; i++) {
      var r = all[i].getBoundingClientRect();
      if (r.width > 150 && r.height > 10 && r.bottom > 0 && r.top < (window.innerHeight || 600) && r.top > low) { best = all[i]; low = r.top; }
    }
    return best;
  }
  function last_text(el, box) {                                       // the last text with words in it (empty spacers are skipped); its bottom edge and line height
    var n = el;
    while (n.lastChild) { n = n.lastChild; }
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    walker.currentNode = n;
    for (var steps = 0; n && steps < 300; steps++) {
      if (n.nodeType === 3 && n.nodeValue.trim() && !(box && box.contains(n))) {
        var range = document.createRange(); range.selectNodeContents(n);
        var rects = range.getClientRects();
        if (rects.length) {
          var parent = n.parentElement, lh = parseFloat(getComputedStyle(parent).lineHeight);
          if (!(lh > 0)) { lh = parseFloat(getComputedStyle(parent).fontSize) * 1.4; }
          return {bottom: rects[rects.length - 1].bottom, line: lh};
        }
      }
      n = walker.previousNode();
    }
    return null;
  }
  function gap(el) {                                                  // how far the last text is BELOW its target (three lines above the text box); null when there is no box or no text
    var box = composer(), text = box ? last_text(el, box) : null;
    return text ? text.bottom - (box.getBoundingClientRect().top - 3 * text.line) : null;
  }
  function settle(el) {                                               // the ONE target of Auto-scroll and Move to bottom: the last text ends three lines above the top of the text box
    var delta = gap(el);
    if (delta === null) { el.scrollTop = el.scrollHeight; return; }   // no box or no text found: the very bottom
    if (delta > 0) { el.scrollTop = el.scrollTop + delta; }
  }
  function at_bottom(el) { var g = gap(el); return el.scrollTop + el.clientHeight >= el.scrollHeight - 40 || (g !== null && g <= 20); }
  function tell() { console.log('ZYGOTE_FOLLOW:' + JSON.stringify({on: user && !paused})); }
  function pause() { if (user && !paused) { paused = true; tell(); } }
  document.addEventListener('scroll', function (e) {
    var el = e.target === document ? document.scrollingElement : e.target;
    if (paused && el && el === cache && at_bottom(el)) { paused = false; tell(); }
  }, {capture: true, passive: true});
  document.addEventListener('wheel', function (e) { if (e.deltaY < 0) { pause(); } }, {capture: true, passive: true});
  document.addEventListener('keydown', function (e) { if (e.key === 'PageUp' || e.key === 'Home') { pause(); } }, {capture: true, passive: true});
  new MutationObserver(function () {
    if (user && !paused) { var el = area(); if (el) { settle(el); } }
  }).observe(document.body, {childList: true, subtree: true, characterData: true});
  window.__zygoteFollow = {
    bottom: function () { paused = false; var el = biggest(); cache = el; found = Date.now(); if (el) { settle(el); } tell(); },
    set: function (on) { user = !!on; paused = false; tell(); }
  };
})()'''
FOLLOW_SET_SCRIPT = 'if (window.__zygoteFollow) { window.__zygoteFollow.set(__ON__); }'
GO_BOTTOM_SCRIPT = 'if (window.__zygoteFollow) { window.__zygoteFollow.bottom(); }'

# Type words into the page's box (the finder's box kind puts the cursor there) and say whether it worked. WAIT: the box may come later (sign-in): it waits for the page to change, once.
TYPE_SCRIPT = '(function () {\n  var find = ' + FINDER + ', text = __TEXT__, host = __HOST__, wait = __WAIT__;\n' + r'''
  function attempt() {
    if (host && location.host !== host) { return false; }
    var box = find({kind: 'box'});
    if (!box.found) { return false; }
    return document.execCommand('insertText', false, text);
  }
  var done = attempt();
  if (done || !wait) { console.log('ZYGOTE_TYPED:' + JSON.stringify({typed: !!done})); return; }
  var watcher = new MutationObserver(function () { if (attempt()) { watcher.disconnect(); console.log('ZYGOTE_TYPED:' + JSON.stringify({typed: true})); } });
  watcher.observe(document.body, {childList: true, subtree: true});
})()'''

# Put the ZIP into the page's own file input (no file chooser, no click: the page is told as if the person had picked the file) and say what it found. Z 2.19.80.
# Then it watches the page (an event, no timer) until the ZIP's name shows in the page: ZYGOTE_SEEN. Nothing is pressed here.
ATTACH_SCRIPT = '(function () {\n  var name = __NAME__, data = __DATA__;\n' + r'''
  var inputs = document.querySelectorAll('input[type="file"]'), chosen = null, accepts = [], labels = [];
  for (var i = 0; i < inputs.length; i++) {
    var accept = (inputs[i].getAttribute('accept') || '').toLowerCase();
    accepts.push(accept);
    if (!chosen && !inputs[i].disabled && (accept === '' || accept.indexOf('*') >= 0 || accept.indexOf('zip') >= 0 || accept.indexOf('application') >= 0)) { chosen = inputs[i]; }
  }
  var buttons = document.querySelectorAll('button, [role="button"]');
  for (var b = 0; b < buttons.length && labels.length < 12; b++) {
    var label = (buttons[b].getAttribute('aria-label') || buttons[b].textContent || '').trim().toLowerCase();
    if (label && /(attach|upload|add|file|plus|\+)/.test(label)) { labels.push(label.slice(0, 40)); }
  }
  if (!chosen) { console.log('ZYGOTE_ATTACH:' + JSON.stringify({attached: false, inputs: inputs.length, accepts: accepts, buttons: labels})); return; }
  var bytes = Uint8Array.from(atob(data), function (c) { return c.charCodeAt(0); });
  var transfer = new DataTransfer();
  transfer.items.add(new File([bytes], name, {type: 'application/zip'}));
  chosen.files = transfer.files;
  chosen.dispatchEvent(new Event('input', {bubbles: true}));
  chosen.dispatchEvent(new Event('change', {bubbles: true}));
  console.log('ZYGOTE_ATTACH:' + JSON.stringify({attached: chosen.files.length === 1, inputs: inputs.length, accepts: accepts, buttons: labels}));
  function seen() { return document.body.innerText.indexOf(name) >= 0; }
  if (seen()) { console.log('ZYGOTE_SEEN:' + JSON.stringify({seen: true})); return; }
  var watcher = new MutationObserver(function () { if (seen()) { watcher.disconnect(); console.log('ZYGOTE_SEEN:' + JSON.stringify({seen: true})); } });
  watcher.observe(document.body, {childList: true, subtree: true, characterData: true});
})()'''

PROFILES = []                                       # the profiles whose page is still alive: nothing but this list holds them until the page is gone


def bury(panel):
    """The page of this panel has ended: now the panel (its web view) is deleted, one turn of the event loop later. The view is never deleted together with its page
    (a Python event filter meeting the half-deleted insides of a web view crashes Qt)."""
    if shiboken6.isValid(panel):
        panel.deleteLater()


def release_profile(profile):
    """The page of this profile has ended: now the profile ends too (a profile released before its page makes the web engine fail)."""
    if profile in PROFILES:
        PROFILES.remove(profile)
        profile.deleteLater()


class ChatbotView(QWebEngineView):
    """The chat page's view: its right-click menu is the standard one without Save page and View source (Reload stays), plus Zygote's own items."""
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        drop = (self.page().action(QWebEnginePage.WebAction.SavePage), self.page().action(QWebEnginePage.WebAction.ViewSource))
        for action in menu.actions():
            if action in drop:
                menu.removeAction(action)
        self.add_items(menu)
        menu.exec(event.globalPos())

    def add_items(self, menu):
        """The items Zygote adds to the page's own right-click menu, in this order (Z 2.19.89: the pasting items apart from the navigation items)."""
        menu.addSeparator()
        menu.addAction('Select chatbot', self.panel.select_chatbot)           # alone: the choice of the chatbot
        menu.addAction(QIcon(str(core.DOWNLOADS_ICON)), 'Open Downloads folder', self.panel.open_downloads)
        menu.addSeparator()
        menu.addAction('Paste and send', self.panel.paste_and_send)             # Z 2.19.89: the clipboard goes into the page's box and Enter is pressed, no click into the box needed
        menu.addAction('Paste email', self.panel.paste_email)
        menu.addAction('Paste clipboard', self.panel.paste_clipboard)            # the same without Enter: the person reads it first
        menu.addSeparator()                                                       # the pasting items on one side, the navigation items on the other
        scroll = menu.addAction('Auto-scroll', self.panel.toggle_follow)       # two states, on by default (saved for the project)
        scroll.setCheckable(True)
        scroll.setChecked(self.panel.following)
        menu.addAction('Go to the bottom of the page', self.panel.go_bottom)   # last


class ChatbotPage(QWebEnginePage):
    """The page: it answers the page's file-chooser with the armed file, and says what the page asks for."""
    heard = Signal(str)
    armed_changed = Signal(object)                    # the armed file (a Path) or None once the page took it
    build_result = Signal(object)                     # Build ZIP's script says what it did (as a dict): the page's console message ZYGOTE_BUILD:{...}
    follow_state = Signal(object)                     # the follow script says Auto-scroll is on or paused: ZYGOTE_FOLLOW:{"on": bool}
    zip_state = Signal(object)                        # the ZIP-card script tells the version on the newest ZIP card (null: none): ZYGOTE_ZIP:{"version": text or null}
    card_result = Signal(object)                      # the card's download button showed late and was pressed: ZYGOTE_CARD:{"pressed": true, ...}
    typed_result = Signal(object)                     # a script that types words into the page's box says whether it did: ZYGOTE_TYPED:{...}
    attach_result = Signal(object)                    # the attach script says what it found and whether the ZIP went into the page's file input: ZYGOTE_ATTACH:{...}
    seen_result = Signal(object)                      # the page now shows the ZIP's name (it took the file): ZYGOTE_SEEN:{...}

    def javaScriptConsoleMessage(self, level, message, line, source):
        if message.startswith('ZYGOTE_BUILD:'):
            self.build_result.emit(json.loads(message[len('ZYGOTE_BUILD:'):]))
            return
        if message.startswith('ZYGOTE_FOLLOW:'):
            self.follow_state.emit(json.loads(message[len('ZYGOTE_FOLLOW:'):]))
            return
        if message.startswith('ZYGOTE_ZIP:'):
            self.zip_state.emit(json.loads(message[len('ZYGOTE_ZIP:'):]))
            return
        if message.startswith('ZYGOTE_CARD:'):
            self.card_result.emit(json.loads(message[len('ZYGOTE_CARD:'):]))
            return
        if message.startswith('ZYGOTE_TYPED:'):
            self.typed_result.emit(json.loads(message[len('ZYGOTE_TYPED:'):]))
            return
        if message.startswith('ZYGOTE_ATTACH:'):
            self.attach_result.emit(json.loads(message[len('ZYGOTE_ATTACH:'):]))
            return
        if message.startswith('ZYGOTE_SEEN:'):
            self.seen_result.emit(json.loads(message[len('ZYGOTE_SEEN:'):]))
            return
        super().javaScriptConsoleMessage(level, message, line, source)

    def __init__(self, profile, parent=None):
        super().__init__(profile, parent)
        self.pick = None                                  # the file the next file chooser gets (set by Send ZIP, used once)
        self.microphone_host = ''                         # the host of the ticked chat address when "Use microphone" is ticked; '' = the microphone is refused
        if hasattr(self, 'permissionRequested'):
            self.permissionRequested.connect(self.refuse_permission)

    def arm(self, path):
        self.pick = path
        self.armed_changed.emit(path)

    def chooseFiles(self, mode, old_files, accepted_types):
        if self.pick is not None:
            path, self.pick = self.pick, None
            self.armed_changed.emit(None)
            self.heard.emit(f'The page asked for a file: Zygote gave {Path(path).name}')
            return [str(path)]
        self.heard.emit(f'The page asked for a file (no ZIP is armed: press {SEND_ZIP_LABEL} first)')
        return super().chooseFiles(mode, old_files, accepted_types)

    def refuse_permission(self, permission):
        """Only the microphone, only for the ticked chat address and only while "Use microphone" is ticked, is granted (the page's own voice button then turns it on).
        Camera, location and everything else: never given."""
        kind = permission.permissionType()
        name = kind.name
        host = permission.origin().host()
        if kind == permission.PermissionType.MediaAudioCapture and self.microphone_host and host == self.microphone_host:
            self.heard.emit(f'The page asked for the microphone: given ({host})')
            permission.grant()
            return
        self.heard.emit(f'The page asked for permission ({name}, {host or "unknown page"}): not given')
        permission.deny()


class ChatZoom(QObject):
    """Ctrl + wheel over the chat page zooms the chat page and nothing else; the size is kept per project (core zoom 'chat'; a page factor)."""
    SMALLEST = 0.25
    LARGEST = 5.0

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Wheel and event.modifiers() & Qt.ControlModifier and isinstance(watched, QWidget) and self.view.isAncestorOf(watched):
            self.step(1 if event.angleDelta().y() > 0 else -1)
            return True
        return False

    def step(self, direction):
        self.view.setZoomFactor(min(self.LARGEST, max(self.SMALLEST, round(self.view.zoomFactor() + 0.1 * direction, 2))))

    def close(self):
        QApplication.instance().removeEventFilter(self)


class ChatbotPanel(QWidget):
    """The bar, the ready line and the chat page. The owner puts it into the Chatbot tab (a window shell around it is parked in app\\parked\\chatbot_window\\)."""
    log_line = Signal(str)                            # a line for the Zygote log tab only (no toast)
    heard = Signal(str)
    working = Signal(str)                             # Build ZIP has started: its own toast (the result has another)
    closed = Signal()

    def __init__(self, main, project, url):
        super().__init__(None)
        self.main = main
        self.project = Path(project)
        self.url = url
        self.waiting = None                                # the downloaded ZIP that waits for the Get ZIP press
        self.card_version = None                           # the version on the chat's newest ZIP card (the page tells it), None when there is no card
        self.hello_due = False                             # a new chatbot was connected: the hello is typed once its page has loaded
        self.shut = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.bar = ToolRow()                               # the grey bar every bottom tab has; the owner puts it in the row under the tab names
        self.get_button = QPushButton(GET_ZIP_LABEL)
        self.get_button.setToolTip(GET_ZIP_TIP)
        self.build_button = QPushButton(BUILD_MODE_LABEL)
        self.build_button.setToolTip(BUILD_MODE_TIP)
        self.send_button = QPushButton(SEND_ZIP_LABEL)
        self.send_button.setToolTip(SEND_ZIP_TIP)
        self.update_button = QPushButton(UPDATE_CORE_LABEL)
        self.update_button.setToolTip(UPDATE_CORE_TIP)
        self.chatbot_list = QComboBox()
        self.chatbot_list.setToolTip(CHATBOT_LIST_TIP)
        self.chatbot_list.setFixedHeight(ToolRow.button_height())
        self.chatbot_list.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.auto_box = QCheckBox('Auto install')
        self.auto_box.setToolTip(AUTO_INSTALL_TIP)
        self.auto_box.setChecked(core.chatbot_auto_install(self.project))
        self.send_box = QCheckBox('Auto send')
        self.send_box.setToolTip(AUTO_SEND_TIP)
        self.send_box.setChecked(core.chatbot_auto_send(self.project))
        self.send_hint = LitHint(self.send_button)                # 83: the callout above the lit Send ZIP button (hover only) replaces the 82 label
        self.get_hint = LitHint(self.get_button)                  # 84: every yellow button has its bubble
        self.update_hint = LitHint(self.update_button)
        self.bar_buttons = (self.get_button, self.build_button, self.send_button, self.update_button)      # the building buttons on the left, the most used first; Update core is on its own
        self.bar.add_widget(self.chatbot_list)                # the project's chatbots: far left (Paste email is only in the right-click menu)
        self.bar.add_gap()
        for button, picture in zip(self.bar_buttons[:3], BAR_PICTURES):
            button.setIcon(QIcon(str(core.SYSTEM_ASSETS / picture)))        # hand-drawn pictures (app\\assets), word beside each
            high = ToolRow.button_height() - 2 * ICON_MARGIN                 # Z 2.19.61: as big as the button allows (the bar keeps its height)
            button.setIconSize(QSize(round(high * ICON_RATIO), high))
            button.setFixedHeight(ToolRow.button_height())                    # a bigger picture never makes the button (or the bar) taller
            self.bar.add_button(button)
            self.bar.add_gap()                                                 # the same gap after each building button
        self.bar.add_gap()                                                     # a double gap (this one and the last) before Update core
        self.update_button.setIcon(QIcon(str(core.SYSTEM_ASSETS / UPDATE_PICTURE)))      # 83: the Z with the down arrow: the core comes DOWN into the project
        high = ToolRow.button_height() - 2 * ICON_MARGIN
        self.update_button.setIconSize(QSize(round(high * ICON_RATIO), high))
        self.update_button.setFixedHeight(ToolRow.button_height())
        self.bar.add_button(self.update_button)              # yellow when the core is behind
        self.bar.add_stretch()
        self.bar.add_widget(self.auto_box)
        self.bar.add_widget(self.send_box)
        self.storage = core.chatbot_folder(self.project)
        (self.storage / 'downloads').mkdir(parents=True, exist_ok=True)
        self.profile = QWebEngineProfile(f'zygote-chatbot-{abs(hash(str(self.project)))}')      # no parent: it is deleted after its page (release_profile)
        PROFILES.append(self.profile)
        self.profile.setPersistentStoragePath(str(self.storage / 'profile'))
        self.profile.setCachePath(str(self.storage / 'cache'))
        self.profile.setDownloadPath(str(self.storage / 'downloads'))
        self.page = ChatbotPage(self.profile, self)
        self.page.destroyed.connect(functools.partial(release_profile, self.profile))      # the profile ends only after its page, however the page ends
        if core.chatbot_microphone(self.project):
            self.page.microphone_host = QUrl(url).host()
        self.view = ChatbotView(self)
        self.view.setPage(self.page)
        self.setup = ChatbotSetup(self.project)               # black, with the one button: shown while there is no chat address (or Select chatbot was chosen)
        self.setup.heard.connect(self.say)
        self.setup.connected.connect(self.connect_address)
        self.setup.cancelled.connect(self.back_to_chat)
        self.holder = QWidget()
        self.stack = QStackedLayout(self.holder)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.view)
        self.stack.addWidget(self.setup)
        layout.addWidget(self.holder, 1)
        self.stack.setCurrentWidget(self.view if url else self.setup)
        self.chat_zoom = ChatZoom(self.view)
        self.build_button.clicked.connect(self.build_mode)
        self.page.build_result.connect(self.build_mode_done)
        self.page.zip_state.connect(self.card_seen)
        self.page.card_result.connect(self.card_pressed)
        self.page.typed_result.connect(self.typed)
        self.page.attach_result.connect(self.attach_done)
        self.page.seen_result.connect(self.attach_seen)
        self.send_reason_told = None                          # the reason Send ZIP was last lit for (None: not looked at yet, so the first look is silent)
        self.sending = None                                   # the ZIP Send ZIP is giving the page now (None: not sending)
        self.after_typing = None                              # what to do when the page says the words are in its box (set by whoever typed)
        self.send_button.clicked.connect(self.send_zip)
        self.get_button.clicked.connect(lambda: self.get_pressed(False))
        self.update_button.clicked.connect(self.update_pressed)
        self.chatbot_list.activated.connect(self.chatbot_picked)
        self.page.follow_state.connect(self.follow_changed)
        self.following = core.chatbot_follow(self.project)
        self.refresh_chatbot_list()
        self.refresh_core_state()
        self.project_watcher = ProjectWatcher(self.project, self)       # Z 2.19.80: a change in the project's files lights Send ZIP (see refresh_send_light)
        self.project_watcher.changed.connect(self.refresh_send_light)
        self.project_watcher.problem.connect(self.main.say)
        self.auto_box.toggled.connect(self.auto_changed)
        self.send_box.toggled.connect(self.send_changed)
        self.page.heard.connect(self.say)
        self.page.loadStarted.connect(lambda: self.say('Page: loading ...'))
        self.page.loadFinished.connect(lambda ok: self.say('Page: loaded' if ok else 'Page: did not load'))
        self.page.loadFinished.connect(self.page_loaded)
        self.page.titleChanged.connect(lambda title: self.say(f'Page title: {title}'))
        self.profile.downloadRequested.connect(self.download_requested)
        self.page.urlChanged.connect(self.url_changed)
        self.fell_back = False

    saved_zoom = 1.0                                          # set by the owner (MainWindow.open_chatbot) from the project's kept zoom before start()

    def select_chatbot(self):
        """Right-click > Select chatbot: the picker shows over the same black. Cancel (when a chat page is behind) goes back to it."""
        self.setup.reset(True, can_cancel=bool(self.url))
        self.stack.setCurrentWidget(self.setup)

    def open_downloads(self):
        """Right-click > Open Downloads folder: the project's downloads folder (made if it is not there yet) in the file manager."""
        folder = core.downloads_folder(self.project)
        folder.mkdir(parents=True, exist_ok=True)
        core.open_folder(folder)

    def back_to_chat(self):
        self.stack.setCurrentWidget(self.view)

    def connect_address(self, url, new):
        """The picker kept an address: the page takes the tab and loads it. A chatbot the project did not have before gets the hello when its page has loaded (a chatbot the
        project already had never does: its saved address is the only sign that it is connected)."""
        self.url = url
        self.fell_back = False
        self.hello_due = bool(new)
        if core.chatbot_microphone(self.project):
            self.page.microphone_host = QUrl(url).host()
        self.say(f'Connected to {url}')
        self.stack.setCurrentWidget(self.view)
        self.refresh_chatbot_list()
        self.start()

    def refresh_chatbot_list(self):
        """The drop list on the bar: the project's chatbots (the first is the active one), then Add a chatbot..."""
        self.chatbot_list.blockSignals(True)
        self.chatbot_list.clear()
        for one in core.chatbots(self.project):
            self.chatbot_list.addItem(core.chatbot_name(one['url']), one['url'])
        self.chatbot_list.setCurrentIndex(0 if self.chatbot_list.count() else -1)
        self.chatbot_list.addItem(ADD_CHATBOT, '')
        self.chatbot_list.blockSignals(False)

    def chatbot_picked(self, index):
        """The drop list: Add a chatbot... opens the picker; a chatbot of the project opens the chat address saved for it (no hello: it is already connected)."""
        url = self.chatbot_list.itemData(index)
        if not url:
            self.refresh_chatbot_list()
            self.select_chatbot()
            return
        core.add_chosen_chatbot(self.project, url)
        self.connect_address(url, False)

    def refresh_core_state(self):
        """Update core is yellow while this project's core copy is not the installed Zygote's version (the same check that offers the update when a project opens)."""
        behind = self.project != core.ZYGOTE_ROOT and core.core_version(self.project) != core.installed_version()
        self.update_button.setProperty('behind', 'true' if behind else 'false')
        self.update_button.style().unpolish(self.update_button)
        self.update_button.style().polish(self.update_button)
        self.update_button.updateGeometry()                        # the yellow style is bold, so wider: the bar lays the button out again (it kept the width of the plain text and cut the first letter)
        self.update_hint.set_reason(UPDATE_CALLOUT if behind else '')
        self.update_button.setVisible(behind)                      # Z 2.19.79: the button is there only while the core is behind; Project > Update project's core is always there
        self.refresh_send_light()                                  # the chat's core may now differ from the project's (or no longer)
        return behind

    def refresh_send_light(self):
        """Send ZIP is lit (yellow) while the chat is behind: nothing was ever sent, the core is newer than the chat's, or files changed since the last send. The hover then says why, and
        a toast says it when the reason is new. Called by the watcher, by the window coming back, after an install, an Update core and a send."""
        if self.shut:
            return
        behind = core.chat_behind(self.project)
        reason = core.send_reason(behind)
        self.send_button.setProperty('ready', 'true' if reason else 'false')
        self.send_button.style().unpolish(self.send_button)
        self.send_button.style().polish(self.send_button)
        self.send_button.setToolTip(SEND_ZIP_TIP + (f'\n{reason}' if reason else ''))
        self.send_hint.set_reason(core.send_callout(behind) if reason else '')
        if reason and self.send_reason_told is not None and reason != self.send_reason_told:
            self.say(reason)
        self.send_reason_told = reason or ''

    def update_pressed(self):
        """Update core: the SAME single path as Project > Update project's core (same question, same toasts, the core version named). Nothing is sent: sending is Send ZIP's."""
        self.main.update_core()
        self.refresh_core_state()

    def start(self):
        """Load the chat page (after the owner has connected `heard`, so the first messages are heard). No address yet: the black page with its one button shows instead."""
        if not self.url:
            self.say('no chat address is ticked yet. Click the message in the Chatbot tab to choose one.')
            return
        self.say(f'Opened {self.url}')
        self.view.setZoomFactor(self.saved_zoom)
        self.view.load(QUrl(self.url))

    # ---- what Zygote hears and says ---------------------------------------------------------------------------------
    def say(self, text):
        """Tell the owner (a toast and a Log line). The bar itself shows no text."""
        self.heard.emit(text)

    # ---- Send ZIP -------------------------------------------------------------------------------------------------------
    def send_zip(self):
        """Send ZIP: the chatbot gets the project as it is NOW. The last ZIP is used only when nothing in the project is newer than it; otherwise (or with no ZIP yet) a fresh one is made first.
        Z 2.19.80: the line is typed, then the ZIP is put into the page's file input, and only when the page shows the ZIP does Enter get pressed (Auto send)."""
        path = core.last_zip(self.project)
        if path is None or core.zip_is_stale(self.project):
            path = self.main.make_zip_quiet()
        self.sending = path
        self.page.arm(path)                                   # the page's own chooser, if it opens one, still gets this ZIP
        words = core.send_words(self.project, core.chat_behind(self.project))
        self.log_line.emit(f'Send ZIP line: {words}')      # 83: the exact line that is typed goes in the Zygote log (one line per send), so what the chat was told can be checked
        self.type_words(words, self.bootstrap_typed)      # the line says why this ZIP comes: a cold start, the core, the files

    def bootstrap_typed(self, typed):
        """The Send ZIP line is in the page's box. Next the ZIP goes into the page. No box = the chat is not signed in."""
        if not typed:
            self.sending = None
            self.say(NOT_SIGNED_IN)
            return
        self.attach_zip(self.sending)

    def attach_zip(self, path):
        """Give the page the ZIP (base64 into the attach script). The answer comes as attach_done."""
        script = ATTACH_SCRIPT.replace('__NAME__', json.dumps(path.name)).replace('__DATA__', json.dumps(base64.b64encode(path.read_bytes()).decode('ascii')))
        self.page.runJavaScript(script)

    def attach_done(self, result):
        """The page said what it found. Attached: Enter waits for the page to show the ZIP (attach_seen) when Auto send is on. Not attached: loud, nothing is pressed, the line stays in the box."""
        if not result.get('attached'):
            self.page.arm(self.sending)
            self.sending = None
            self.say(f'The ZIP could not be put into the page: {result.get("inputs", 0)} file inputs found {result.get("accepts", [])}, attach-like buttons {result.get("buttons", [])}. '
                     'The Send ZIP line is in the chat\'s box and was NOT sent: no ZIP is attached.')
            return
        self.page.arm(None)
        core.record_sent(self.project)                         # the chat holds the project as it is now: Send ZIP is dark until something changes
        self.refresh_send_light()
        if self.send_box.isChecked():
            self.say(f'The ZIP {self.sending.name} was given to the page. Waiting for the page to show it, then Enter is pressed.')
        else:
            self.say(f"The ZIP {self.sending.name} was given to the page and the Send ZIP line is in the chat's box: read it and press Enter.")
            self.sending = None

    def attach_seen(self, result):
        """The page shows the ZIP's name: Enter is pressed now (Auto send), never before."""
        if self.sending is None or not self.send_box.isChecked():
            return
        self.sending = None
        self.view.setFocus()
        self.press_enter()
        self.say('The Send ZIP line and the ZIP were sent to your chatbot.')

    # ---- words typed into the page's box ----------------------------------------------------------------------------------
    def type_words(self, text, then, host='', wait=False):
        """Type words into the box the page has in front (Enter is never pressed here). `then(bool)` is told whether it worked."""
        self.after_typing = then
        script = TYPE_SCRIPT.replace('__TEXT__', json.dumps(text)).replace('__HOST__', json.dumps(host)).replace('__WAIT__', 'true' if wait else 'false')
        self.view.setFocus()
        self.page.runJavaScript(script)

    def typed(self, result):
        then, self.after_typing = self.after_typing, None
        if then is not None:
            then(bool((result or {}).get('typed')))

    def introduce(self):
        """The hello and the introduction go into the page's box, to be read (right-click: Introduce Zygote)."""
        texts = core.chatbot_texts()
        self.type_words(f'{texts["hello"]} {texts["introduction"]}', self.introduced_typed)

    def introduced_typed(self, typed):
        self.say('The hello and the introduction are in the page\'s box: read them and press Send.' if typed else f'The page has no box for the introduction. {NO_BOX_HINT}')

    def first_connection(self):
        """A chatbot new to the project was connected (see connect_address): after its page has loaded, the hello and the introduction wait in its box. Nothing is kept
        about it: the project's saved chat address is what says it is connected."""
        host = QUrl(self.url).host()
        if not host:
            return
        texts = core.chatbot_texts()
        self.type_words(f'{texts["hello"]} {texts["introduction"]}', self.first_typed, host=host, wait=True)

    def first_typed(self, typed):
        if typed:
            self.say('First connection: the hello and the introduction are in the page\'s box. Read them and press Send.')

    def toggle_follow(self):
        """Right-click > Auto-scroll: follow the newest text or not (the choice is kept for the project; on by default). Scrolling up pauses it until the bottom is reached."""
        on = not self.following
        core.set_chatbot_follow(self.project, on)
        self.following = on
        self.page.runJavaScript(FOLLOW_SET_SCRIPT.replace('__ON__', 'true' if on else 'false'))
        self.say(f'Auto-scroll: {"ON" if on else "OFF"}')

    def follow_changed(self, state):
        """The page says Auto-scroll is following, or paused because the reader scrolled up."""
        self.following = bool((state or {}).get('on'))

    def go_bottom(self):
        self.page.runJavaScript(GO_BOTTOM_SCRIPT)

    # ---- Paste email -------------------------------------------------------------------------------------
    def ask_email(self):
        """The one-time box when this computer has no email yet. The text typed, or '' when it was cancelled. Tests replace this."""
        text, ok = QInputDialog.getText(self, 'Chatbot: email', 'There is no email in Settings.\nType your email here.\nTo change it later, go to Project settings > Chatbot settings.')
        return text.strip() if ok else ''

    def paste_email(self):
        """Paste email: the email of this computer's settings, read now, typed into the box the page has in front. None saved: the box asks, saves it, then types it."""
        email = core.chatbot_email(self.project)
        if not email:
            email = self.ask_email()
            if not email:
                self.say('No email typed: nothing pasted.')
                return
            try:
                core.set_chatbot_email(self.project, email)
            except core.ZygoteError as error:
                self.say(str(error))
                return
        self.view.setFocus()
        self.page.runJavaScript(f'document.execCommand("insertText", false, {json.dumps(email)});')
        self.say(f'Email pasted: {email}')

    # ---- Paste and send / Paste clipboard (Z 2.19.89) ----------------------------------------------------------------------
    def paste_clipboard(self):
        """Paste clipboard: the text on the clipboard goes into the box the page has in front, with no click into it and no Enter."""
        self.paste_text(self.clipboard_pasted)

    def paste_and_send(self):
        """Paste and send: the same, then Enter (one step, like Build ZIP)."""
        self.paste_text(self.clipboard_sent)

    def paste_text(self, done):
        """The one path of both: the clipboard's text is typed into the page's box; the page answers (typed or not) to `done`."""
        text = QApplication.clipboard().text()
        if not text.strip():
            self.say('The clipboard has no text: nothing was pasted.')
            return
        self.view.setFocus()
        self.page.runJavaScript(f'document.execCommand("insertText", false, {json.dumps(text)});', done)

    def clipboard_pasted(self, typed):
        self.say('Clipboard pasted.' if typed else f"Could not type into the page's box. Nothing was pasted. {NO_BOX_HINT}")

    def clipboard_sent(self, typed):
        if not typed:
            self.say(f"Could not type into the page's box. Nothing was sent. {NO_BOX_HINT}")
            return
        self.view.setFocus()                                     # the keyboard goes to the page, where the box has the cursor: Enter lands in it
        self.press_enter()
        self.say('Clipboard pasted and sent.')

    # ---- Build ZIP ----------------------------------------------------------------------------------------------------------
    def build_mode(self):
        """Build ZIP: one press stops the voice conversation (when the page's stop control is found), types the words into the page's box and presses Enter."""
        self.view.setFocus()
        self.working.emit(f'{BUILD_MODE_LABEL}: working ... (the page is being told to stop and send)')
        script = BUILD_MODE_SCRIPT.replace('__CONFIG__', json.dumps(self.finder_config('stop', 'press'))).replace('__TEXT__', json.dumps(BUILD_MODE_TEXT))
        self.page.runJavaScript(script)                      # the page answers with its console message (an event of the page: no waiting here)

    def finder_config(self, kind, act):
        """What the page's finder gets: the clues of data\\chat_clues.json for this kind of control, and what to do with the match (highlight or press)."""
        clues = core.chat_clues()
        return {'kind': kind, 'act': act, 'spec': clues['kinds'].get(kind), 'press_at': clues['press_at']}

    def build_mode_done(self, found):
        """The page's answer: ONE toast tells the whole result (it replaces the held "working" toast). A stop control that was not found is said in the same toast."""
        found = found or {}
        notes = []
        if not found.get('stopped'):
            if found.get('found'):
                notes.append(f'the stop control is not a sure match (score {found.get("score")}): it is highlighted, press it yourself')
            else:
                notes.append(BUILD_MODE_STOP_NOT_FOUND)
        if not found.get('typed'):
            self.say(" ".join(notes + ["Could not type into the page's box. Nothing was sent.", NO_BOX_HINT]))
            return
        self.view.setFocus()                                     # the keyboard goes to the page, where the box has the cursor: Enter lands in it
        self.press_enter()
        extra = f' ({"; ".join(notes)})' if notes else ''
        self.say(f'{BUILD_MODE_LABEL}: done. "{BUILD_MODE_TEXT}" was sent{extra}')

    def press_enter(self):
        """A real Enter key press for the page (key down, key up), sent to the widget that has the keyboard."""
        target = self.view.focusProxy() or self.view
        for kind in (QEvent.KeyPress, QEvent.KeyRelease):
            QApplication.sendEvent(target, QKeyEvent(kind, Qt.Key_Return, Qt.NoModifier, '\r'))

    # ---- downloads --------------------------------------------------------------------------------------------------------
    def download_requested(self, request):
        """The page offers a download: it goes to the chatbot folder (the old file of the same name is replaced), and the web view's own messages tell when it is done."""
        name = request.downloadFileName() or 'download'
        folder = self.storage / 'downloads' if Path(name).suffix.lower() == '.zip' else core.downloads_folder(self.project)      # 82: a ZIP is for the install (chatbot folder); any other file goes to the project's downloads folder
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).unlink(missing_ok=True)
        request.setDownloadDirectory(str(folder))
        request.setDownloadFileName(name)
        request.isFinishedChanged.connect(lambda request=request: self.download_finished(request))
        self.say(f'Download started: {name}')
        request.accept()

    def download_finished(self, request):
        if not request.isFinished():
            return
        name = request.downloadFileName()
        path = Path(request.downloadDirectory()) / name
        if request.state() != QWebEngineDownloadRequest.DownloadCompleted:
            self.say(f'Download did not finish: {name}')
            return
        self.say(f'Download finished: {name}')
        if path.suffix.lower() != '.zip':
            self.say(f'{name} saved in downloads')
            return
        self.waiting = path
        if self.auto_box.isChecked():
            self.get_pressed(True)
        else:
            self.say(f'{name} arrived: press {GET_ZIP_LABEL}.')

    def card_seen(self, state):
        """The page tells the version on its newest ZIP card (or none). The card is NEWER than the project's version = Get ZIP lights up and the card is outlined in yellow; the same,
        older or unreadable = dark. The comparison reads the project's version now (nothing is remembered but the card's words)."""
        self.card_version = (state or {}).get('version')
        self.show_card_state(say=True)

    def card_is_newer(self):
        theirs, mine = core.version_key(self.card_version), core.version_key(core.read_version(self.project))
        return theirs is not None and mine is not None and theirs > mine

    def show_card_state(self, say=False):
        """Light and outline follow the comparison. Called when the page tells a card and after an install (the project's version changed)."""
        ready = self.card_is_newer()
        self.set_get_ready(ready)
        self.get_button.setToolTip(f'{self.card_version} is ready to install. The project has {core.read_version(self.project)}.' if ready else GET_ZIP_TIP)       # the tooltip names the version it will get
        self.page.runJavaScript(CARDS_WANT_SCRIPT.replace('__HOW__', 'yellow' if ready else 'none'))
        if ready and say:
            self.say(f'The newest ZIP card ({self.card_version}) is newer than the project ({core.read_version(self.project)}): press {GET_ZIP_LABEL}.')

    def card_pressed(self, result):
        """The card's download button was drawn late (after the mouse-over Zygote sent) and has been pressed."""
        self.say(f'Pressed the Download button of the ZIP card ({(result or {}).get("words", "")}).')

    def set_get_ready(self, ready):
        self.get_button.setProperty('ready', 'true' if ready else 'false')
        self.get_button.style().unpolish(self.get_button)
        self.get_button.style().polish(self.get_button)
        self.get_button.updateGeometry()                           # bold when lit: wider, the same way
        self.get_hint.set_reason(GET_CALLOUT if ready else '')

    def get_pressed(self, automatic=False):
        """Get ZIP (never grey): a finished ZIP is installed (asked once, see ask_install); with none waiting the page is searched for the newest download button, and
        with Auto install ticked that button is pressed (the download then installs by itself: one press). A ZIP of the version the project already has is not installed."""
        path = self.waiting
        if path is None or not path.is_file():
            self.find_download()                                 # the page is asked now: what it told earlier may be old
            return
        if self.is_up_to_date(path):
            self.waiting = None
            self.say(f'You are already up to date on the latest Zygote ({core.read_version(self.project)}): nothing was installed.')
            return
        if not automatic and not self.auto_box.isChecked() and not self.install_agreed():
            self.say('Install cancelled: the ZIP stays waiting.')
            return
        self.main.guarded(lambda: self.main.install_downloaded(path, automatic))
        if not path.is_file():                                   # taken in: the file was used up
            self.waiting = None
        self.show_card_state()                                   # the project's version may be another now: the light and the outline follow

    def is_up_to_date(self, path):
        """The downloaded ZIP carries the very version the project has now."""
        try:
            return core.inspect_zip(path)['version'] == core.read_version(self.project)
        except core.ZygoteError:
            return False                                         # a ZIP that cannot be read goes to the install, which says why

    def install_agreed(self):
        """The question before an install by hand: Yes or No, and a tick to remember (Yes then turns Auto install on, so the question is not asked again)."""
        box = QMessageBox(self)
        box.setWindowTitle(GET_ZIP_LABEL)
        box.setText(INSTALL_ASK)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        remember = QCheckBox(INSTALL_REMEMBER)
        box.setCheckBox(remember)
        agreed = box.exec() == QMessageBox.Yes
        if agreed and remember.isChecked():
            self.auto_box.setChecked(True)                       # auto_changed saves it and says "Auto install: ON"
        return agreed

    def find_download(self):
        """No ZIP is waiting: the page is asked now what its newest ZIP card says (what it told before may be old). Python decides with the ONE compare (card_is_newer rules); the page only
        reads. A page with no such card gets a toast and nothing is touched: no other control of the page is ever outlined or pressed."""
        self.page.runJavaScript(CARDS_LOOK_SCRIPT, self.card_found)

    def card_found(self, answer):
        found = json.loads(answer) if answer else {}
        if not found.get('found'):
            self.say(GET_NO_CARD)
            return
        self.card_version = found.get('version')
        if not self.card_is_newer():
            self.say(f'You are already up to date on the latest Zygote ({core.read_version(self.project)}): the newest ZIP card is {self.card_version}.')
            return
        self.set_get_ready(True)
        self.page.runJavaScript(CARDS_WANT_SCRIPT.replace('__HOW__', 'green'))                  # this card is the one being taken: green
        auto = self.auto_box.isChecked()
        self.page.runJavaScript(CARDS_GO_SCRIPT.replace('__AUTO__', 'true' if auto else 'false'), self.card_taken)

    def card_taken(self, answer):
        found = json.loads(answer) if answer else {}
        if found.get('pressed'):
            self.say(f'Pressed the Download button of the newest ZIP card ({found.get("words")}). The install follows when the file arrives.')
        elif found.get('control'):
            control = found['control']
            self.say(f'Found the Download button of the newest ZIP card ({found.get("words")}), label "{control.get("label")}", score {control.get("score")}, but it was not pressed: it is outlined in orange, press it yourself.')
            self.log_line.emit(f'Download control found: label="{control.get("label")}" score={control.get("score")} sure={control.get("sure")}')
        elif found.get('waiting'):
            for line in found.get('controls') or ['(the card holds no control at all)']:
                self.log_line.emit(f'ZIP card control: {line}')                     # the Log shows what the card really holds, so the real Download can be told
            self.say(f'No Download button in the newest ZIP card ({found.get("words")}) yet. Zygote sent the mouse-over and presses the button the moment it shows. If it never shows, press it yourself: the card is outlined in green.')
        else:
            self.say(f'The newest ZIP card ({found.get("words")}) is outlined in green: press its download. (Auto install is off.)')

    def auto_changed(self, on):
        core.set_chatbot_auto_install(self.project, on)
        self.say('Auto install: ' + ('ON' if on else 'OFF'))

    def send_changed(self, on):
        core.set_chatbot_auto_send(self.project, on)
        self.say('Auto send: ' + ('ON' if on else 'OFF'))

    # ---- the page's address -----------------------------------------------------------------------------------------------
    def url_changed(self, url):
        """The page moved to another address: a chat page of the same site becomes the saved address of this project (sign-in and other pages never do)."""
        address = url.toString()
        if self.url and core.chat_address_ok(self.url, address) and core.set_chosen_chatbot_url(self.project, address):
            self.url = address
            self.heard.emit(f'Saved chat address: {address}')

    def page_loaded(self, ok):
        """The page's own scripts start (follow the bottom; the first-connection words). The saved address did not load: the front page of the same site opens instead, once, and the Log says so."""
        if ok:
            self.page.runJavaScript(FOLLOW_SCRIPT)
            self.page.runJavaScript(cards_script(core.read_version(self.project)))
            self.page.runJavaScript(FOLLOW_SET_SCRIPT.replace('__ON__', 'true' if core.chatbot_follow(self.project) else 'false'))
            if self.hello_due:
                self.hello_due = False
                self.first_connection()
        if ok or self.fell_back:
            return
        start = QUrl(self.url).resolved(QUrl('/'))
        if start == QUrl(self.url):
            return
        self.fell_back = True
        self.say(f'The saved chat address did not load: the front page {start.toString()} opens instead.')
        self.view.load(start)

    # ---- closing ----------------------------------------------------------------------------------------------------------
    def close_for_zygote(self):
        """Zygote (or another project) ends this panel: the project's record keeps it "open", so a normal start opens it again."""
        self.shutdown(False)

    def close_by_person(self):
        """The person closed the tab: it stays closed at the next start."""
        self.shutdown(True)

    def shutdown(self, person_closed):
        if self.shut:
            return
        self.shut = True
        self.chat_zoom.close()
        if person_closed:
            core.set_chatbot_open(self.project, False)
        self.hide()                                              # nothing paints a page that has no page any more
        self.page.blockSignals(True)                             # whatever the page or the profile still says is not heard any more (a late "did not load" must not load anything)
        self.profile.blockSignals(True)
        self.view.setPage(None)                                  # the page first, then the profile (it follows when the page is gone, see release_profile): the web engine's helper processes end with them
        self.page.destroyed.connect(functools.partial(bury, self))
        self.page.deleteLater()
        self.closed.emit()
