// Live totals, page search and the current-section mark. The page is complete without this file.
const $ = id => document.getElementById(id);
const main = $('content');

const ROUTES = {books: 'Answered from the books', links: 'Answered by following records', guide: 'Page help', knowledge: 'Guide passage alone', model: 'Answered by a model', guard: 'Safety refusals', none: 'Not understood'};
fetch('/api/public/status', {credentials: 'omit'}).then(r => r.ok ? r.json() : Promise.reject(r.status)).then(s => {
  const show = n => n === null ? 'under 5' : Number(n).toLocaleString('en');
  const rows = [['Database', s.database === 'ok' ? `OK, ${s.database_ms} ms` : 'Down'], ['Running version', s.commit], ['Guide passages', s.guide_passages]];
  if (s.model_calls !== 0) rows.push(['Model attempts with a response', `${show(s.model_calls_ok)} of ${show(s.model_calls)}`]);
  if (s.model_median_ms !== null) rows.push(['Median model time', `${(s.model_median_ms / 1000).toFixed(1)} s`]);
  for (const [key, label] of Object.entries(ROUTES)) if (key in s.answers_by_route) rows.push([label, show(s.answers_by_route[key])]);
  $('live-text').textContent = `Answer totals for the last ${s.period_days} days across the whole service. Model figures cover at most the latest 1,000 attempts, not answer accuracy. Updated every five minutes.`;
  for (const [label, value] of rows) {
    const box = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd');
    dt.textContent = label; dd.textContent = value;
    box.append(dt, dd); $('live-figures').append(box);
  }
}).catch(() => { $('live-text').textContent = 'The service did not answer just now. It may be starting; reload in a minute.'; });

// Search hides the sections that do not match. A section runs from one heading to the next.
const sections = [];
for (const node of [...main.children]) {
  if (node.matches('h1,h2[id],h3[id]')) sections.push({head: node, nodes: []});
  if (sections.length) sections.at(-1).nodes.push(node);
}
$('find').addEventListener('input', event => {
  const words = event.target.value.toLowerCase().split(/\s+/).filter(Boolean);
  let shown = 0;
  for (const s of sections) {
    const text = s.nodes.map(n => n.textContent).join(' ').toLowerCase();
    const hit = words.every(w => text.includes(w));
    for (const n of s.nodes) n.hidden = !hit;
    shown += hit;
  }
  $('found').textContent = words.length ? `${shown} of ${sections.length} sections match.` : '';
});

const links = new Map([...document.querySelectorAll('nav a')].map(a => [a.hash.slice(1), a]));
const watch = new IntersectionObserver(seen => {
  for (const entry of seen) if (entry.isIntersecting) {
    for (const a of links.values()) a.removeAttribute('aria-current');
    links.get(entry.target.id)?.setAttribute('aria-current', 'true');
  }
}, {rootMargin: '-90px 0px -75% 0px'});
for (const id of links.keys()) if ($(id)) watch.observe($(id));

$('print').hidden = false;
$('print').addEventListener('click', () => print());
