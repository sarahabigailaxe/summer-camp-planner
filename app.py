from collections import defaultdict
from datetime import date, datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from accounts import MIN_PASSWORD, account_menu, make_hash, sign_in_page
from calendar_view import camp_calendar
from store import get_store

st.set_page_config(page_title="Summer Camp Planner", page_icon=":material/camping:", layout="wide")
st.html("<style>.stMainBlockContainer{padding-top:3rem;max-width:1200px}</style>")


store = get_store()
if "parent_id" not in st.session_state:
    sign_in_page(store)
    st.stop()


# ---------- data ----------
@st.cache_data(ttl=5, show_spinner=False)
def load():
    return {t: store.all(f"camp_{t}") for t in ("camps", "sessions", "parents", "kids", "signups")}


def changed(message=None):
    load.clear()
    if message:
        st.session_state.toast = message


data = load()
camps = {c["id"]: c for c in sorted(data["camps"], key=lambda c: c["name"].lower())}
parents = {p["id"]: p for p in sorted(data["parents"], key=lambda p: p["name"].lower())}
if st.session_state.parent_id not in parents:  # just joined, or removed by the owner
    load.clear()
    data = load()
    parents = {p["id"]: p for p in sorted(data["parents"], key=lambda p: p["name"].lower())}
    if st.session_state.parent_id not in parents:
        st.session_state.clear()
        st.rerun()
me = parents[st.session_state.parent_id]
is_owner = st.session_state.get("owner", False)
kids = {
    k["id"]: {**k, "family": parents[k["parent_id"]]["name"]}
    for k in sorted(data["kids"], key=lambda k: k["name"].lower()) if k["parent_id"] in parents
}
kids = dict(sorted(kids.items(), key=lambda item: item[1]["family"].lower()))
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


def can_manage(kid_id):
    """Parents manage their own kids; the owner manages everyone's."""
    return kid_id in kids and (is_owner or kids[kid_id]["parent_id"] == me["id"])


def kid_name_problem(name, parent_id, kid_id=None):
    name = name.strip()
    if not name:
        return "Enter a name."
    if any(k["parent_id"] == parent_id and k["name"].lower() == name.lower() and k["id"] != kid_id
           for k in kids.values()):
        return f"{plain(name)} is already on the list."
    return None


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


def today():
    return datetime.now(ZoneInfo("America/New_York")).date()


def registration(camp):
    """(sort key, badge color, text). Open camps first, then by opening date, unposted last."""
    opens = camp["registration_opens"] and date.fromisoformat(camp["registration_opens"])
    if camp["registration_open"] or (opens and opens < today()):
        return (0, opens or date.min), "green", "Registration open now"
    if not opens:
        return (2, date.max), "gray", "Registration date not posted"
    if opens == today():
        return (1, opens), "green", f"Registration opens today, {opens:%b} {opens.day}"
    year = f", {opens.year}" if opens.year != today().year else ""
    return (1, opens), "orange", f"Registration opens {opens:%a, %b} {opens.day}{year}"


def registration_badge(camp):
    _, color, text = registration(camp)
    return f":{color}-badge[**{text}**]"


def camp_facts(camp):
    """The standalone fields that are filled in, as (label, text) pairs."""
    facts = [("Ages", camp["ages"]), ("Hours", camp["hours"]), ("Location", camp["location"])]
    return [(label, text) for label, text in facts if text]


