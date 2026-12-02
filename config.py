"""Private server configuration. Values from here never enter component props."""
from functools import lru_cache
import ipaddress
import re
from urllib.parse import quote
from auth import password_hash


class ConfigurationError(ValueError):
    pass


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
    if not isinstance(password, str) or not password.strip() or not 12 <= len(password) <= 256:
        raise ConfigurationError('請在網站 Secrets 設定至少 12 字元的主持人密碼。')
    return _cached_password_hash(password)
