"""Cryptography of the agency: AES-256-GCM for personal data, HMAC-SHA256 for signatures, keys for both.

The data key has 256 bits. The public version gets it from the settings (AGENCY_DATA_KEY), the local version
makes one in the data folder. To rotate it, put a new key in front of the old one, separated by a comma, and restart:
everything is encrypted again with the first key, then the old one can be removed.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
except ImportError:  # only the local version may run like this, see load()
    AESGCM = InvalidTag = None

MARK = "aes1:"
keys = {}  # short name of a key: the key. The first one encrypts, the others only decrypt
ready = AESGCM is not None


def derive(key, purpose):
    """One secret, but a separate key for every purpose, so that a signature key never encrypts and the other way round."""
    return hmac.new(key, purpose.encode(), hashlib.sha256).digest()


def load(folder, public):
    """Reads the data key. Called once, before the database opens."""
    given = os.environ.get("AGENCY_DATA_KEY", "")
    if public and not (given and ready):
        raise SystemExit("The public version needs AGENCY_DATA_KEY (make one with: openssl rand -base64 32) and the cryptography package.")
    if not given:
        path = folder / "secret.key"
        if not path.exists():
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(new_key())
        given = path.read_text()
    keys.clear()
    for part in given.split(","):
        key = base64.b64decode(part.strip(), validate=True)
        if len(key) != 32:
            raise SystemExit("AGENCY_DATA_KEY must hold 32 bytes in base64. Make one with: openssl rand -base64 32")
        keys[hashlib.sha256(b"name" + key).hexdigest()[:8]] = key


def new_key():
    return base64.b64encode(secrets.token_bytes(32)).decode()


def current():
    """The beginning of every value that is encrypted with the newest key."""
    return f"{MARK}{next(iter(keys))}:"


def encrypt(data, purpose="data"):
    name, key = next(iter(keys.items()))
    nonce = secrets.token_bytes(12)  # new for every value, GCM must never see one twice
    return name, nonce + AESGCM(derive(key, purpose)).encrypt(nonce, data, name.encode())


def decrypt(name, data, purpose="data"):
    """Raises ValueError when the key is unknown or somebody changed the data."""
    if name not in keys or not ready:
        raise ValueError("The key for this data is missing")
    try:
        return AESGCM(derive(keys[name], purpose)).decrypt(data[:12], data[12:], name.encode())
    except InvalidTag:
        raise ValueError("This data was changed or damaged")


def seal(text):
    """Encrypts a text for the database. Empty values stay empty."""
    if not text or not ready:
        return text
    name, data = encrypt(text.encode())
    return f"{MARK}{name}:{base64.b64encode(data).decode()}"


def unseal(value, strict=False):
    """The text behind a sealed value. Anything else comes back as it is."""
    if not (isinstance(value, str) and value.startswith(MARK)):
        return value
    try:
        _, name, data = value.split(":", 2)
        return decrypt(name, base64.b64decode(data, validate=True)).decode()
    except ValueError:
        if strict:
            raise
        return "[cannot be decrypted]"


def sign(purpose, message, key=None):
    return hmac.new(derive(key or next(iter(keys.values())), purpose), message.encode(), hashlib.sha256).hexdigest()


def signed(purpose, message, signature):
    """True when one of our keys made this signature."""
    return any(hmac.compare_digest(sign(purpose, message, k), signature) for k in keys.values())


def ticket(purpose, values, seconds):
    """A short-lived signed note that the browser carries between two steps. It can be read, but not changed."""
    body = base64.urlsafe_b64encode(json.dumps([int(time.time()) + seconds, values]).encode()).decode()
    return f"{body}.{sign(purpose, body)}"


def open_ticket(purpose, text):
    body, _, signature = text.partition(".")
    if not signed(purpose, body, signature):
        return None
    until, values = json.loads(base64.urlsafe_b64decode(body))
    return values if until > time.time() else None
