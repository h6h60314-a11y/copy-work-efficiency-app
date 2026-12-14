from __future__ import annotations

import ast
import hashlib
import hmac
import importlib
import time
from dataclasses import replace
from pathlib import Path

import streamlit as st
from PIL import Image
import nav_config as nav_config_module

nav_config_module = importlib.reload(nav_config_module)
APP_ICON = nav_config_module.APP_ICON
APP_TITLE = nav_config_module.APP_TITLE
PAGE_SECTIONS = nav_config_module.PAGE_SECTIONS
PageSpec = nav_config_module.PageSpec
from sidebar_ui import render_sidebar


def load_page_icon():
    icon_path = Path(APP_ICON)
    if not icon_path.exists():
        return APP_ICON
    image = Image.open(icon_path)
    image.load()
    return image


st.set_page_config(page_title=APP_TITLE, page_icon=load_page_icon(),
                   layout="wide")

SESSION_TIMEOUT = 8 * 60 * 60
MAX_ATTEMPTS = 5
LOCK_SECONDS = 60
AUTH_KEY = "_portal_auth_v2"
ATTEMPTS_KEY = "_portal_attempts_v2"
LOCK_KEY = "_portal_lock_v2"


def verify_password(password, stored_password):
    try:
        salt_hex, hash_hex = stored_password.split("$", 1)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     bytes.fromhex(salt_hex), 600000).hex()
        return hmac.compare_digest(actual, hash_hex)
    except (ValueError, TypeError, AttributeError):
        return False


def logout():
    st.session_state.clear()
    st.rerun()


def check_login():
    try:
        users = st.secrets["users"]
    except (KeyError, FileNotFoundError):
        st.error("系統尚未完成帳號設定，請聯繫管理員。")
        st.stop()

    auth = st.session_state.get(AUTH_KEY)
    if auth:
        user = users.get(auth["username"])
        if (user is not None
                and time.time() - auth["login_time"] < SESSION_TIMEOUT
                and hmac.compare_digest(str(user.get("password_hash", "")), auth["password_hash"])):
            return auth, user
        logout()

    st.markdown("""<style>
    [data-testid='stSidebar'], [data-testid='stSidebarCollapsedControl'],
    [data-testid='stSidebarCollapseButton'] {display:none!important;}
    </style>""", unsafe_allow_html=True)

    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.markdown("""<div style='text-align:center;padding-top:45px;'>
        <h1>🔐 系統登入</h1><h3>大豐倉作業效率管理平台</h3>
        <p style='color:gray;'>Warehouse Efficiency Management System</p></div>""",
                    unsafe_allow_html=True)
        st.divider()
        with st.form("portal_login", clear_on_submit=True):
            username = st.text_input("使用者帳號", max_chars=100)
            password = st.text_input("使用者密碼", type="password", max_chars=256)
            submitted = st.form_submit_button("登入系統", type="primary", use_container_width=True)
        if submitted:
            now = time.time()
            locked_until = st.session_state.get(LOCK_KEY, 0)
            if now < locked_until:
                st.error(f"登入失敗次數過多，請於 {int(locked_until-now)+1} 秒後再試。")
                st.stop()
            username = username.strip()
            user = users.get(username)
            if user is not None and verify_password(password, user.get("password_hash", "")):
                st.session_state[AUTH_KEY] = {
                    "username": username,
                    "password_hash": user["password_hash"],
                    "login_time": now,
                }
                st.session_state[ATTEMPTS_KEY] = 0
                st.session_state[LOCK_KEY] = 0
                st.rerun()
            attempts = st.session_state.get(ATTEMPTS_KEY, 0) + 1
            if attempts >= MAX_ATTEMPTS:
                st.session_state[LOCK_KEY] = now + LOCK_SECONDS
                st.session_state[ATTEMPTS_KEY] = 0
                st.error("登入失敗次數過多，請於60秒後再試。")
            else:
                st.session_state[ATTEMPTS_KEY] = attempts
                st.error("帳號或密碼錯誤，請重新輸入。")
        st.caption("本系統僅限授權人員使用，請勿將帳號密碼提供他人。")
    st.stop()


BROKEN_PAGES: list[tuple[str, str]] = []
MISSING_PAGES: list[str] = []


def syntax_ok(path: Path) -> bool:
    try:
        ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        return True
    except Exception as exc:
        BROKEN_PAGES.append((str(path), repr(exc)))
        return False


def make_page(spec: PageSpec):
    path = Path(spec.path)
    if not path.exists():
        MISSING_PAGES.append(spec.path)
        return None
    if not syntax_ok(path):
        return None
    kwargs = {"title": spec.title, "url_path": spec.url_path}
    if spec.icon:
        kwargs["icon"] = spec.icon
    if spec.default:
        kwargs["default"] = True
    return st.Page(str(path), **kwargs)


def build_pages():
    all_pages, grouped_pages = [], []
    for section in PAGE_SECTIONS:
        section_pages = []
        for index, spec in enumerate(section.pages):
            item = replace(spec, title=section.title) if section.title and index == 0 else spec
            page = make_page(item)
            if page is not None:
                all_pages.append(page)
                section_pages.append((item, page, index))
        if section_pages:
            grouped_pages.append((section.title, section_pages))
    return all_pages, grouped_pages


# Register every route first, even for an unauthenticated session.
ALL_PAGES, GROUPED_PAGES = build_pages()
if not ALL_PAGES:
    st.error("目前沒有可使用的功能頁面。")
    st.stop()
pg = st.navigation(ALL_PAGES, position="hidden")

# No protected page runs before authentication.
auth, user = check_login()

# The original branded sidebar, now using native Streamlit links.
render_sidebar(GROUPED_PAGES)

with st.sidebar:
    st.divider()
    st.write(f"登入人員：{user.get('name', auth['username'])}")
    st.caption(f"帳號：{auth['username']}")
    st.caption("身分：" + ("管理員" if user.get("role") == "admin" else "一般使用者"))
    if st.button("🚪 登出系統", key="_portal_logout", use_container_width=True):
        logout()

pg.run()
