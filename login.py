"""
auth.py — Authentication module for AutoMedic AI
=================================================
Handles:
  • users table creation inside the existing SQLite DB
  • Secure password hashing with bcrypt
  • Sign-up / Sign-in logic
  • Streamlit login/register UI that renders before the main app

Usage in app.py — see bottom of this file for the 3-line integration.
"""

import sqlite3
import re
import secrets
import bcrypt
import streamlit as st
from datetime import datetime, timedelta

# ── Must match the DB_PATH in app.py and langgraph_vehicle_repair_full.py ──
DB_PATH = "vehicle_repair_system.db"


# ═══════════════════════════════════════════════════════════════════════════════
# 1.  DATABASE  — users table
# ═══════════════════════════════════════════════════════════════════════════════

def init_users_table(db_path: str = DB_PATH) -> None:
    """
    Create the users and sessions tables if they don't exist yet.
    Safe to call every startup — uses IF NOT EXISTS.
    """
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name     TEXT    NOT NULL,
            email         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT    NOT NULL,
            role          TEXT    NOT NULL DEFAULT 'mechanic',
            created_at    TEXT    NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token      TEXT PRIMARY KEY,
            user_id    INTEGER NOT NULL,
            expires_at TEXT    NOT NULL
        )
    """)
    conn.commit()
    conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
# 1b.  SESSION TOKEN HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

_SESSION_COOKIE = "automedic_session"
_SESSION_DAYS   = 30          # cookie / token lifetime


def _create_session_token(user_id: int, db_path: str = DB_PATH) -> str:
    """Generate a secure random token, store it in DB, return it."""
    token      = secrets.token_hex(32)
    expires_at = (datetime.now() + timedelta(days=_SESSION_DAYS)).isoformat()
    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?,?,?)",
        (token, user_id, expires_at)
    )
    conn.commit()
    conn.close()
    return token


def _validate_session_token(token: str, db_path: str = DB_PATH) -> dict | None:
    """
    Validate token and return user_info dict if still valid, else None.
    Also cleans up expired tokens.
    """
    conn = sqlite3.connect(db_path)
    # clean up expired tokens while we're here
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (datetime.now().isoformat(),))
    row = conn.execute(
        """
        SELECT u.user_id, u.full_name, u.email, u.role
        FROM sessions s
        JOIN users u ON u.user_id = s.user_id
        WHERE s.token = ? AND s.expires_at > ?
        """,
        (token, datetime.now().isoformat())
    ).fetchone()
    conn.commit()
    conn.close()
    if row is None:
        return None
    return {"user_id": row[0], "full_name": row[1], "email": row[2], "role": row[3]}


def _delete_session_token(token: str, db_path: str = DB_PATH) -> None:
    """Remove a session token (logout)."""
    conn = sqlite3.connect(db_path)
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    conn.commit()
    conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
# 2.  CORE AUTH LOGIC
# ═══════════════════════════════════════════════════════════════════════════════

def _hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def _verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def _is_valid_email(email: str) -> bool:
    return bool(re.match(r"^[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}$", email.strip()))


def register_user(full_name: str, email: str, password: str,
                  role: str = "mechanic", db_path: str = DB_PATH) -> tuple[bool, str]:
    """
    Register a new user.
    Returns (success: bool, message: str).
    """
    full_name = full_name.strip()
    email     = email.strip().lower()

    if not full_name:
        return False, "Full name is required."
    if not _is_valid_email(email):
        return False, "Enter a valid email address."
    if len(password) < 8:
        return False, "Password must be at least 8 characters."
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter."
    if not re.search(r"\d", password):
        return False, "Password must contain at least one number."

    pw_hash = _hash_password(password)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(
            "INSERT INTO users (full_name, email, password_hash, role, created_at) VALUES (?,?,?,?,?)",
            (full_name, email, pw_hash, role, datetime.now().isoformat())
        )
        conn.commit()
        return True, "Account created successfully."
    except sqlite3.IntegrityError:
        return False, "An account with this email already exists."
    finally:
        conn.close()


def login_user(email: str, password: str,
               db_path: str = DB_PATH) -> tuple[bool, str, dict | None]:
    """
    Authenticate a user.
    Returns (success: bool, message: str, user_info: dict | None).
    user_info keys: user_id, full_name, email, role
    """
    email = email.strip().lower()

    if not email or not password:
        return False, "Email and password are required.", None

    conn = sqlite3.connect(db_path)
    row = conn.execute(
        "SELECT user_id, full_name, email, password_hash, role FROM users WHERE email = ?",
        (email,)
    ).fetchone()
    conn.close()

    if row is None:
        return False, "No account found with that email.", None

    user_id, full_name, db_email, pw_hash, role = row

    if not _verify_password(password, pw_hash):
        return False, "Incorrect password.", None

    user_info = {
        "user_id":   user_id,
        "full_name": full_name,
        "email":     db_email,
        "role":      role,
    }
    return True, f"Welcome back, {full_name}!", user_info


# ═══════════════════════════════════════════════════════════════════════════════
# 3.  STREAMLIT UI
# ═══════════════════════════════════════════════════════════════════════════════

_LOGIN_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');

html, body, [class*="css"] {
    background-color: #111827 !important;
    color: #f9fafb !important;
    font-family: 'Inter', sans-serif !important;
}
#MainMenu, footer, header { visibility: hidden; }
.block-container {
    padding-top: 0 !important;
    padding-bottom: 0 !important;
}

/* ── Page centering ── */
.login-wrap {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding-top: 8vh;
}

/* ── Logo area ── */
.login-logo {
    font-size: 0.70rem;
    font-weight: 600;
    letter-spacing: 0.20em;
    text-transform: uppercase;
    color: #60a5fa;
    margin-bottom: 0.5rem;
    text-align: center;
}
.login-title {
    font-size: 1.5rem;
    font-weight: 600;
    color: #f9fafb;
    text-align: center;
    letter-spacing: -0.02em;
    margin-bottom: 0.3rem;
}
.login-sub {
    font-size: 0.82rem;
    color: #6b7280;
    text-align: center;
    margin-bottom: 2.2rem;
}

/* ── Card ── */
.login-card {
    background: #1f2937;
    border: 1px solid #374151;
    border-radius: 12px;
    padding: 2.2rem 2rem 1.8rem;
    width: 100%;
}

/* ── Tab row ── */
.tab-row {
    display: flex;
    background: #111827;
    border: 1px solid #374151;
    border-radius: 8px;
    padding: 3px;
    margin-bottom: 1.8rem;
    gap: 3px;
}
.tab-item {
    flex: 1;
    text-align: center;
    font-size: 0.82rem;
    font-weight: 500;
    padding: 0.42rem 0;
    border-radius: 6px;
    color: #6b7280;
    cursor: default;
}
.tab-item.active {
    background: #1f2937;
    color: #f9fafb;
    border: 1px solid #4b5563;
}

/* ── Field label ── */
.f-label {
    font-size: 0.78rem;
    font-weight: 500;
    color: #9ca3af;
    margin-bottom: 0.3rem;
    margin-top: 1rem;
    display: block;
}

/* ── Inputs ── */
div[data-testid="stTextInput"] label { display: none !important; }
div[data-testid="stTextInput"] > div > div {
    background: #111827 !important;
    border: 1px solid #374151 !important;
    border-radius: 7px !important;
    transition: border-color 0.15s !important;
}
div[data-testid="stTextInput"] > div > div:focus-within {
    border-color: #3b82f6 !important;
    box-shadow: 0 0 0 3px rgba(59,130,246,0.12) !important;
}
div[data-testid="stTextInput"] input {
    color: #f3f4f6 !important;
    font-family: 'Inter', sans-serif !important;
    font-size: 0.875rem !important;
    background: transparent !important;
    padding: 0.55rem 0.8rem !important;
}

/* ── Tab-toggle buttons (narrow strip) ── */
div[data-testid="stHorizontalBlock"] div.stButton > button {
    background: transparent !important;
    border: 1px solid #374151 !important;
    border-radius: 6px !important;
    color: #6b7280 !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    letter-spacing: 0.01em !important;
    padding: 0.42rem 0 !important;
    margin-top: 0 !important;
    box-shadow: none !important;
    transition: all 0.15s !important;
}
div[data-testid="stHorizontalBlock"] div.stButton > button:hover {
    border-color: #4b5563 !important;
    color: #d1d5db !important;
    transform: none !important;
    filter: none !important;
}
.tab-active-wrap button {
    background: #374151 !important;
    border-color: #4b5563 !important;
    color: #f9fafb !important;
}

/* ── Submit button ── */
.submit-wrap div.stButton > button {
    width: 100% !important;
    background: #2563eb !important;
    color: #ffffff !important;
    font-family: 'Inter', sans-serif !important;
    font-weight: 600 !important;
    font-size: 0.875rem !important;
    letter-spacing: 0.01em !important;
    border: none !important;
    border-radius: 7px !important;
    padding: 0.60rem !important;
    margin-top: 1.4rem !important;
    box-shadow: 0 1px 3px rgba(0,0,0,0.3) !important;
    transition: background 0.15s, transform 0.1s !important;
}
.submit-wrap div.stButton > button:hover {
    background: #1d4ed8 !important;
    transform: translateY(-1px) !important;
    filter: none !important;
}
.submit-wrap div.stButton > button:active {
    transform: translateY(0) !important;
}

/* ── Alerts ── */
div[data-testid="stAlert"] {
    border-radius: 7px !important;
    font-size: 0.82rem !important;
    margin-top: 0.6rem !important;
    font-family: 'Inter', sans-serif !important;
}

/* ── Footer ── */
.login-footer {
    font-size: 0.70rem;
    color: #374151;
    text-align: center;
    margin-top: 1.8rem;
    letter-spacing: 0.04em;
}
</style>
"""


