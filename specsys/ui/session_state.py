"""Streamlit session handling: login state, inactivity timeout, logout."""
from datetime import datetime, timezone

import streamlit as st

from ..security import audit, session


def current_user():
    return st.session_state.get("user")


def start_session(user: dict) -> None:
    st.session_state.clear()
    st.session_state["user"] = user
    st.session_state["last_active"] = datetime.now(timezone.utc)


def end_session(reason: str = "logout") -> None:
    user = st.session_state.get("user")
    if user:
        audit.log_actor(user, audit.LOGOUT if reason == "logout" else audit.SESSION_EXPIRED)
    st.session_state.clear()
    if reason == "timeout":
        st.session_state["flash"] = [("warn", "Your session expired after inactivity. Please sign in again.")]


def enforce_timeout() -> bool:
    """Call at the start of every run. Returns True while the session is valid."""
    user = st.session_state.get("user")
    if not user:
        return False
    if session.is_expired(st.session_state.get("last_active")):
        end_session("timeout")
        return False
    st.session_state["last_active"] = datetime.now(timezone.utc)
    return True
