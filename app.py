import hmac
from collections import defaultdict
from datetime import date, timedelta
from urllib.parse import urlparse

import pandas as pd
import streamlit as st

from calendar_view import camp_calendar
from store import get_store

st.set_page_config(page_title="Summer Camp Planner", page_icon=":material/camping:", layout="wide")
st.html("<style>.stMainBlockContainer{padding-top:3rem;max-width:1200px}</style>")


def passcode_ok():
    try:
        code = st.secrets.get("passcode")
    except FileNotFoundError:
        code = None
    if not code or st.session_state.get("unlocked"):
        return True
    st.title("Summer Camp Planner")
    with st.form("unlock"):
        typed = st.text_input("Passcode", type="password")
        if st.form_submit_button("Open planner", type="primary"):
            if hmac.compare_digest(typed.encode(), str(code).encode()):
                st.session_state.unlocked = True
                st.rerun()
            st.error("That passcode isn't right. Ask whoever sent you the link.")
    return False


if not passcode_ok():
    st.stop()

store = get_store()


# ---------- data ----------
@st.cache_data(ttl=5, show_spinner=False)
def load():
    return {t: store.all(f"camp_{t}") for t in ("camps", "sessions", "kids", "signups")}


def changed(message=None):
    load.clear()
    if message:
        st.session_state.toast = message


data = load()
camps = {c["id"]: c for c in sorted(data["camps"], key=lambda c: c["name"].lower())}
kids = {k["id"]: k for k in sorted(data["kids"], key=lambda k: (k["family"].lower(), k["name"].lower()))}
sessions = {}
by_camp = defaultdict(list)
for s in sorted(data["sessions"], key=lambda s: (s["start_date"], s["end_date"])):
    s = {**s, "start": date.fromisoformat(s["start_date"]), "end": date.fromisoformat(s["end_date"])}
    sessions[s["id"]] = s
    by_camp[s["camp_id"]].append(s)
roster = defaultdict(list)
signed = {(x["session_id"], x["kid_id"]) for x in data["signups"]}
for kid_id in kids:
    for sid in sessions:
        if (sid, kid_id) in signed:
            roster[sid].append(kid_id)


def kid_label(kid_id):
    k = kids.get(kid_id)
    return f"{k['name']} ({k['family']})" if k else "Removed"


def kid_names(sid):
    return ", ".join(kid_label(k) for k in roster[sid])


def date_label(s):
    a, b = s["start"], s["end"]
    if a == b:
        return f"{a:%a, %b} {a.day}"
    return f"{a:%b} {a.day} to {b:%b} {b.day}" if a.month != b.month else f"{a:%b} {a.day} to {b.day}"


def camp_facts(camp):
    """The standalone fields that are filled in, as (label, text) pairs."""
    opens = camp["registration_opens"]
    if opens:
        d = date.fromisoformat(opens)
        opens = f"{d:%a, %b} {d.day}, {d.year}"
    facts = [("Registration opens", opens), ("Ages", camp["ages"]),
             ("Hours", camp["hours"]), ("Location", camp["location"])]
    return [(label, text) for label, text in facts if text]


def plain(text):
    """Escape typed-in text so Markdown shows it exactly as entered."""
    return "".join("\\" + c if c in r"\`*_{}[]()#+-.!|<>$:~" else c for c in text)


def clean_link(raw):
    """Return a usable http(s) link, '' if blank, or None if it isn't a web address."""
    raw = raw.strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    try:
        p = urlparse(raw)
        ok = p.scheme in ("http", "https") and "." in (p.hostname or "") and " " not in raw
    except ValueError:
        ok = False
    return raw if ok else None


# ---------- camp form (add and edit) ----------
def default_start():
    today = date.today()
    year = today.year + (today.month > 8)
    d = max(date(year, 6, 15), today)
    return d + timedelta(days=-d.weekday() % 7)


