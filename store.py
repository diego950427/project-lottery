"""Transactional shared state; PostgreSQL in production, explicit SQLite in tests."""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from game import GameError, fresh, advance, project


class Store:
    def __init__(self, dsn, roster):
        self.dsn = dsn
        self.roster = roster
        self.signature = hashlib.sha256(json.dumps(roster, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        self.sqlite = dsn.startswith('sqlite:///')
        if not self.sqlite and not dsn.startswith(('postgresql://', 'postgres://')):
            raise ValueError('需要設定 PostgreSQL 連線網址。')
        self.table = 'lottery_state' if self.sqlite else 'lottery_private.state'
        self.requests = 'lottery_requests' if self.sqlite else 'lottery_private.requests'
        self.games = 'lottery_games' if self.sqlite else 'lottery_private.games'
        with self.connection() as db:
            if not self.sqlite:
                db.execute('CREATE SCHEMA IF NOT EXISTS lottery_private')
                db.execute('REVOKE ALL ON SCHEMA lottery_private FROM PUBLIC')
            db.execute(f'CREATE TABLE IF NOT EXISTS {self.table} '
                       '(id INTEGER PRIMARY KEY, signature TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL)')
            db.execute(f'CREATE TABLE IF NOT EXISTS {self.requests} '
                       '(request_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, revision INTEGER NOT NULL)')
            db.execute(f'CREATE TABLE IF NOT EXISTS {self.games} '
                       '(game_id TEXT PRIMARY KEY, signature TEXT NOT NULL, revision INTEGER NOT NULL, '
                       'payload TEXT NOT NULL, archived_at TEXT NOT NULL)')
            self.execute(db, f'INSERT INTO {self.table} VALUES (?, ?, ?, ?) ON CONFLICT (id) DO NOTHING',
                         (1, self.signature, 0, json.dumps(fresh(roster), ensure_ascii=False)))

    @contextmanager
    def connection(self):
        if self.sqlite:
            db = sqlite3.connect(self.dsn[len('sqlite:///'):], timeout=15)
        else:
            import psycopg
            db = psycopg.connect(self.dsn, connect_timeout=8, prepare_threshold=None)
        try:
            with db:
                yield db
        finally:
            db.close()

    def execute(self, db, sql, values=()):
        return db.execute(sql if self.sqlite else sql.replace('?', '%s'), values)

    def row(self, db, lock=False):
        suffix = ' FOR UPDATE' if lock and not self.sqlite else ''
        signature, revision, payload = db.execute(
            f'SELECT signature, revision, payload FROM {self.table} WHERE id=1{suffix}').fetchone()
        if signature != self.signature:
            raise GameError('名單版本與已保存牌局不同；請先備份並處理名單變更。')
        return revision, json.loads(payload)

    def read(self):
        with self.connection() as db:
            revision, state = self.row(db)
            return project(state, revision)

    def apply(self, session_id, request, authorized):
        if not authorized:
            raise GameError('請先在右上角登入主持人。')
        request_id = request.get('id')
        if not isinstance(request_id, str) or not 16 <= len(request_id) <= 80:
            raise GameError('操作編號無效。')
        expected = request.get('revision')
        if type(expected) is not int or expected < 0:
            raise GameError('進度版本無效。')
        with self.connection() as db:
            if self.sqlite:
                db.execute('BEGIN IMMEDIATE')
            revision, state = self.row(db, lock=True)
            previous = self.execute(db, f'SELECT session_id FROM {self.requests} WHERE request_id=?', (request_id,)).fetchone()
            if previous:
                if previous[0] != session_id:
                    raise GameError('操作編號重複，請重試。')
                return project(state, revision)
            if expected != revision:
                raise GameError('牌局已有更新，已同步最新進度，請重新操作。')
            action = request.get('action')
            if action == 'importLegacy' and revision != 0:
                raise GameError('共用牌局已有進度，不能匯入並覆寫現有資料。')
            next_state = advance(state, action, request.get('args', {}))
            if action == 'reset':
                # Archive and replace within the same transaction: a restart or
                # failed write cannot lose the previous classroom session.
                self.execute(db, f'INSERT INTO {self.games} VALUES (?, ?, ?, ?, ?) '
                             'ON CONFLICT (game_id) DO NOTHING',
                             (state['gameId'], self.signature, revision,
                              json.dumps(state, ensure_ascii=False), datetime.now(timezone.utc).isoformat()))
            state = next_state
            revision += 1
            self.execute(db, f'UPDATE {self.table} SET revision=?, payload=? WHERE id=1',
                         (revision, json.dumps(state, ensure_ascii=False)))
            self.execute(db, f'INSERT INTO {self.requests} VALUES (?, ?, ?)', (request_id, session_id, revision))
            return project(state, revision)
