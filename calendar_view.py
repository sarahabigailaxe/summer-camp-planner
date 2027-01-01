"""Monday-to-Friday month calendar with clickable camp bars. Names are set with textContent, never as HTML."""
import streamlit as st

CSS = """
:host, .cal { font-family: var(--st-font); color: var(--st-text-color); }
.bar { display:flex; align-items:center; gap:8px; margin-bottom:12px; }
.bar h3 { margin:0 auto 0 4px; font-size:1.35rem; font-weight:650; }
button { font:inherit; color:inherit; cursor:pointer; }
button:focus-visible { outline:2px solid var(--st-primary-color); outline-offset:1px; }
.nav { border:1px solid #c9dad8; background:#fff; border-radius:8px; min-width:40px; height:40px; }
.nav:hover { border-color:var(--st-primary-color); }
.grid { border:1px solid #d5e2e0; border-radius:10px; overflow:hidden; }
.week { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); position:relative;
  border-top:1px solid #d5e2e0; min-height:86px; padding-bottom:8px; align-content:start; row-gap:3px; }
.head { min-height:0; padding:0; border-top:0; background:var(--st-secondary-background-color); }
.head span { padding:7px 8px; font-size:.8rem; }
.bg { grid-row:1 / span 60; border-left:1px solid #e6eeed; position:absolute; inset:0 auto 0 auto; }
.num { grid-row:1; padding:5px 8px 2px; font-size:.8rem; font-variant-numeric:tabular-nums; z-index:1; }
.out { opacity:.45; }
.today { color:var(--st-primary-color); font-weight:750; text-decoration:underline; text-underline-offset:3px; }
.ev { z-index:1; margin:0 3px; padding:4px 8px; border:0; border-radius:6px; text-align:left;
  min-width:0; line-height:1.25; color:#16302f; }
.ev:hover { filter:brightness(.95); }
.ev b, .ev small { display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.ev b { font-size:.84rem; font-weight:650; } .ev small { font-size:.77rem; }
.ev.l { border-top-left-radius:0; border-bottom-left-radius:0; margin-left:0; }
.ev.r { border-top-right-radius:0; border-bottom-right-radius:0; margin-right:0; }
.none { margin:12px 2px 0; font-size:.9rem; }
@media (max-width:600px) { .head span,.num { padding-left:5px; } .ev { padding:4px 5px; margin:0 1px; } }
"""

JS = """
const COLORS = ['#BFE3DF','#FFD98A','#C9D8FA','#F8C4BC','#D3E8A8','#E3CDF3','#FBCBA0','#B9E1F5'];
const DAY = 86400000;
const el = (tag, cls, text) => { const n = document.createElement(tag);
  if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
const parse = s => { const [y,m,d] = s.split('-').map(Number); return Date.UTC(y, m-1, d); };

export default function ({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.cal');
  if (!root._month) root._month = data.start;
  const events = data.events.map(e => ({ ...e, a: parse(e.start), b: parse(e.end) }));

  const draw = () => {
    const [y, m] = root._month.split('-').map(Number);
    const first = Date.UTC(y, m-1, 1), last = Date.UTC(y, m, 0);
    const fmt = (t, o) => new Date(t).toLocaleDateString('en-US', { timeZone:'UTC', ...o });
    root.replaceChildren();

    const bar = el('div', 'bar');
    bar.append(el('h3', '', fmt(first, { month:'long', year:'numeric' })));
    [[-1,'\\u2039','Previous month'],[1,'\\u203a','Next month']].forEach(([step, sign, label]) => {
      const b = el('button', 'nav', sign); b.setAttribute('aria-label', label);
      b.onclick = () => { const d = new Date(Date.UTC(y, m-1+step, 1));
        root._month = d.toISOString().slice(0,7); draw();
        root.querySelector(`[aria-label="${label}"]`).focus(); };
      bar.append(b);
    });
    root.append(bar);

    const grid = el('div', 'grid'), head = el('div', 'week head');
    ['Mon','Tue','Wed','Thu','Fri'].forEach(d => head.append(el('span', '', d)));
    grid.append(head);
    const now = new Date(), today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
    for (let w = first - (new Date(first).getUTCDay()+6)%7*DAY; w <= last; w += 7*DAY) {
      const week = el('div', 'week'), end = w + 4*DAY;
      if (end < first) continue;  // the month starts on a weekend
      for (let i = 0; i < 5; i++) {
        const t = w + i*DAY;
        if (i) { const line = el('div', 'bg'); line.style.left = `${i*100/5}%`; week.append(line); }
        const n = el('span', 'num' + (t < first || t > last ? ' out' : '') + (t === today ? ' today' : ''),
          new Date(t).getUTCDate());
        n.style.gridColumn = i+1; week.append(n);
      }
      const lanes = [];
      events.filter(e => e.a <= end && e.b >= w).sort((p,q) => p.a-q.a || q.b-p.b).forEach(e => {
        const c1 = Math.max(0, (e.a-w)/DAY), c2 = Math.min(4, (e.b-w)/DAY);
        let lane = lanes.findIndex(x => x < c1); if (lane < 0) lane = lanes.length;
        lanes[lane] = c2;
        const b = el('button', 'ev' + (e.a < w - 2*DAY ? ' l' : '') + (e.b > end + 2*DAY ? ' r' : ''));
        b.style.cssText = `grid-column:${c1+1}/${c2+2};grid-row:${lane+2};background:${COLORS[e.color % COLORS.length]}`;
        b.append(el('b', '', e.name), el('small', '', e.kids || 'No kids yet'));
        b.title = `${e.name}: ${e.kids || 'no kids yet'}`;
        b.onclick = () => setTriggerValue('picked', e.camp_id);
        week.append(b);
      });
      grid.append(week);
    }
    root.append(grid);
    if (!events.some(e => e.a <= last && e.b >= first))
      root.append(el('p', 'none', 'No camps in this month.'));
  };
  draw();
}
"""

_calendar = st.components.v2.component(
    "camp_calendar", html='<div class="cal"></div>', css=CSS, js=JS
)


def camp_calendar(events, start_month):
    """Draw the calendar; returns the camp id just clicked, or None."""
    return _calendar(
        data={"events": events, "start": start_month},
        key="camp_calendar",
        on_picked_change=lambda: None,
    ).picked
