// "Record a voice note": tap to start, tap to stop. Nothing leaves the browser from here. review.js sends the recording with the answer.
import { h, fill } from './common.js';
const KINDS = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'], MOST = 60, clock = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
let stopOther = () => { };

// `about` is the line under the button. `load` fetches the recording she sent before, if there is one. get() gives the new recording, 'kept' for
// the one from before, or null.
export function recorder({ about, load, onchange = () => { } }) {
  const kind = window.MediaRecorder && navigator.mediaDevices?.getUserMedia && (KINDS.find(k => MediaRecorder.isTypeSupported(k)));
  let got = null, url = '', rec = null, ticking = 0;
  const state = h('p', { role: 'status' }), time = h('span.time', { ariaHidden: 'true' }), player = h('div.player');
  const word = h('span'), button = h('button.record', { type: 'button', onclick: () => rec ? rec.stop() : start() }, h('span.dot', { ariaHidden: 'true' }), word, time);
  const label = () => { word.textContent = rec ? 'Stop' : got ? 'Record it again' : 'Record a voice note'; button.classList.toggle('on', !!rec); player.hidden = !!rec; if (!rec) time.textContent = ''; };
  const show = (blob, said) => {
    URL.revokeObjectURL(url); url = blob ? URL.createObjectURL(blob) : ''; state.textContent = said;
    fill(player, blob && [h('audio', { controls: true, src: url, ariaLabel: 'Your voice note' }), h('button', { type: 'button', onclick: () => { got = null; show(null, 'Removed.'); button.focus(); onchange(); } }, 'Remove it')]); label();
  };
  async function start() {
    stopOther(); button.disabled = true; let mic;
    try { mic = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { state.textContent = e.name === 'NotFoundError' ? 'I can’t find a microphone. You can type instead.' : 'I’m not allowed to use the microphone. Please allow it in your browser, or type instead.'; return; } finally { button.disabled = false; }
    const parts = [], began = Date.now(), mine = rec = new MediaRecorder(mic, { mimeType: kind, audioBitsPerSecond: 48000 }), stop = () => mine.state !== 'inactive' && mine.stop();
    const tick = () => { const s = Math.min(MOST, Math.floor((Date.now() - began) / 1000)); time.textContent = `${clock(s)} of ${clock(MOST)}`; if (s >= MOST) stop(); };
    mine.ondataavailable = e => e.data.size && parts.push(e.data); mine.onerror = stop; stopOther = stop;
    mine.onstop = () => {
      clearInterval(ticking); mic.getTracks().forEach(t => t.stop()); rec = null; if (stopOther === stop) stopOther = () => { }; const b = new Blob(parts, { type: kind.split(';')[0] });
      if (b.size < 400) { state.textContent = 'I didn’t hear anything. Please try again.'; return label(); }      // what was there before stays
      got = b; show(b, 'Got it. Listen to it if you like, then press “Send this”.'); onchange();
    };
    player.querySelector('audio')?.pause(); mine.start(); state.textContent = 'I’m listening. Press Stop when you are done.'; label(); tick(); ticking = setInterval(tick, 250);
  }
  label(); if (load) load().then(b => { if (!got && !rec) { got = 'kept'; show(b, 'This is the voice note you sent.'); } }, () => { if (!got) { got = 'kept'; state.textContent = 'You sent a voice note. I can’t play it right now.'; label(); } });
  return { el: h('div.voice', {}, kind ? button : h('p.soft', {}, 'This browser can’t record, but typing works just as well.'), h('p.soft', {}, about), state, player), get: () => got, busy: () => !!rec, stop: () => rec?.stop(), kept: () => got === 'kept', sent: () => { if (got) { got = 'kept'; state.textContent = 'Sent, with your answer.'; } } };
}