def render_login_page() -> None:
    """
    Render the full-screen login / register page.
    Writes to st.session_state on success:
        authenticated : True
        current_user  : { user_id, full_name, email, role }
    """
    st.markdown(_LOGIN_CSS, unsafe_allow_html=True)

    # ── Tab state ──
    if "auth_tab" not in st.session_state:
        st.session_state["auth_tab"] = "signin"

    # ── Centred column ──
    _, col, _ = st.columns([1, 1.6, 1])

    with col:

        # ── Branding ──
        st.markdown("""
        <div class="login-wrap">
          <div class="login-logo">AutoMedic AI</div>
          <div class="login-title">Workshop Management</div>
          <div class="login-sub">Sign in to access your dashboard</div>
        </div>
        """, unsafe_allow_html=True)

        # ── Card open ──
        st.markdown('<div class="login-card">', unsafe_allow_html=True)

        # ── Tab toggle ──
        tab = st.session_state["auth_tab"]
        col_a, col_b = st.columns(2)

        with col_a:
            wrap = "tab-active-wrap" if tab == "signin" else ""
            st.markdown(f'<div class="{wrap}">', unsafe_allow_html=True)
            if st.button("Sign In", key="tab_signin", use_container_width=True):
                st.session_state["auth_tab"] = "signin"
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

        with col_b:
            wrap = "tab-active-wrap" if tab == "register" else ""
            st.markdown(f'<div class="{wrap}">', unsafe_allow_html=True)
            if st.button("Register", key="tab_register", use_container_width=True):
                st.session_state["auth_tab"] = "register"
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

        # ── Sign In ──
        if tab == "signin":
            st.markdown('<span class="f-label">Email address</span>', unsafe_allow_html=True)
            email_in = st.text_input("Email", key="li_email",
                                     placeholder="Enter your email",
                                     label_visibility="collapsed")

            st.markdown('<span class="f-label">Password</span>', unsafe_allow_html=True)
            password_in = st.text_input("Password", key="li_password",
                                        placeholder="Enter your password",
                                        type="password",
                                        label_visibility="collapsed")

            st.markdown('<div class="submit-wrap">', unsafe_allow_html=True)
            if st.button("Sign In", key="btn_login", use_container_width=True):
                if not email_in or not password_in:
                    st.error("Please fill in both fields.")
                else:
                    ok, msg, user_info = login_user(email_in, password_in)
                    if ok:
                        token = _create_session_token(user_info["user_id"])
                        
                        # FORCE clear any stale data from previous sessions in this tab
                        st.session_state.clear()
                        
                        st.session_state["authenticated"]  = True
                        st.session_state["current_user"]   = user_info
                        st.session_state["session_token"]  = token
                        # Write token to URL — Streamlit keeps this across refreshes
                        st.query_params[_SESSION_COOKIE] = token
                        st.rerun()
                    else:
                        st.error(msg)
            st.markdown("</div>", unsafe_allow_html=True)

        # ── Register ──
        else:
            st.markdown('<span class="f-label">Full name</span>', unsafe_allow_html=True)
            reg_name = st.text_input("Full Name", key="reg_name",
                                     placeholder="Enter your full name",
                                     label_visibility="collapsed")

            st.markdown('<span class="f-label">Email address</span>', unsafe_allow_html=True)
            reg_email = st.text_input("Email", key="reg_email",
                                      placeholder="Enter your email",
                                      label_visibility="collapsed")

            st.markdown('<span class="f-label">Password</span>', unsafe_allow_html=True)
            reg_pw = st.text_input("Password", key="reg_pw",
                                   placeholder="Enter your password",
                                   type="password",
                                   label_visibility="collapsed")

            st.markdown('<span class="f-label">Confirm password</span>', unsafe_allow_html=True)
            reg_pw2 = st.text_input("Confirm Password", key="reg_pw2",
                                    placeholder="Repeat your password",
                                    type="password",
                                    label_visibility="collapsed")

            st.markdown('<div class="submit-wrap">', unsafe_allow_html=True)
            if st.button("Create Account", key="btn_register", use_container_width=True):
                if reg_pw != reg_pw2:
                    st.error("Passwords do not match.")
                else:
                    ok, msg = register_user(reg_name, reg_email, reg_pw)
                    if ok:
                        st.success(f"{msg} You can now sign in.")
                        st.session_state["auth_tab"] = "signin"
                        st.rerun()
                    else:
                        st.error(msg)
            st.markdown("</div>", unsafe_allow_html=True)

        # ── Card close ──
        st.markdown("</div>", unsafe_allow_html=True)

        