def season_summary(camp_sessions, count=True):
    """Join back-to-back sessions into one range, allowing for a weekend or Monday holiday."""
    runs = []
    for s in camp_sessions:
        if runs and (s["start"] - runs[-1]["end"]).days <= 4:
            runs[-1]["end"] = max(runs[-1]["end"], s["end"])
        else:
            runs.append({"start": s["start"], "end": s["end"]})
    n = len(camp_sessions)
    return ", ".join(date_label(r) for r in runs) + (f" ({n} sessions)" if count and n > 1 else "")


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
    already_open = right.checkbox("Registration is already open",
                                  bool(camp and camp["registration_open"]), key=f"{prefix}_isopen")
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
        # Removing saved dates also drops kids from them, so only the owner can.
        if len(rows) > 1 and (is_owner or not old) and right.button("", icon=":material/close:", key=f"{prefix}_x_{row}",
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
              "registration_opens": opens.isoformat() if opens else None,
              "registration_open": already_open}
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
    now, before = ({k for k in group if can_manage(k)} for group in (now, before))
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

    st.markdown(registration_badge(camp))
    if facts := camp_facts(camp):
        st.markdown("  \n".join(f"**{label}:** {plain(text)}" for label, text in facts))
    if camp["details"]:
        st.text(camp["details"])
    if camp["link"]:
        st.link_button("Go to sign-up page", camp["link"], icon=":material/open_in_new:")

    st.markdown("**Who's interested?**")
    mine = [k for k in kids if can_manage(k)]
    if not mine:
        st.info("Add your kids in the My kids tab first, then come back to slot them in.")
    fresh = defaultdict(set)
    for x in load()["signups"]:
        fresh[x["session_id"]].add(x["kid_id"])
    for s in by_camp[camp_id]:
        current = {k for k in fresh[s["id"]] if k in kids}
        # The key follows the saved roster, so a friend's change replaces a stale picker.
        key = f"roster_{s['id']}_{'-'.join(map(str, sorted(current)))}"
        st.multiselect(
            date_label(s), mine, [k for k in mine if k in current], format_func=kid_label,
            key=key, placeholder="Choose kids" if is_owner else "Choose your kids", disabled=not mine,
            on_change=save_roster, args=(s["id"], current, key),
        )
        if others := [kid_label(k) for k in kids if k in current and k not in mine]:
            st.caption(f"Also interested: {plain(', '.join(others))}")

    st.divider()
    left, right = st.columns(2)
    if left.button("Edit camp", icon=":material/edit:", width="stretch"):
        st.session_state.editing = camp_id
        clear_form(prefix)
        st.rerun(scope="fragment")
    if not is_owner:
        return
    with right.popover("Delete camp", icon=":material/delete:", width="stretch"):
        st.write("This removes the camp and its kids list for everyone. It can't be undone.")
        if st.button("Delete for everyone", type="primary"):
            store.delete("camp_camps", id=camp_id)
            changed(f"Deleted {plain(camp['name'])}")
            st.rerun()


# ---------- page ----------
title, account = st.columns([4, 1], vertical_alignment="center")
title.title("Summer Camp Planner")
with account:
    account_menu(me)
if not store.shared:
    st.warning("Practice mode: entries are saved only on this computer until the shared database is connected.")
if msg := st.session_state.pop("toast", None):
    st.toast(msg, icon=":material/check:")

open_camp = None
tab_cal, tab_camps, tab_kids, tab_add = st.tabs(["Calendar", "All camps", "My kids", "Add a camp"])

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
    listed = list(camps.items())  # already A to Z
    if camps:
        order = st.radio("Sort by", ["Registration date", "A to Z"], horizontal=True, key="camp_order")
        if order == "Registration date":
            listed.sort(key=lambda item: registration(item[1])[0])
    for cid, camp in listed:
        with st.container(border=True):
            left, right = st.columns([4, 1], vertical_alignment="center")
            left.markdown(f"**{plain(camp['name'])}** &nbsp; {registration_badge(camp)}")
            lines = [season_summary(by_camp[cid])] if by_camp[cid] else []
            lines += [" · ".join(plain(f"{label}: {text}" if label == "Ages" else text)
                                 for label, text in camp_facts(camp))]
            left.markdown("  \n".join(line for line in lines if line))
            going = {k: season_summary([s for s in by_camp[cid] if k in roster[s["id"]]], False) for k in kids}
            if names := [f"{plain(kid_label(k))}: {d}" for k, d in going.items() if d]:
                left.markdown("**Interested:** " + "; ".join(names))
            if right.button("View and add kids", key=f"open_{cid}", width="stretch"):
                open_camp = cid

