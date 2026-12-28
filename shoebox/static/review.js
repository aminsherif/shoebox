import { $, h, api, toast, busy, captionField, dateFields, nameFields } from './common.js';
const TRY = location.pathname === '/try/grandma', token = location.pathname.split('/')[2], headers = { 'X-Review-Token': token }, pic = u => TRY ? u : `${u}&k=${token}`;
const years = v => v.date_to ? `${v.date_from} to ${v.date_to}` : v.date_from || 'no year';

function ask(p, names, canFix) {
  const f = p.fix || p, img = h('img', { src: pic(p.view), alt: p.caption || 'An old family photo', loading: 'lazy' });
  if (!canFix) return h('article.ask', {}, img, h('div.stack', {}, h('h2', {}, p.date[0].toUpperCase() + p.date.slice(1)), h('p', { style: 'font-family:var(--hand)' }, p.caption || 'No caption yet'), h('p', {}, p.people.join(', ') || 'No names yet')));
  const when = dateFields(f), who = nameFields(f.people, names), words = captionField({ value: f.caption }).el, note = h('textarea', { rows: 2, maxLength: 500, value: p.fix?.note || '' }), state = h('p.soft', { role: 'status' }, p.fix ? 'You have told us about this one. Thank you.' : '');
  const send = h('button.main', { onclick: () => TRY ? show() : busy(send, async () => { const me = $('#me').value; try { localStorage.setItem('who', me); } catch { } await api('/api/review/fix', { photo_id: p.id, who: me, ...when.get(), caption: words.value, people: who.get(), note: note.value }, { headers }); state.textContent = 'Thank you. That’s saved.'; toast('Thank you. That’s saved.'); }) }, 'Send this');
  const show = () => {                                      // the sample page: nothing leaves this browser
    const now = when.get(), rows = [[years(p), years(now)], [p.caption, words.value.trim()], ['', who.get().join(', ')]].filter(([a, b]) => a !== b), said = note.value.trim();
    state.className = 'say'; state.replaceChildren(...rows.length || said ? [h('div', {}, 'This is what the owner would see, to accept or dismiss:'), ...rows.map(([a, b]) => h('div.change', {}, a && h('del', {}, a), a && ' ', h('ins', {}, b || 'nothing'))), said && h('div', { style: 'font-family:var(--hand)' }, `“${said}”`)].filter(Boolean) : ['Change the year or the caption first, then send it.']);
  };
  return h('article.ask', {}, img, h('div.stack', {}, p.question && h('p.say', {}, 'Shoebox wonders: ' + p.question), when.el, h('label', {}, 'What is happening?', words), who.el, h('label', {}, 'Anything else you remember', note), send, state));
}
try {
  const s = await api(TRY ? '/api/try/grandma' : '/api/review/photos', undefined, { headers }); let who = ''; try { who = localStorage.getItem('who') || ''; } catch { }
  $('#sub').textContent = TRY ? 'This is a sample of the page Grandma gets, with public domain photos. Try fixing one. Nothing you type is sent or saved.' : s.can_fix ? 'Fix any year, name or caption that is wrong. This is your own copy, so you can’t break anything. Skip the ones you don’t know.' : 'This page is for looking. If a year or a name is wrong, please tell the person who sent you the link.';
  const f = TRY && s.proof, box = f?.box && f.undo?.original_unchanged && f.duplicate === 409;                    // an older proof knew only Gemini and Tigris
  const made = f && h('p', { style: 'margin-top:14px' }, `This page is only a sample. A real copy of Shoebox was tested on ${new Date(f.at).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })}: it asked for ${box && f.pinecone ? 'Gemini, Tigris, Box and Pinecone, and all four' : box ? 'Gemini, Tigris and Box, and all three' : 'Gemini and Tigris, and both'} refused it. ${box ? 'On the main computer, an Undo of an empty batch left an untouched original in Box exactly as it was, and Box refused a second file with the same name (409). ' : ''}`, h('a', { href: '/demo/safety-proof.log' }, 'See the log'));
  $('#photos').append(...[TRY && h('p', { style: 'margin-top:26px' }, h('a', { href: '/' }, 'Back to Shoebox')), made, s.can_fix && !TRY && h('label', { style: 'max-width:420px;margin-top:26px' }, 'Your name', h('input', { id: 'me', value: who, maxLength: 60, autocomplete: 'name' })), ...s.photos.map(p => ask(p, s.names, s.can_fix))].filter(Boolean));
} catch (e) { $('#sub').textContent = e.message; }