# ═══════════════════════════════════════════════════════════════════════════════
# 4.  GATE FUNCTION  — the only thing you call from app.py
# ═══════════════════════════════════════════════════════════════════════════════

def require_login() -> bool:
    """
    Call this at the very top of app.py (after st.set_page_config).

    Returns True  → user is authenticated, render the main app normally.
    Returns False → login page was rendered, stop execution with st.stop().

    Persistence: on login a token is written to st.query_params["sid"].
    Streamlit preserves query params across refreshes, so the session
    is restored instantly on every reload — no cookies, no render delay.

    Example usage in app.py:
    ─────────────────────────
        from login import require_login
        if not require_login():
            st.stop()
        # ... rest of app.py ...
    """
    init_users_table()   # no-op after first run

    # ── Already authenticated in this session ──
    if st.session_state.get("authenticated") and st.session_state.get("current_user"):
        return True

    # ── Try to restore from URL query param (survives refresh) ──
    token = st.query_params.get(_SESSION_COOKIE)
    if token:
        user_info = _validate_session_token(token)
        if user_info:
            st.session_state["authenticated"]  = True
            st.session_state["current_user"]   = user_info
            st.session_state["session_token"]  = token
            return True
        else:
            # Token expired/invalid — wipe the stale param
            st.query_params.pop(_SESSION_COOKIE, None)

    render_login_page()
    st.stop()            # halts execution — nothing below this runs
    return False         # unreachable, keeps type-checkers happy


def logout() -> None:
    """
    Call this from a logout button in app.py to fully sign out.
    Invalidates the DB token and clears the URL param + session state.
    """
    token = st.session_state.get("session_token")
    if token:
        _delete_session_token(token)
    
    # Completely wipe Streamlit's in-memory session state for this browser tab
    st.session_state.clear()
    
    st.query_params.pop(_SESSION_COOKIE, None)
    st.rerun()
