"""Password check lives exclusively on the Python server."""
from collections import defaultdict, deque
import hashlib
import hmac
import secrets
import threading
import time


def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600_000).hex()
    return f'pbkdf2_sha256$600000${salt}${digest}'


def verify(password, encoded):
    if not isinstance(password, str) or len(password) > 256:
        return False
    try:
        method, iterations, salt, expected = encoded.split('$')
        if method != 'pbkdf2_sha256' or int(iterations) != 600_000:
            return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), int(iterations)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


class LoginLimiter:
    def __init__(self):
        self.lock = threading.Lock()
        self.attempts = defaultdict(deque)

    def allow(self, session):
        now = time.monotonic()
        with self.lock:
            for key in list(self.attempts):
                queue = self.attempts[key]
                while queue and queue[0] < now - 60:
                    queue.popleft()
                if not queue:
                    del self.attempts[key]
            for key, limit in ((session, 5), ('__global__', 50)):
                if len(self.attempts[key]) >= limit:
                    return False
            self.attempts[session].append(now)
            self.attempts['__global__'].append(now)
            return True
