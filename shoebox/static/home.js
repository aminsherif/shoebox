// What a visitor can try without signing in: the sample timeline and the safety proof. None of it touches the owner's Box.
import { $, h, fill, api, toast, busy } from './common.js';

// ---- the judges' strip -------------------------------------------------------------------------------------------

$('#judge-off').onclick = () => { document.documentElement.dataset.judge = 'off'; try { localStorage.setItem('shoebox-judge', 'off'); } catch { } };
const openProof = () => { if (location.hash === '#proof') $('#proof details').open = true; };
addEventListener('hashchange', openProof); openProof();
document.querySelector('.judge a[href="#proof"]').addEventListener('click', () => $('#proof details').open = true);      // also when the address already ends in #proof

// ---- one line in a file ------------------------------------------------------------------------------------------

const put = (text, lines) => {                              // a line for the same name is replaced, and a new one goes under Births
  const all = text.split('\n');
  for (const l of lines) { const who = l.slice(0, l.lastIndexOf(':') + 1), at = all.findIndex(x => x.startsWith(who)); if (at >= 0) all[at] = l; else all.splice(all.indexOf('## Births') + 1, 0, l); }
  return all.join('\n');
};
const count = (n, one, more) => `${n} ${n === 1 ? one : more}`;

function card(p) {
  const now = p.change === 'clash' ? h('p.say.warn', {}, `No longer fits. ${p.why}`) : p.after ? h('div', {}, h('div.found', {}, h('del', {}, p.before), ' ', p.after), h('p.soft', {}, p.why)) : h('div.found', {}, p.before);
  const right = p.after ? p.holds : p.held;
  return h('article.ripple', { className: p.change ? 'ripple hit' : 'ripple' }, h('img', { src: p.thumb, alt: '' }), h('div.stack', { style: 'gap:6px' }, h('b', {}, p.caption), p.who.length > 0 && h('p.soft', {}, `In the photo: ${p.who.join(', ')}.`), now,
    p.change !== 'clash' && h('p', { className: right ? 'good' : 'bad' }, `${right ? '✓ Fits' : '✗ Misses'} the real date: ${p.known}`)));
}

async function ripple() {
  const el = $('#ripple-try'), s = await api('/api/ripple'), file = h('textarea.file', { value: s.text, rows: 11, spellcheck: false, maxLength: 4000, ariaLabel: 'Family timeline.md, a sample you can edit' });
  const diff = h('div'), out = h('div', { role: 'status' }), photos = h('div.stack', {}, s.photos.map(card)); let turn = 0, soon;
  const yes = h('button.main', { disabled: true, onclick: () => busy(yes, async () => {
    const r = await api('/api/ripple', { was: s.text, text: file.value, approve: true }), wide = r.photos.filter(p => p.change === 'widened').length, clash = r.photos.filter(p => p.change === 'clash').length;
    fill(photos, [...r.photos, ...s.photos.filter(p => !r.photos.some(q => q.id === p.id))].map(card));
    fill(out, h('p.tally', {}, h('b', {}, `${r.narrowed} of ${r.checked} dates narrowed`), wide > 0 && h('b', {}, `${count(wide, 'range', 'ranges')} reopened`), clash > 0 && h('b', {}, `${count(clash, 'photo', 'photos')} no longer fit${clash === 1 ? 's' : ''}`), h('span', {}, '0 AI calls'), h('span', {}, `${r.ms} ms`), h('span', {}, '$0.00')));
  }) }, 'Approve & re-date (0 AI calls)');
  const preview = async () => {
    const mine = ++turn; fill(out); fill(photos, s.photos.map(card));
    if (file.value === s.text) { yes.disabled = true; return fill(diff, h('p.soft', {}, 'No changes yet. Press an edit above, or type in the file.')); }
    try {
      const r = await api('/api/ripple', { was: s.text, text: file.value }); if (mine !== turn) return;
      yes.disabled = !r.changes.length;
      fill(diff, h('pre.diff', { ariaLabel: 'What changed in the file' }, r.diff.map(l => h('span', { className: { '+': 'add', '-': 'cut' }[l[0]] || '' }, l || ' '))), !r.changes.length && h('p.soft', {}, 'No year changed, so there is nothing to check again.'));
    } catch (e) { if (mine === turn) { yes.disabled = true; fill(diff, h('p.say.warn', {}, e.message)); } }
  };
  file.addEventListener('input', () => { yes.disabled = true; clearTimeout(soon); soon = setTimeout(preview, 300); });
  const set = t => { file.value = t; clearTimeout(soon); return preview(); };
  fill(el, h('div.two', {}, h('div.stack', {}, h('div.chips', {}, s.presets.map(p => h('button', { onclick: () => set(put(s.text, p.lines)) }, p.label)), h('button', { onclick: () => set(s.text) }, 'Start again')), h('label', {}, 'Family timeline.md', file), diff, h('div.row', {}, yes)), h('div.stack', {}, out, photos)));
  preview();
}
ripple().catch(e => fill($('#ripple-try'), h('p.say.warn', {}, e.message)));

// ---- the safety proof --------------------------------------------------------------------------------------------

async function proof() {
  const r = await fetch('/demo/safety-proof.log'); if (!r.ok) throw new Error('There is no saved proof to show right now.');
  const lines = (await r.text()).trimEnd().split('\n'), ok = lines.filter(l => /^  ok /.test(l)).length;
  $('#proof-count').textContent = `${count(ok, 'check', 'checks')} passed`;
  fill($('#proof-log'), h('div.log', {}, lines.map(l => /^  ok /.test(l) ? h('p.good', {}, `✓ ok  ${l.slice(4).trim()}`) : h('p', { className: /^\S/.test(l) ? 'head' : 'soft' }, l.trim()))));
}
proof().catch(e => fill($('#proof-log'), h('p.say.warn', {}, e.message)));
