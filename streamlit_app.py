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
from config import (ConfigurationError, backend_identity, backend_name, database_url,
                    firestore_config, host_password_hash)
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
def services(backend, connection_fingerprint, backend_revision, _connection):
    # The source digest is deliberately part of Streamlit's cache key. A hot
    # deployment must not retain Store or exception classes from older modules.
    # The actual service account/DSN is excluded from Streamlit argument hashing;
    # its SHA-256 fingerprint above changes when credentials or the target change.
    roster = json.loads((ROOT / 'roster.json').read_text(encoding='utf-8'))
    if backend == 'firestore':
        from firestore_store import FirestoreStore
        store = FirestoreStore(_connection['credentials'], roster,
                               project_id=_connection['project_id'],
                               database=_connection['database'])
    else:
        store = Store(_connection['dsn'], roster)
    return store, LoginLimiter()


try:
    backend = backend_name(setting)
    connection = firestore_config(setting) if backend == 'firestore' else {'dsn': database_url(setting)}
    backend_id = backend_identity(backend, connection)
    allow_legacy_import = backend == 'postgresql'
    secret_hash = host_password_hash(setting)
except ConfigurationError as exc:
    st.info(str(exc))
    st.stop()
if backend == 'postgresql' and connection['dsn'].startswith('sqlite:') and setting('LOTTERY_LOCAL_TEST') != '1':
    st.error('線上版需要持久的 PostgreSQL 資料庫；本機測試資料庫不能用於正式部署。')
    st.stop()
try:
    connection_fingerprint = hashlib.sha256(json.dumps(
        connection, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    backend_revision = hashlib.sha256(b'\0'.join(
        (ROOT / name).read_bytes() for name in
        ('store.py', 'firestore_store.py', 'config.py', 'game.py', 'auth.py', 'roster.json')
    )).hexdigest()
    store, limiter = services(backend, connection_fingerprint, backend_revision, connection)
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
if st.session_state.get('lottery_backend_id') != backend_id:
    # A live deployment may change data sources while a browser remains open.
    # Do not carry its old host authorization or widget acknowledgment across.
    st.session_state.lottery_backend_id = backend_id
    st.session_state.lottery_session = secrets.token_urlsafe(24)
    st.session_state.lottery_host_until = 0
    st.session_state.lottery_reply = None
    st.session_state.lottery_last_request = None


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
                      backendId=backend_id, allowLegacyImport=allow_legacy_import,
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
        # An old component value can survive a backend switch. Even login and
        # logout must originate from the source currently shown by the server.
        if request.get('backendId') != backend_id:
            raise GameError('牌局資料來源已切換，請等待同步後重新操作。')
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
        elif action == 'importLegacy' and not allow_legacy_import:
            raise GameError('此共用牌局不接受舊版瀏覽器進度匯入。')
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
