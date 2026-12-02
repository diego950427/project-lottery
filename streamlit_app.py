"""Shared classroom lottery. Run from this folder after `node build.cjs`."""
from pathlib import Path
import hashlib
import json
import os
import secrets
import time
import streamlit as st
import streamlit.components.v1 as components
from auth import LoginLimiter, verify
from config import ConfigurationError, database_url, host_password_hash
from game import GameError
from store import Store

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title='專題抽籤 · 午夜沙龍', page_icon='🃏', layout='wide', initial_sidebar_state='collapsed')


def setting(name, default=''):
    value = os.environ.get(name)
    if value is not None:
        return value
    try:
        return st.secrets.get(name, default)
    except FileNotFoundError:
        return default


@st.cache_resource
def services(dsn, backend_revision):
    # The source digest is deliberately part of Streamlit's cache key. A hot
    # deployment must not retain Store or exception classes from older modules.
    roster = json.loads((ROOT / 'roster.json').read_text(encoding='utf-8'))
    return Store(dsn, roster), LoginLimiter()


try:
    dsn = database_url(setting)
    secret_hash = host_password_hash(setting)
except ConfigurationError as exc:
    st.info(str(exc))
    st.stop()
if dsn.startswith('sqlite:') and setting('LOTTERY_LOCAL_TEST') != '1':
    st.error('線上版需要持久的 PostgreSQL 資料庫；本機測試資料庫不能用於正式部署。')
    st.stop()
try:
    backend_revision = hashlib.sha256(b'\0'.join(
        (ROOT / name).read_bytes() for name in ('store.py', 'game.py', 'auth.py', 'roster.json')
    )).hexdigest()
    store, limiter = services(dsn, backend_revision)
except Exception:
    st.error('暫時無法連接共用牌局，請稍後重新整理。原有進度不會被重設。')
    st.stop()

st.html('''<style>
html,body,#root,[data-testid="stAppViewContainer"]{margin:0;width:100%;height:100%;overflow:hidden;background:#090605}
[data-testid="stHeader"],[data-testid="stToolbar"],[data-testid="stDecoration"],#MainMenu,footer{display:none!important}
[data-testid="stMainBlockContainer"]{padding:0!important;max-width:none!important}
iframe[title="lottery_shared"],iframe[title$=".lottery_shared"]{position:fixed!important;inset:0!important;width:100vw!important;height:100dvh!important;border:0;z-index:1}
</style>''')
lottery = components.declare_component('lottery_shared', path=str(ROOT / 'component'))
st.session_state.setdefault('lottery_session', secrets.token_urlsafe(24))
st.session_state.setdefault('lottery_host_until', 0)
st.session_state.setdefault('lottery_reply', None)
st.session_state.setdefault('lottery_last_request', None)


@st.fragment(run_every=2)
def live_table():
    host = st.session_state.lottery_host_until > time.time()
    try:
        snapshot = store.read()
        error = None
    except Exception:
        snapshot = None
        error = '連線中斷，正在重試；已保存的牌局不會被重設。'
    request = lottery(state=snapshot, host=host, reply=st.session_state.lottery_reply, heartbeat=time.time(),
                      error=error, key='shared-lottery', default=None)
    if not isinstance(request, dict):
        return
    request_id = request.get('id')
    if not isinstance(request_id, str) or not 16 <= len(request_id) <= 80:
        return
    if request_id == st.session_state.lottery_last_request:
        return
    st.session_state.lottery_last_request = request_id
    reply = dict(id=request_id, ok=False)
    try:
        action = request.get('action')
        args = request.get('args', {})
        if not isinstance(args, dict):
            raise GameError('操作參數無效。')
        if action == 'login':
            if not limiter.allow(st.session_state.lottery_session):
                raise GameError('嘗試次數過多，請一分鐘後再試。')
            password = args.pop('password', None)
            valid = verify(password, secret_hash)
            password = None
            if not valid:
                raise GameError('密碼不正確。')
            st.session_state.lottery_host_until = time.time() + 8 * 60 * 60
        elif action == 'logout':
            st.session_state.lottery_host_until = 0
        else:
            store.apply(st.session_state.lottery_session, request, host)
        reply['ok'] = True
    except GameError as exc:
        reply['error'] = str(exc)
    except Exception:
        reply['error'] = '無法確認操作結果，請等待重新同步後再試。'
    finally:
        if isinstance(request.get('args'), dict):
            request['args'].pop('password', None)
    st.session_state.lottery_reply = reply
    st.rerun(scope='fragment')


live_table()
