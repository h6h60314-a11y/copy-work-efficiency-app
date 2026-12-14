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


# ==================================================
# 1. 載入原有平台設定
# ==================================================

nav_config_module = importlib.reload(nav_config_module)

APP_ICON = nav_config_module.APP_ICON
APP_TITLE = nav_config_module.APP_TITLE
PAGE_SECTIONS = nav_config_module.PAGE_SECTIONS
PageSpec = nav_config_module.PageSpec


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
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================================================
# 2. 登入參數設定
# ==================================================

# 登入有效時間：8小時
SESSION_TIMEOUT = 8 * 60 * 60

# 最大登入錯誤次數
MAX_ATTEMPTS = 5

# 登入錯誤鎖定秒數
LOCK_SECONDS = 60


AUTH_DEFAULTS = {
    "authenticated": False,
    "auth_username": "",
    "auth_name": "",
    "auth_role": "",
    "auth_password_hash": "",
    "login_time": 0,
    "login_attempts": 0,
    "lock_until": 0,
}


def init_auth_state():

    for key, value in AUTH_DEFAULTS.items():

        if key not in st.session_state:
            st.session_state[key] = value


init_auth_state()


# ==================================================
# 3. 密碼驗證
# ==================================================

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

    except (ValueError, AttributeError, TypeError):

        return False


# ==================================================
# 4. 登出及登入狀態清除
# ==================================================

def logout():

    st.session_state.clear()

    st.rerun()


# ==================================================
# 5. 登入驗證
# ==================================================

def check_login():

    try:

        users = st.secrets["users"]

    except Exception:

        st.error(
            "系統尚未完成帳號設定，請聯繫管理員。"
        )

        st.stop()

    # 已登入時直接通過驗證
    if st.session_state.authenticated:

        username = st.session_state.auth_username

        elapsed = (
            time.time()
            - st.session_state.login_time
        )

        user = users.get(username)

        if (
            user is not None
            and elapsed < SESSION_TIMEOUT
            and hmac.compare_digest(
                user.get("password_hash", ""),
                st.session_state.auth_password_hash
            )
        ):

            st.session_state.auth_name = user.get(
                "name", username
            )

            st.session_state.auth_role = user.get(
                "role", "user"
            )

            return True

        # 帳號移除、密碼變更或登入逾期
        st.session_state.clear()
        st.rerun()

    # 未登入時隱藏側邊欄
    st.markdown(
        """
        <style>

        [data-testid="stSidebar"] {
            display: none !important;
        }

        [data-testid="stSidebarCollapsedControl"] {
            display: none !important;
        }

        [data-testid="stSidebarCollapseButton"] {
            display: none !important;
        }

        </style>
        """,
        unsafe_allow_html=True
    )

    left, center, right = st.columns(
        [1, 1.2, 1]
    )

    with center:

        st.markdown(
            """
            <div style="
                text-align:center;
                padding-top:45px;
                padding-bottom:15px;
            ">

                <h1>🔐 系統登入</h1>

                <h3>大豐倉作業效率管理平台</h3>

                <p style="color:gray;">
                    Warehouse Efficiency Management System
                </p>

            </div>
            """,
            unsafe_allow_html=True
        )

        st.divider()

        # 登入表單
        with st.form(
            "system_login_form",
            clear_on_submit=True
        ):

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

        # 處理登入
        if submitted:

            now = time.time()

            if now < st.session_state.lock_until:

                remaining = int(
                    st.session_state.lock_until - now
                ) + 1

                st.error(
                    f"登入失敗次數過多，"
                    f"請於 {remaining} 秒後再試。"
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

            # 登入成功
            if valid:

                st.session_state.authenticated = True

                st.session_state.auth_username = username

                st.session_state.auth_name = user.get(
                    "name", username
                )

                st.session_state.auth_role = user.get(
                    "role", "user"
                )

                st.session_state.auth_password_hash = (
                    user.get("password_hash", "")
                )

                st.session_state.login_time = time.time()

                st.session_state.login_attempts = 0

                st.session_state.lock_until = 0

                st.rerun()

            # 登入失敗
            else:

                st.session_state.login_attempts += 1

                if (
                    st.session_state.login_attempts
                    >= MAX_ATTEMPTS
                ):

                    st.session_state.lock_until = (
                        time.time() + LOCK_SECONDS
                    )

                    st.session_state.login_attempts = 0

                    st.error(
                        "登入失敗次數過多，"
                        "請於60秒後再試。"
                    )

                else:

                    remaining = (
                        MAX_ATTEMPTS
                        - st.session_state.login_attempts
                    )

                    st.error(
                        f"帳號或密碼錯誤，"
                        f"剩餘嘗試次數：{remaining}"
                    )

        st.caption(
            "本系統僅限授權人員使用，"
            "請勿將帳號密碼提供他人。"
        )

    # 未登入不得執行功能頁面
    st.stop()


# ==================================================
# 6. 原有頁面檢查機制
# ==================================================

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


# ==================================================
# 7. 建立頁面清單及分組
# ==================================================

def build_pages():

    all_page_list = []

    grouped_pages = []

    for section in PAGE_SECTIONS:

        section_pages = []

        for index, spec in enumerate(section.pages):

            item = (
                replace(
                    spec,
                    title=section.title
                )
                if section.title and index == 0
                else spec
            )

            page = make_page(item)

            if page is not None:

                all_page_list.append(page)

                section_pages.append(
                    (item, page)
                )

        if section_pages:

            grouped_pages.append(
                (section.title, section_pages)
            )

    return all_page_list, grouped_pages


ALL_PAGES, GROUPED_PAGES = build_pages()


if not ALL_PAGES:

    st.error("目前沒有可使用的功能頁面。")

    st.stop()


# ==================================================
# 8. 先註冊全部頁面
# 重要：必須在登入驗證之前執行
# ==================================================

pg = st.navigation(
    ALL_PAGES,
    position="hidden"
)


# ==================================================
# 9. 執行登入驗證
# ==================================================

check_login()


# ==================================================
# 10. 建立新的側邊欄
# 使用 st.page_link 保留登入狀態
# ==================================================

def render_secure_sidebar():

    with st.sidebar:

        # 平台標題
        st.markdown(f"## {APP_TITLE}")

        st.divider()

        # 目前登入人員
        st.markdown(
            f"**👤 {st.session_state.auth_name}**"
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

        st.divider()

        # 各功能頁面
        for section_title, pages in GROUPED_PAGES:

            if section_title:

                st.markdown(
                    f"**{section_title}**"
                )

            for spec, page in pages:

                link_kwargs = {
                    "label": spec.title
                }

                if spec.icon:

                    link_kwargs["icon"] = spec.icon

                # 使用 Streamlit 原生導覽
                # 不使用 HTML 或 Markdown 網址跳轉
                st.page_link(
                    page,
                    **link_kwargs
                )

            st.divider()

        # 登入剩餘時間
        remaining = max(
            0,
            int(
                SESSION_TIMEOUT
                - (
                    time.time()
                    - st.session_state.login_time
                )
            )
        )

        hours = remaining // 3600

        minutes = (
            remaining % 3600
        ) // 60

        st.caption(
            f"登入剩餘時間："
            f"{hours}小時 {minutes}分鐘"
        )

        # 登出按鈕
        if st.button(
            "🚪 登出系統",
            use_container_width=True,
            key="secure_system_logout"
        ):

            logout()


render_secure_sidebar()


# ==================================================
# 11. 執行目前選取的功能頁面
# ==================================================

pg.run()
