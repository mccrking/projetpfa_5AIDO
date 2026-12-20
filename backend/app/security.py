import hashlib, hmac, json, secrets
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from pwdlib import PasswordHash

passwords = PasswordHash.recommended()


def token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token():
    return secrets.token_urlsafe(32)


class Cipher:
    def __init__(self, key):
        self.fernet = Fernet(key.encode("ascii"))
        self.digest_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=b"pfa-mutation-digest-v1",
        ).derive(key.encode("ascii"))

    def seal(self, data):
        return self.fernet.encrypt(
            json.dumps(
                data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        ).decode("ascii")

    def open(self, value):
        return json.loads(self.fernet.decrypt(value.encode("ascii")))

    def fingerprint(self, data):
        return hmac.new(
            self.digest_key,
            json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