def camp_form(prefix, camp=None):
    existing = by_camp[camp["id"]] if camp else []
    rows_key = f"{prefix}_rows"
    if rows_key not in st.session_state:
        st.session_state[rows_key] = [s["id"] for s in existing] or ["new0"]
    rows = st.session_state[rows_key]

    name = st.text_input("Camp name", camp["name"] if camp else "", max_chars=200, key=f"{prefix}_name")
    left, right = st.columns(2)
    location = left.text_input("Location", camp["location"] if camp else "", max_chars=200,
                               key=f"{prefix}_location")
    ages = right.text_input("Age range", camp["ages"] if camp else "", max_chars=200,
                            key=f"{prefix}_ages", placeholder="6 to 10, or grades K to 5")
    hours = left.text_input("Hours", camp["hours"] if camp else "", max_chars=200,
                            key=f"{prefix}_hours", placeholder="9am to 3pm")
    # Set through session state, with value=None, so a saved date can still be cleared.
    opens_key = f"{prefix}_opens"
    if opens_key not in st.session_state:
        saved = camp and camp["registration_opens"]
        st.session_state[opens_key] = date.fromisoformat(saved) if saved else None
    opens = right.date_input("Registration opens", None, format="MM/DD/YYYY", key=opens_key)
    details = st.text_area(
        "Details", camp["details"] if camp else "", max_chars=5000, key=f"{prefix}_details",
        placeholder="Cost, what to bring, anything else worth knowing",
    )
    link = st.text_input("Sign-up link", camp["link"] if camp else "", key=f"{prefix}_link",
                         placeholder="https://")

    st.markdown("**Dates available**")
    st.caption("Add one date range per week or session, so kids can be slotted into each one.")
    picked, previous = [], None
    for i, row in enumerate(rows):
        old = sessions.get(row)
        if old:
            value = (old["start"], old["end"])
        elif previous:  # same length, next free week
            a, b = previous
            shift = timedelta(days=7 * ((b - a).days // 7 + 1))
            value = (a + shift, b + shift)
        else:
            value = (default_start(), default_start() + timedelta(days=4))
        left, right = st.columns([5, 1], vertical_alignment="bottom")
        got = left.date_input(f"Session {i + 1}", value, format="MM/DD/YYYY", key=f"{prefix}_d_{row}")
        picked.append((row, got))
        if len(got) == 2:
            previous = got
        if len(rows) > 1 and right.button("", icon=":material/close:", key=f"{prefix}_x_{row}",
                                          help="Remove this session"):
            rows.remove(row)
            st.rerun(scope="fragment" if camp else "app")
    if st.button("Add another session", icon=":material/add:", key=f"{prefix}_more"):
        st.session_state[f"{prefix}_n"] = st.session_state.get(f"{prefix}_n", 0) + 1
        rows.append(f"new{st.session_state[f'{prefix}_n']}")
        st.rerun(scope="fragment" if camp else "app")
    dropped = [s for s in existing if s["id"] not in rows and roster[s["id"]]]
    if dropped:
        st.warning("Saving will also take these kids off the removed dates: "
                   + "; ".join(f"{date_label(s)}: {plain(kid_names(s['id']))}" for s in dropped))

    if not st.button("Save changes" if camp else "Add camp", type="primary", key=f"{prefix}_save"):
        return False
    url = clean_link(link)
    problems = []
    if not name.strip():
        problems.append("Enter a camp name.")
    if url is None:
        problems.append("The sign-up link doesn't look like a web address. Check it or leave it blank.")
    if any(len(d) != 2 for _, d in picked):
        problems.append("Pick both a first and last day for each session. For a one-day camp, click the day twice.")
    if problems:
        for p in problems:
            st.error(p)
        return False

    record = {"name": name.strip(), "details": details.strip(), "link": url,
              "location": location.strip(), "ages": ages.strip(), "hours": hours.strip(),
              "registration_opens": opens.isoformat() if opens else None}
    if camp:
        camp_id = camp["id"]
        store.update("camp_camps", camp_id, record)
        for s in existing:
            if s["id"] not in rows:
                store.delete("camp_sessions", id=s["id"])
    else:
        camp_id = store.insert("camp_camps", record)
    for row, (a, b) in picked:
        dates = {"start_date": a.isoformat(), "end_date": b.isoformat()}
        if row in sessions:
            store.update("camp_sessions", row, dates)
        else:
            store.insert("camp_sessions", {"camp_id": camp_id, **dates})
    clear_form(prefix)
    changed(f"Saved {plain(record['name'])}")
    return True


def clear_form(prefix):
    for k in [k for k in st.session_state if str(k).startswith(prefix + "_")]:
        del st.session_state[k]


# ---------- camp dialog ----------
def save_roster(sid, before, key):
    now = set(st.session_state[key])
    for kid_id in now - before:
        store.add_signup(sid, kid_id)
    for kid_id in before - now:
        store.delete("camp_signups", session_id=sid, kid_id=kid_id)
    changed()


def camp_dialog(camp_id):
    camp = camps[camp_id]
    prefix = f"edit{camp_id}"
    if st.session_state.get("editing") == camp_id:
        if camp_form(prefix, camp):
            st.session_state.editing = None
            st.rerun()
        if st.button("Cancel", key="cancel_edit"):
            st.session_state.editing = None
            clear_form(prefix)
            st.rerun(scope="fragment")
        return

    if facts := camp_facts(camp):
        st.markdown("  \n".join(f"**{label}:** {plain(text)}" for label, text in facts))
    if camp["details"]:
        st.text(camp["details"])
    if camp["link"]:
        st.link_button("Go to sign-up page", camp["link"], icon=":material/open_in_new:")

    st.markdown("**Who's interested?**")
    if not kids:
        st.info("Add your kids in the Kids tab first, then come back to slot them in.")
    fresh = defaultdict(set)
    for x in load()["signups"]:
        fresh[x["session_id"]].add(x["kid_id"])
    for s in by_camp[camp_id]:
        current = {k for k in fresh[s["id"]] if k in kids}
        # The key follows the saved roster, so a friend's change replaces a stale picker.
        key = f"roster_{s['id']}_{'-'.join(map(str, sorted(current)))}"
        st.multiselect(
            date_label(s), list(kids), [k for k in kids if k in current], format_func=kid_label,
            key=key, placeholder="Choose kids", disabled=not kids,
            on_change=save_roster, args=(s["id"], current, key),
        )

    st.divider()
    left, right = st.columns(2)
    if left.button("Edit camp", icon=":material/edit:", width="stretch"):
        st.session_state.editing = camp_id
        clear_form(prefix)
        st.rerun(scope="fragment")
    with right.popover("Delete camp", icon=":material/delete:", width="stretch"):
        st.write("This removes the camp and its kids list for everyone. It can't be undone.")
        if st.button("Delete for everyone", type="primary"):
            store.delete("camp_camps", id=camp_id)
            changed(f"Deleted {plain(camp['name'])}")
            st.rerun()


# ---------- page ----------
st.title("Summer Camp Planner")
if not store.shared:
    st.warning("Practice mode: entries are saved only on this computer until the shared database is connected.")
if msg := st.session_state.pop("toast", None):
    st.toast(msg, icon=":material/check:")

open_camp = None
tab_cal, tab_camps, tab_kids, tab_add = st.tabs(["Calendar", "All camps", "Kids", "Add a camp"])

with tab_cal:
    if not camps:
        st.info("No camps yet. Use the Add a camp tab to enter the first one.")
    else:
        st.caption("Click a camp to see details and slot in your kids.")
    color = {cid: i for i, cid in enumerate(sorted(camps))}
    events = [
        {"camp_id": s["camp_id"], "name": camps[s["camp_id"]]["name"], "start": s["start_date"],
         "end": s["end_date"], "kids": kid_names(s["id"]), "color": color[s["camp_id"]]}
        for s in sessions.values() if s["camp_id"] in camps
    ]
    upcoming = [s["start"] for s in sessions.values() if s["end"] >= date.today()]
    first = max(min(upcoming), date.today()) if upcoming else default_start()
    open_camp = camp_calendar(events, f"{first:%Y-%m}")

with tab_camps:
    if not camps:
        st.info("No camps yet. Use the Add a camp tab to enter the first one.")
    for cid, camp in camps.items():
        with st.container(border=True):
            left, right = st.columns([4, 1], vertical_alignment="center")
            left.markdown(f"**{plain(camp['name'])}**")
            if facts := camp_facts(camp):
                left.caption("  \n".join(f"{label}: {plain(text)}" for label, text in facts))
            for s in by_camp[cid]:
                left.text(f"{date_label(s)}: {kid_names(s['id']) or 'no kids yet'}")
            if right.button("View and add kids", key=f"open_{cid}", width="stretch"):
                open_camp = cid

with tab_kids:
    with st.form("add_kid", clear_on_submit=True):
        a, b, c = st.columns([2, 2, 1], vertical_alignment="bottom")
        kid = a.text_input("Kid's first name or nickname", max_chars=80)
        family = b.text_input("Parent's first name", max_chars=80)
        if c.form_submit_button("Add kid", type="primary", width="stretch"):
            kid, family = kid.strip(), family.strip()
            taken = {(k["name"].lower(), k["family"].lower()) for k in kids.values()}
            if not kid or not family:
                st.error("Enter both the kid's name and the parent's name.")
            elif (kid.lower(), family.lower()) in taken:
                st.error(f"{plain(kid)} ({plain(family)}) is already on the list.")
            else:
                store.insert("camp_kids", {"name": kid, "family": family})
                changed(f"Added {plain(kid)}")
                st.rerun()
    st.caption("Anyone with the link can see these names, so skip last names.")

    if kids and sessions:
        st.subheader("Who's where, week by week")
        weeks = sorted({
            s["start"] - timedelta(days=s["start"].weekday()) + timedelta(days=7 * i)
            for s in sessions.values()
            for i in range(((s["end"] - s["start"]).days + s["start"].weekday()) // 7 + 1)
        })
        table = {}
        for kid_id in kids:
            table[kid_label(kid_id)] = [
                ", ".join(dict.fromkeys(
                    camps[s["camp_id"]]["name"] for sid, s in sessions.items()
                    if kid_id in roster[sid] and s["start"] <= w + timedelta(days=6) and s["end"] >= w
                )) for w in weeks
            ]
        cols = [f"{w:%b} {w.day}" + (f", {w.year}" if w.year != weeks[0].year else "") for w in weeks]
        st.dataframe(pd.DataFrame.from_dict(table, orient="index", columns=cols), width="stretch")
        st.caption("Each column is the week starting that Monday. Two camps in one box means the kid is in both that week.")
    if kids:
        with st.expander("Remove a kid"):
            gone = st.selectbox("Kid", list(kids), format_func=kid_label, index=None,
                                placeholder="Choose a kid")
            if st.button("Remove from every camp", disabled=gone is None):
                store.delete("camp_kids", id=gone)
                changed(f"Removed {plain(kid_label(gone))}")
                st.rerun()

with tab_add:
    if camp_form("add"):
        st.rerun()

if open_camp in camps:
    st.session_state.editing = None
    title = plain(camps[open_camp]["name"])
    st.dialog(title, width="medium", on_dismiss="rerun")(camp_dialog)(open_camp)
