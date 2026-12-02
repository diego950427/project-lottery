"""Private server configuration. Values from here never enter component props."""
from functools import lru_cache
from collections.abc import Mapping
import hashlib
import ipaddress
import re
from urllib.parse import quote, urlsplit
from auth import password_hash


class ConfigurationError(ValueError):
    pass


FIREBASE_PROJECT_ID = 'project-lottery-fb63f'


def backend_name(setting):
    """A failed Firestore setup must never silently start another database."""
    backend = setting('LOTTERY_BACKEND', 'firestore')
    if not isinstance(backend, str):
        raise ConfigurationError('資料庫類型設定不正確。')
    backend = backend.strip().lower()
    if backend not in ('firestore', 'postgresql'):
        raise ConfigurationError('LOTTERY_BACKEND 必須設定為 firestore 或 postgresql。')
    return backend


def backend_identity(backend, connection):
    """Public source identifier: no account, password, or service key material."""
    if backend == 'firestore':
        return (f"firestore:{connection['project_id']}:{connection['database']}:"
                'lottery_private/shared_state')
    try:
        parts = urlsplit(connection['dsn'])
        # Credentials may rotate without changing the shared data source.
        source = f'{parts.hostname or ""}:{parts.port or 5432}{parts.path}'
    except (KeyError, TypeError, ValueError):
        raise ConfigurationError('資料庫連線格式不正確。') from None
    return 'postgresql:' + hashlib.sha256(source.encode('utf-8')).hexdigest()


def firestore_config(setting):
    """Read an explicit service account from private Streamlit Secrets only.

    No filesystem key lookup or application-default credentials are used. The
    account and target must both match this deployment's Firebase project.
    """
    project = setting('LOTTERY_FIREBASE_PROJECT_ID', FIREBASE_PROJECT_ID)
    database = setting('LOTTERY_FIRESTORE_DATABASE', '(default)')
    if project != FIREBASE_PROJECT_ID:
        raise ConfigurationError('Firebase 專案設定與此網站的專案不一致。')
    if database != '(default)':
        raise ConfigurationError('此網站使用 Firestore 的 (default) 資料庫。')
    configured = setting('FIREBASE_SERVICE_ACCOUNT', None)
    if not isinstance(configured, Mapping):
        raise ConfigurationError('請在網站 Secrets 設定 FIREBASE_SERVICE_ACCOUNT 服務帳號。')
    if configured.get('type') != 'service_account' or configured.get('project_id') != project:
        raise ConfigurationError('Firebase 服務帳號類型或專案不正確。')
    email = configured.get('client_email')
    if not isinstance(email, str) or not re.fullmatch(
            r'[a-zA-Z0-9._-]+@' + re.escape(project) + r'\.iam\.gserviceaccount\.com', email):
        raise ConfigurationError('Firebase 服務帳號信箱格式不正確。')
    if configured.get('token_uri') != 'https://oauth2.googleapis.com/token':
        raise ConfigurationError('Firebase 服務帳號權杖網址不正確。')
    private_key = configured.get('private_key')
    if not isinstance(private_key, str):
        raise ConfigurationError('Firebase 服務帳號缺少有效私鑰。')
    private_key = private_key.replace('\\n', '\n').strip() + '\n'
    if not (private_key.startswith('-----BEGIN PRIVATE KEY-----\n')
            and private_key.endswith('\n-----END PRIVATE KEY-----\n')):
        raise ConfigurationError('Firebase 私鑰格式不正確，請保留完整的 PEM 內容。')
    # Use only the standard fields required by google-auth; arbitrary endpoints
    # from pasted configuration cannot redirect credential exchange.
    credentials = dict(type='service_account', project_id=project,
                       client_email=email, token_uri='https://oauth2.googleapis.com/token',
                       private_key=private_key)
    for name in ('private_key_id', 'client_id'):
        value = configured.get(name)
        if value is not None:
            if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value):
                raise ConfigurationError('Firebase 服務帳號識別欄位格式不正確。')
            credentials[name] = value
    return dict(project_id=project, database=database, credentials=credentials)


def database_url(setting):
    """Accept the original DSN or safely encode separate connection fields."""
    configured = setting('LOTTERY_DATABASE_URL')
    if configured:
        if not isinstance(configured, str) or not configured.startswith(
                ('postgresql://', 'postgres://', 'sqlite:///')):
            raise ConfigurationError('資料庫連線格式不正確，請檢查網站 Secrets 設定。')
        return configured
    host = setting('LOTTERY_DATABASE_HOST')
    user = setting('LOTTERY_DATABASE_USER')
    password = setting('LOTTERY_DATABASE_PASSWORD')
    database = setting('LOTTERY_DATABASE_NAME', 'postgres')
    if not all(isinstance(value, str) and value.strip() for value in (host, user, password, database)):
        raise ConfigurationError('共用牌局尚未完成資料庫連線設定。')
    host = host.strip()
    if ':' in host:
        try:
            host = '[' + str(ipaddress.IPv6Address(host.strip('[]'))) + ']'
        except ValueError:
            raise ConfigurationError('資料庫主機格式不正確。') from None
    elif not re.fullmatch(r'[A-Za-z0-9.-]+', host):
        raise ConfigurationError('資料庫主機格式不正確。')
    port = setting('LOTTERY_DATABASE_PORT', 5432)
    if isinstance(port, bool) or not re.fullmatch(r'[0-9]{1,5}', str(port)) or not 1 <= int(port) <= 65535:
        raise ConfigurationError('資料庫連接埠設定不正確。')
    return (f'postgresql://{quote(user, safe="")}:{quote(password, safe="")}@'
            f'{host}:{int(port)}/{quote(database, safe="")}?sslmode=require')


@lru_cache(maxsize=8)
def _cached_password_hash(password):
    # Memory only: no disk cache, logging, or browser transmission.
    return password_hash(password)


def host_password_hash(setting):
    encoded = setting('LOTTERY_HOST_PASSWORD_HASH')
    if encoded:
        if not isinstance(encoded, str) or not re.fullmatch(
                r'pbkdf2_sha256\$600000\$[0-9a-f]{32}\$[0-9a-f]{64}', encoded):
            raise ConfigurationError('主持人密碼雜湊格式不正確，請檢查網站 Secrets 設定。')
        return encoded
    password = setting('LOTTERY_HOST_PASSWORD')
    if not isinstance(password, str) or not password.strip() or not 4 <= len(password) <= 256:
        raise ConfigurationError('請在網站 Secrets 設定至少 4 字元的主持人密碼。')
    return _cached_password_hash(password)
