from __future__ import annotations

import ast
import importlib
import hashlib
import hmac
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


# ==========================================
# 1. 網頁基本設定
# ==========================================

def load_page_icon():
    icon_path = Path(APP_ICON)

    if not icon_path.exists():
        return APP_ICON

    image = Image.open(icon_path)
    image.load()
    return image


st.set_page_config(
    page_title=APP_TITLE,
    page_icon=load_page_icon(),
    layout="wide"
)


# ==========================================
# 2. 帳號密碼登入設定
# ==========================================

SESSION_TIMEOUT = 8 * 60 * 60
MAX_ATTEMPTS = 5
LOCK_SECONDS = 60


def verify_password(password, stored_password):
    try:
        salt_hex, hash_hex = stored_password.split("$", 1)

        salt = bytes.fromhex(salt_hex)

        password_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt,
            600000
        ).hex()

        return hmac.compare_digest(
            password_hash,
            hash_hex
        )

    except (ValueError, AttributeError):
        return False


def logout():
    st.session_state.clear()
    st.rerun()


def check_login():

    # 讀取 Streamlit Secrets
    try:
        users = st.secrets["users"]

    except Exception:
        st.error("系統尚未完成帳號設定，請聯繫管理員。")
        st.stop()

    # 初始化登入狀態
    defaults = {
        "authenticated": False,
        "auth_username": "",
        "auth_name": "",
        "auth_role": "",
        "login_time": 0,
        "login_attempts": 0,
        "lock_until": 0,
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    # 已登入，檢查帳號及登入期限
    if st.session_state.authenticated:

        username = st.session_state.auth_username
        elapsed = time.time() - st.session_state.login_time

        if username in users and elapsed < SESSION_TIMEOUT:
            return

        st.session_state.clear()
        st.rerun()

    # 隱藏未登入時的側邊欄
    st.markdown(
        """
        <style>
        [data-testid="stSidebar"] {
            display: none;
        }

        [data-testid="stSidebarCollapsedControl"] {
            display: none;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    # 登入畫面
    left, center, right = st.columns([1, 1.2, 1])

    with center:

        st.markdown(
            """
            <div style="text-align:center; padding-top:45px;">
                <h1>🔐 系統登入</h1>
                <p>大豐倉作業效率管理平台</p>
                <p style="color:gray;">
                    Warehouse Efficiency Management System
                </p>
            </div>
            """,
            unsafe_allow_html=True
        )

        st.divider()

        with st.form("login_form", clear_on_submit=True):

            username = st.text_input(
                "使用者帳號",
                placeholder="請輸入帳號",
                max_chars=100
            )

            password = st.text_input(
                "使用者密碼",
                type="password",
                placeholder="請輸入密碼",
                max_chars=256
            )

            submitted = st.form_submit_button(
                "登入系統",
                use_container_width=True,
                type="primary"
            )

        if submitted:

            now = time.time()

            # 登入失敗暫時鎖定
            if now < st.session_state.lock_until:

                remaining = int(
                    st.session_state.lock_until - now
                ) + 1

                st.error(
                    f"登入失敗次數過多，請於 {remaining} 秒後再試。"
                )
                st.stop()

            username = username.strip()
            user = users.get(username)

            valid = False

            if user is not None:
                valid = verify_password(
                    password,
                    user.get("password_hash", "")
                )

            if valid:

                st.session_state.authenticated = True
                st.session_state.auth_username = username
                st.session_state.auth_name = user.get(
                    "name", username
                )
                st.session_state.auth_role = user.get(
                    "role", "user"
                )
                st.session_state.login_time = time.time()
                st.session_state.login_attempts = 0
                st.session_state.lock_until = 0

                st.rerun()

            else:

                st.session_state.login_attempts += 1

                if st.session_state.login_attempts >= MAX_ATTEMPTS:

                    st.session_state.lock_until = (
                        time.time() + LOCK_SECONDS
                    )

                    st.session_state.login_attempts = 0

                    st.error(
                        "登入失敗次數過多，請於 60 秒後再試。"
                    )

                else:
                    st.error("帳號或密碼錯誤，請重新輸入。")

        st.caption(
            "本系統僅限授權人員使用，請勿將帳號密碼提供他人。"
        )

    # 未登入，禁止執行後續頁面
    st.stop()


# ==========================================
# 3. 執行登入驗證
# ==========================================

check_login()


# ==========================================
# 4. 原有頁面檢查機制
# ==========================================

BROKEN_PAGES: list[tuple[str, str]] = []
MISSING_PAGES: list[str] = []


def syntax_ok(path: Path) -> bool:

    try:

        ast.parse(
            path.read_text(encoding="utf-8-sig"),
            filename=str(path)
        )

        return True

    except Exception as exc:

        BROKEN_PAGES.append(
            (str(path), repr(exc))
        )

        return False


def make_page(spec: PageSpec):

    path = Path(spec.path)

    if not path.exists():

        MISSING_PAGES.append(spec.path)
        return None

    if not syntax_ok(path):
        return None

    kwargs = {
        "title": spec.title,
        "url_path": spec.url_path
    }

    if spec.icon:
        kwargs["icon"] = spec.icon

    if spec.default:
        kwargs["default"] = True

    return st.Page(
        str(path),
        **kwargs
    )


def all_pages():

    result = []

    for section in PAGE_SECTIONS:

        for index, spec in enumerate(section.pages):

            item = (
                replace(spec, title=section.title)
                if section.title and index == 0
                else spec
            )

            page = make_page(item)

            if page:
                result.append(page)

    return result


# ==========================================
# 5. 原有頁面導覽
# ==========================================

pg = st.navigation(
    all_pages(),
    position="hidden"
)


# ==========================================
# 6. 原有側邊欄
# ==========================================

render_sidebar(PAGE_SECTIONS)


# ==========================================
# 7. 登入人員資訊與登出
# ==========================================

with st.sidebar:

    st.divider()

    st.markdown("### 👤 使用者資訊")

    st.write(
        f"登入人員：{st.session_state.auth_name}"
    )

    st.caption(
        f"帳號：{st.session_state.auth_username}"
    )

    role_name = (
        "管理員"
        if st.session_state.auth_role == "admin"
        else "一般使用者"
    )

    st.caption(f"身分：{role_name}")

    if st.button(
        "登出系統",
        use_container_width=True,
        key="system_logout"
    ):
        logout()


# ==========================================
# 8. 執行原有頁面
# ==========================================

pg.run()
