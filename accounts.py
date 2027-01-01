"""Parent sign-in and the owner password. Passwords are stored only as salted hashes."""
import hashlib
import hmac
import os
import time

import streamlit as st

MAX_TRIES, LOCK_SECONDS, MIN_PASSWORD = 5, 60, 6


def secret(name):
    try:
        return str(st.secrets.get(name) or "")
    except FileNotFoundError:
        return ""


def make_hash(password):
    salt = os.urandom(16)
    return f"{salt.hex()}:{_digest(password, salt)}"


def _digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def hash_matches(password, stored):
    salt, digest = stored.split(":")
    return hmac.compare_digest(_digest(password, bytes.fromhex(salt)), digest)


@st.cache_resource
def _failures():
    return {}


def attempt(who, check):
    """Run a password check, pausing after repeated misses. Returns an error message or None."""
    misses = [t for t in _failures().get(who, []) if time.time() - t < LOCK_SECONDS]
    if len(misses) >= MAX_TRIES:
        return "Too many wrong tries. Wait a minute, then try again."
    if check():
        _failures().pop(who, None)
        return None
    _failures()[who] = misses + [time.time()]
    return "wrong"


def secret_matches(typed, name):
    return hmac.compare_digest(typed.encode(), secret(name).encode())


def find_parent(store, name):
    name = name.strip().lower()
    return next((p for p in store.all("camp_parents") if p["name"].lower() == name), None)


def sign_in_page(store):
    st.title("Summer Camp Planner")
    returning, new = st.tabs(["Sign in", "I'm new here"])
    with returning, st.form("sign_in"):
        name = st.text_input("Your name", max_chars=80)
        password = st.text_input("Your password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            parent = find_parent(store, name)
            error = attempt(
                f"parent:{name.strip().lower()}",
                lambda: bool(parent) and hash_matches(password, parent["password_hash"]),
            )
            if not error:
                _enter(parent["id"])
            st.error("That name and password don't match. If you haven't been here before, "
                     "use the I'm new here tab." if error == "wrong" else error)
    with new, st.form("sign_up"):
        group = st.text_input("Group password", type="password",
                              help="From whoever sent you the link") if secret("passcode") else ""
        name = st.text_input("Your first name", max_chars=80,
                             help="Shown next to your kids so friends know whose they are").strip()
        password = st.text_input("Choose your own password", type="password",
                                 help="Only you use this one. It lets you manage your kids.")
        if st.form_submit_button("Join planner", type="primary"):
            error = attempt("group", lambda: secret_matches(group, "passcode"))
            if error:
                st.error("That group password isn't right. Ask whoever sent you the link."
                         if error == "wrong" else error)
            elif not name:
                st.error("Enter your name.")
            elif len(password) < MIN_PASSWORD:
                st.error(f"Choose a password with at least {MIN_PASSWORD} characters.")
            elif find_parent(store, name):
                st.error("That name is taken. Sign in if it's yours, or add a last initial.")
            else:
                _enter(store.insert("camp_parents",
                                    {"name": name, "password_hash": make_hash(password)}))


def _enter(parent_id):
    st.session_state.parent_id = parent_id
    st.rerun()


def account_menu(me):
    """Shows who is signed in, with sign out and the owner unlock."""
    owner = st.session_state.get("owner", False)
    with st.popover(me["name"] + (" (owner)" if owner else ""), icon=":material/person:", width="stretch"):
        if secret("owner_passcode") and not owner:
            with st.form("owner_form", border=False):
                typed = st.text_input("Owner password", type="password")
                if st.form_submit_button("Unlock owner controls"):
                    error = attempt("owner", lambda: secret_matches(typed, "owner_passcode"))
                    if not error:
                        st.session_state.owner = True
                        st.rerun()
                    st.error("That's not the owner password." if error == "wrong" else error)
        if st.button("Sign out", width="stretch"):
            st.session_state.clear()
            st.rerun()
