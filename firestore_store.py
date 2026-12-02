"""Server-only Firestore storage for one shared classroom game.

One document contains the current state and bounded idempotency records. Every
mutation reads and replaces that document in a Firestore transaction. It never
creates archives, and reset replaces prior results rather than retaining them.
"""
from copy import deepcopy
import hashlib
import json
import re
import threading
import time
from game import GameError, advance, fresh, project


class FirestoreStore:
    REQUEST_LIMIT = 512
    READ_TIMEOUT = 6.0
    TRANSACTION_ATTEMPTS = 3

    def __init__(self, credentials_info, roster, project_id='project-lottery-fb63f',
                 database='(default)', document_path='lottery_private/shared_state',
                 *, read_ttl=5.0, _client=None, _transactional=None, _clock=None):
        if not isinstance(document_path, str) or len(document_path.split('/')) != 2 or any(
                not part or part in ('.', '..') for part in document_path.split('/')):
            raise ValueError('共用牌局文件路徑不正確。')
        if _client is None:
            if not isinstance(credentials_info, dict) or credentials_info.get('project_id') != project_id:
                raise ValueError('Firestore 服務帳號與指定專案不符。')
            from google.cloud import firestore
            from google.oauth2 import service_account
            credentials = service_account.Credentials.from_service_account_info(credentials_info)
            _client = firestore.Client(project=project_id, credentials=credentials, database=database)
            _transactional = firestore.transactional
        if _transactional is None:
            raise ValueError('Firestore 交易服務尚未設定。')
        self.client = _client
        self.document = self.client.document(document_path)
        self._transactional = _transactional
        self._clock = _clock or time.monotonic
        self._ttl = max(2.0, float(read_ttl))
        self._lock = threading.RLock()
        self._cache = None
        self._cache_until = self._failure_until = 0.0
        self.roster = deepcopy(roster)
        self.signature = hashlib.sha256(json.dumps(roster, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        self.backend_id = f'firestore:{project_id}:{database}:{document_path}'

        def initialize(transaction):
            snapshot = self.document.get(transaction=transaction, retry=None, timeout=self.READ_TIMEOUT)
            if snapshot.exists:
                envelope = snapshot.to_dict()
                self._decode(envelope)
                return envelope
            envelope = self._envelope(fresh(self.roster), 0, {})
            transaction.set(self.document, envelope)
            return envelope

        self._remember(self._run_transaction(initialize))

    def _run_transaction(self, callback):
        # The SDK retries aborted transactions; callbacks have no external side
        # effects and perform all reads before staging their single write.
        transaction = self.client.transaction(max_attempts=self.TRANSACTION_ATTEMPTS)
        return self._transactional(callback)(transaction)

    def _decode(self, envelope):
        if not isinstance(envelope, dict) or envelope.get('format') != 1:
            raise GameError('共用牌局資料格式不正確；未重設任何進度。')
        if envelope.get('signature') != self.signature:
            raise GameError('名單版本與已保存牌局不同；未重設任何進度。')
        revision = envelope.get('revision')
        if type(revision) is not int or revision < 0:
            raise GameError('共用牌局版本不正確。')
        try:
            state = json.loads(envelope['payload_json'])
            requests = json.loads(envelope['requests_json'])
        except (KeyError, TypeError, ValueError):
            raise GameError('共用牌局資料不完整；未重設任何進度。') from None
        if not isinstance(state, dict) or state.get('roster') != self.roster or not isinstance(requests, dict):
            raise GameError('共用牌局資料與名單不符。')
        if len(requests) > self.REQUEST_LIMIT:
            raise GameError('共用牌局操作記錄格式不正確。')
        for key, value in requests.items():
            if (not isinstance(key, str) or not re.fullmatch('[0-9a-f]{64}', key)
                    or not isinstance(value, dict) or not isinstance(value.get('session'), str)
                    or not re.fullmatch('[0-9a-f]{64}', value['session'])
                    or type(value.get('revision')) is not int or not 1 <= value['revision'] <= revision
                    or type(value.get('reset')) is not bool):
                raise GameError('共用牌局操作記錄格式不正確。')
        return revision, state, requests

    def _envelope(self, state, revision, requests):
        envelope = dict(format=1, signature=self.signature, revision=revision,
                        payload_json=json.dumps(state, ensure_ascii=False, separators=(',', ':')),
                        requests_json=json.dumps(requests, separators=(',', ':')))
        if len(json.dumps(envelope, ensure_ascii=False).encode()) > 900_000:
            raise GameError('共用牌局資料超過單份文件上限，未儲存此操作。')
        return envelope

    def _project(self, envelope):
        revision, state, _ = self._decode(envelope)
        result = project(state, revision)
        result.update(backendId=self.backend_id, allowLegacyImport=False)
        return result

    def _remember(self, envelope):
        projected = self._project(envelope)
        self._cache = projected
        self._cache_until = self._clock() + self._ttl
        self._failure_until = 0.0
        return deepcopy(projected)

    def _invalidate(self):
        self._cache = None
        self._cache_until = 0.0

    def read(self):
        # This Store is shared via st.cache_resource. The lock avoids a database
        # read per viewer and prevents a slow read replacing a newer local commit.
        with self._lock:
            now = self._clock()
            if now < self._failure_until:
                raise GameError('共用牌局連線中斷，正在重試。')
            if self._cache is not None and now < self._cache_until:
                return deepcopy(self._cache)
            try:
                snapshot = self.document.get(retry=None, timeout=self.READ_TIMEOUT)
                if not snapshot.exists:
                    raise GameError('找不到已建立的共用牌局；未自動建立替代進度。')
                return self._remember(snapshot.to_dict())
            except Exception:
                self._invalidate()
                self._failure_until = self._clock() + self._ttl
                raise

    def apply(self, session_id, request, authorized):
        if not authorized:
            raise GameError('請先在右上角登入主持人。')
        if not isinstance(request, dict):
            raise GameError('操作格式無效。')
        request_id = request.get('id')
        if not isinstance(request_id, str) or not 16 <= len(request_id) <= 80:
            raise GameError('操作編號無效。')
        if not isinstance(session_id, str) or not 1 <= len(session_id) <= 256:
            raise GameError('主持人連線無效。')
        expected = request.get('revision')
        if type(expected) is not int or expected < 0:
            raise GameError('進度版本無效。')
        action = request.get('action')
        if action == 'importLegacy':
            raise GameError('這份共用牌局不接受舊瀏覽器進度。')
        request_key = hashlib.sha256(request_id.encode()).hexdigest()
        session_key = hashlib.sha256(session_id.encode()).hexdigest()

        def update(transaction):
            snapshot = self.document.get(transaction=transaction, retry=None, timeout=self.READ_TIMEOUT)
            if not snapshot.exists:
                raise GameError('找不到已建立的共用牌局；未執行操作。')
            envelope = snapshot.to_dict()
            revision, state, requests = self._decode(envelope)
            previous = requests.get(request_key)
            if previous:
                if previous['session'] != session_key:
                    raise GameError('操作編號重複，請重試。')
                return envelope
            if expected != revision:
                raise GameError('牌局已有更新，已同步最新進度，請重新操作。')
            state = advance(state, action, request.get('args', {}))
            revision += 1
            if action == 'reset':
                requests = {}
            requests[request_key] = dict(session=session_key, revision=revision, reset=action == 'reset')
            if len(requests) > self.REQUEST_LIMIT:
                # Pin the latest reset so a late retry cannot erase a new game.
                reset = {key: value for key, value in requests.items() if value['reset']}
                newest = sorted(((key, value) for key, value in requests.items() if not value['reset']),
                                key=lambda item: item[1]['revision'], reverse=True)
                requests = {**reset, **dict(newest[:self.REQUEST_LIMIT - len(reset)])}
            envelope = self._envelope(state, revision, requests)
            transaction.set(self.document, envelope)
            return envelope

        with self._lock:
            try:
                return self._remember(self._run_transaction(update))
            except Exception:
                # Includes stale revisions and uncertain commits. The next
                # render reads authoritative state instead of acknowledging an
                # old cached snapshot as if the write succeeded.
                self._invalidate()
                self._failure_until = 0.0
                raise