with tab_kids:
    with st.form("add_kid", clear_on_submit=True):
        a, b = st.columns([4, 1], vertical_alignment="bottom")
        kid = a.text_input("Add your kid's first name or nickname", max_chars=80)
        if b.form_submit_button("Add kid", type="primary", width="stretch"):
            if problem := kid_name_problem(kid, me["id"]):
                st.error(problem)
            else:
                store.insert("camp_kids", {"name": kid.strip(), "parent_id": me["id"]})
                changed(f"Added {plain(kid.strip())}")
                st.rerun()
    st.caption("Everyone in the group can see these names, so skip last names.")

    own = [k for k in kids if kids[k]["parent_id"] == me["id"]]
    if own and sessions:
        st.subheader("Your kids, week by week")
        weeks = sorted({
            s["start"] - timedelta(days=s["start"].weekday()) + timedelta(days=7 * i)
            for s in sessions.values()
            for i in range(((s["end"] - s["start"]).days + s["start"].weekday()) // 7 + 1)
        })
        table = {}
        for kid_id in own:
            table[kids[kid_id]["name"]] = [
                ", ".join(dict.fromkeys(
                    camps[s["camp_id"]]["name"] for sid, s in sessions.items()
                    if kid_id in roster[sid] and s["start"] <= w + timedelta(days=6) and s["end"] >= w
                )) for w in weeks
            ]
        cols = [f"{w:%b} {w.day}" + (f", {w.year}" if w.year != weeks[0].year else "") for w in weeks]
        st.dataframe(pd.DataFrame.from_dict(table, orient="index", columns=cols), width="stretch")
        st.caption("Each column is the week starting that Monday. Two camps in one box means the kid is in both that week.")
    mine = [k for k in kids if can_manage(k)]
    if mine:
        st.subheader("Change or remove kids" if is_owner else "Change or remove your kids")
        kid_id = st.selectbox("Kid", mine, format_func=kid_label, index=None, placeholder="Choose a kid")
        if kid_id is not None:
            left, mid, right = st.columns([3, 1, 1], vertical_alignment="bottom")
            renamed = left.text_input("Name", kids[kid_id]["name"], max_chars=80, key=f"rename_{kid_id}")
            if mid.button("Save name", width="stretch"):
                if problem := kid_name_problem(renamed, kids[kid_id]["parent_id"], kid_id):
                    st.error(problem)
                else:
                    store.update("camp_kids", kid_id, {"name": renamed.strip()})
                    changed(f"Saved {plain(renamed.strip())}")
                    st.rerun()
            with right.popover("Remove", width="stretch"):
                st.write("This takes them out of every camp and can't be undone.")
                if st.button("Remove kid", type="primary"):
                    store.delete("camp_kids", id=kid_id)
                    changed(f"Removed {plain(kid_label(kid_id))}")
                    st.rerun()

    if is_owner:
        st.subheader("Friends")
        who = st.selectbox("Friend", list(parents), format_func=lambda p: parents[p]["name"],
                           index=None, placeholder="Choose a friend")
        if who is not None:
            left, mid, right = st.columns([3, 1, 1], vertical_alignment="bottom")
            fresh_password = left.text_input("New password, if they forgot theirs", type="password",
                                             key=f"reset_{who}")
            if mid.button("Set password", width="stretch"):
                if len(fresh_password) < MIN_PASSWORD:
                    st.error(f"Use at least {MIN_PASSWORD} characters.")
                else:
                    store.update("camp_parents", who, {"password_hash": make_hash(fresh_password)})
                    changed(f"New password set for {plain(parents[who]['name'])}")
                    st.rerun()
            with right.popover("Remove", width="stretch", disabled=who == me["id"]):
                st.write("This removes the friend and all their kids. It can't be undone.")
                if st.button("Remove friend", type="primary"):
                    store.delete("camp_parents", id=who)
                    changed(f"Removed {plain(parents[who]['name'])}")
                    st.rerun()

with tab_add:
    if camp_form("add"):
        st.rerun()

if open_camp in camps:
    st.session_state.editing = None
    title = plain(camps[open_camp]["name"])
    st.dialog(title, width="medium", on_dismiss="rerun")(camp_dialog)(open_camp)
