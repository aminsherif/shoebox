import { $, h, api, toast, busy, captionField, dateFields, nameFields } from './common.js';
const token = location.pathname.split('/')[2], headers = { 'X-Review-Token': token }, pic = u => `${u}&k=${token}`;

function ask(p, names, canFix) {
  const f = p.fix || p, img = h('img', { src: pic(p.view), alt: p.caption || 'An old family photo', loading: 'lazy' });
  if (!canFix) return h('article.ask', {}, img, h('div.stack', {}, h('h2', {}, p.date[0].toUpperCase() + p.date.slice(1)), h('p', { style: 'font-family:var(--hand)' }, p.caption || 'No caption yet'), h('p', {}, p.people.join(', ') || 'No names yet')));
  const when = dateFields(f), who = nameFields(f.people, names), words = captionField({ value: f.caption }).el, note = h('textarea', { rows: 2, maxLength: 500, value: p.fix?.note || '' }), state = h('p.soft', { role: 'status' }, p.fix ? 'You have told us about this one. Thank you.' : '');
  const send = h('button.main', { onclick: () => busy(send, async () => { const me = $('#me').value; try { localStorage.setItem('who', me); } catch { } await api('/api/review/fix', { photo_id: p.id, who: me, ...when.get(), caption: words.value, people: who.get(), note: note.value }, { headers }); state.textContent = 'Thank you. That’s saved.'; toast('Thank you. That’s saved.'); }) }, 'Send this');
  return h('article.ask', {}, img, h('div.stack', {}, p.question && h('p.say', {}, 'Shoebox wonders: ' + p.question), when.el, h('label', {}, 'What is happening?', words), who.el, h('label', {}, 'Anything else you remember', note), send, state));
}
try {
  const s = await api('/api/review/photos', undefined, { headers }); let who = ''; try { who = localStorage.getItem('who') || ''; } catch { }
  $('#sub').textContent = s.can_fix ? 'Fix any year, name or caption that is wrong. This is your own copy, so you can’t break anything. Skip the ones you don’t know.' : 'This page is for looking. If a year or a name is wrong, please tell the person who sent you the link.';
  $('#photos').append(...[s.can_fix && h('label', { style: 'max-width:420px;margin-top:26px' }, 'Your name', h('input', { id: 'me', value: who, maxLength: 60, autocomplete: 'name' })), ...s.photos.map(p => ask(p, s.names, s.can_fix))].filter(Boolean));
} catch (e) { $('#sub').textContent = e.message; }
