"""A column type for personal data the server stores encrypted at rest.

EncryptedText(purpose) encrypts on the way into the database and decrypts
on the way out, so models, routers, exports and retention read and write
plain strings as usual. A copy of the database file holds only ciphertext.

- The key is derived from SECRET_KEY, one per purpose
  (app/auth.py::fernet_for_purpose; the same scheme as MFA secrets). Each
  use names a purpose of its own, so one column's key cannot read another's.
- A stored value is "enc1:" plus a Fernet token. The prefix names the
  scheme, so a later scheme can be told apart and read alongside it.
- A stored value without the prefix is returned as it is: plain text
  written before the column was encrypted (on the Teams branch, test
  fixtures only). It is encrypted the next time it is saved.
- None stays None. The database type is Text, so switching a Text column to
  this type needs no migration (app/schema_compare.py compares a
  TypeDecorator as its impl).
- Changing SECRET_KEY makes every stored value unreadable. Such a value
  reads as None and an error is logged, the same as an MFA secret
  (app/auth.py::decrypt_mfa_secret); see docs/DEVELOPMENT.md.

Values are never searched or compared in SQL: Fernet tokens differ on every
write, so a WHERE on such a column matches nothing useful.
"""
from functools import lru_cache

from sqlalchemy.types import Text, TypeDecorator

PREFIX = "enc1:"


@lru_cache(maxsize=None)
def _fernet(secret_key: str, purpose: str):
    # Keyed on the secret too, so a test or a key change gets a fresh key.
    from app.auth import fernet_for_purpose
    return fernet_for_purpose(purpose.encode())


class EncryptedText(TypeDecorator):
    """Text, stored encrypted with the key for `purpose` (a short stable
    string, e.g. "ectlogger-teams-profile-v1"). Never change a purpose once
    data is stored under it."""

    impl = Text
    cache_ok = True

    def __init__(self, purpose: str, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.purpose = purpose

    def _key(self):
        from app.config import settings
        return _fernet(settings.secret_key, self.purpose)

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, str):
            raise TypeError(f"EncryptedText needs a str, got {type(value).__name__}")
        return PREFIX + self._key().encrypt(value.encode()).decode()

    def process_result_value(self, value, dialect):
        if value is None or not value.startswith(PREFIX):
            return value
        try:
            return self._key().decrypt(value[len(PREFIX):].encode()).decode()
        except Exception:
            from app.logger import logger
            logger.error("CRYPTO", f"Could not decrypt a stored {self.purpose} value; was SECRET_KEY changed?")
            return None
