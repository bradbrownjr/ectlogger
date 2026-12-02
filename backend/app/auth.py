import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
import bcrypt
import pyotp
from cryptography.fernet import Fernet
from joserfc import jwt
from joserfc.errors import InvalidClaimError, JoseError
from joserfc.jwk import OctKey
from app.config import settings
from app.derived_keys import MFA_SECRET_PURPOSE, fernet_from_secret
from app.logger import logger
from itsdangerous import BadSignature, URLSafeTimedSerializer
from app.session_config import DEFAULT_SESSION_LIFETIME_DAYS

serializer = URLSafeTimedSerializer(settings.secret_key)

# Passwords longer than this are rejected at the schema layer (see
# schemas.py) rather than silently truncated -- bcrypt itself ignores
# anything past 72 bytes, so a longer password would still "work" but
# wouldn't mean what the user thinks it means.
MAX_PASSWORD_BYTES = 72

# Industry-standard composition policy (OWASP ASVS / common enterprise AD
# baseline): 12+ characters, at least one of each character class. Applies
# only to self-service/admin-set passwords via PasswordSetRequest -- not to
# admin-issued one-time temporary passwords (generate_temporary_password),
# which are never typed by a human and are replaced on first use.
MIN_PASSWORD_LENGTH = 12
_PASSWORD_SPECIAL_CHARS = "!@#$%^&*()_+-=[]{}|;:'\",.<>/?`~\\"


def validate_password_strength(password: str) -> Optional[str]:
    """Returns an error message if the password fails the composition
    policy, or None if it passes."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not any(c.islower() for c in password):
        return "Password must include at least one lowercase letter."
    if not any(c.isupper() for c in password):
        return "Password must include at least one uppercase letter."
    if not any(c.isdigit() for c in password):
        return "Password must include at least one number."
    if not any(c in _PASSWORD_SPECIAL_CHARS for c in password):
        return "Password must include at least one special character."
    return None

MAX_FAILED_PASSWORD_ATTEMPTS = 5
PASSWORD_LOCKOUT_MINUTES = 15
BACKUP_CODE_COUNT = 8


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        # Corrupt/foreign hash -- fail closed rather than raise.
        return False


def generate_temporary_password() -> str:
    """Admin-issued reset password, shown once."""
    return secrets.token_urlsafe(12)


def fernet_for_purpose(purpose: bytes) -> Fernet:
    """A Fernet key derived from SECRET_KEY, distinct per purpose, for secrets
    the server must be able to read back (MFA secrets, backup target
    credentials). Rotating SECRET_KEY makes everything encrypted with it
    unreadable."""
    return fernet_from_secret(settings.secret_key, purpose)


def _mfa_fernet() -> Fernet:
    return fernet_for_purpose(MFA_SECRET_PURPOSE)


def encrypt_mfa_secret(secret: str) -> str:
    return _mfa_fernet().encrypt(secret.encode()).decode()


def decrypt_mfa_secret(token: str) -> Optional[str]:
    """Returns None on any decrypt failure (corrupt data, or secret_key was
    rotated since encryption) -- callers treat that the same as "never
    enrolled" and prompt re-enrollment rather than erroring."""
    try:
        return _mfa_fernet().decrypt(token.encode()).decode()
    except Exception:
        return None


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def totp_provisioning_uri(secret: str, account_label: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=account_label, issuer_name=settings.app_name)


def verify_totp_code(secret: str, code: str) -> bool:
    code = (code or "").strip().replace(" ", "")
    if not code:
        return False
    # valid_window=1 tolerates ~30s of clock drift on either side.
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def current_totp_codes(secret: str) -> tuple[str, str]:
    """(current_code, previous_code) for display to NCS during over-the-air
    identity verification -- the previous window is included because the
    code can roll over mid-sentence while the operator is reading it aloud.
    Unlike verify_totp_code, this never accepts caller input; it only reads
    the server's own clock, so there is no untrusted data to validate."""
    totp = pyotp.TOTP(secret)
    now = datetime.now(timezone.utc)
    return totp.now(), totp.at(now - timedelta(seconds=30))


def generate_backup_codes(count: int = BACKUP_CODE_COUNT) -> list[str]:
    return [secrets.token_hex(5) for _ in range(count)]  # 40 bits of entropy each


def hash_backup_code(code: str) -> str:
    # Plain SHA-256, not a slow KDF -- there's nothing to brute-force from a
    # stolen hash of 40 bits of random entropy, unlike a user-chosen password.
    return hashlib.sha256(code.strip().lower().encode()).hexdigest()


# ========== JWT ENCODE / DECODE ==========
# The only place joserfc is called. Sign-in tokens are HS256, signed with
# SECRET_KEY; no other algorithm is accepted, whatever settings.algorithm
# says. https://jose.authlib.org/en/guide/jwt/
JWT_ALGORITHM = "HS256"


class _AccessTokenClaims(jwt.JWTClaimsRegistry):
    """The claim checks python-jose 3.5.0 made by default (jose/jwt.py
    decode and _validate_claims), so tokens accepted before the switch to
    joserfc (2026-12-01) are accepted after it and nothing more.

    Inherited unchanged: exp in the past is refused (no leeway, and exp is
    optional), nbf in the future is refused, sub and jti must be strings.
    Changed here: iat is only type-checked, as python-jose did; joserfc would
    also refuse an iat ahead of the server clock, which would sign a browser
    out after a clock step back. python-jose refused any token carrying aud
    or at_hash when the caller gave no audience or access token; ours never
    do, so those claims are refused outright."""

    def validate_iat(self, value) -> None:
        if not isinstance(value, (int, float)):
            raise InvalidClaimError("iat", "Claim 'iat' must be a NumericDate value")

    def validate_aud(self, value) -> None:
        raise InvalidClaimError("aud", "Sign-in tokens carry no audience")

    def validate_at_hash(self, value) -> None:
        raise InvalidClaimError("at_hash", "Sign-in tokens carry no at_hash")


def _jwt_key() -> OctKey:
    # Built per call so a changed settings.secret_key (tests) takes effect.
    return OctKey.import_key(settings.secret_key)


def encode_jwt(claims: dict) -> str:
    """Sign claims as an HS256 JWT. datetime exp/iat/nbf become NumericDate."""
    return jwt.encode({"alg": JWT_ALGORITHM}, claims, _jwt_key(), algorithms=[JWT_ALGORITHM])


def decode_jwt(token: str) -> dict:
    """The claims of a token this server signed, checked as described on
    _AccessTokenClaims. Raises joserfc's JoseError (or ValueError for an
    unusable key) on anything else; verify_token turns that into None."""
    claims = jwt.decode(token, _jwt_key(), algorithms=[JWT_ALGORITHM]).claims
    if not isinstance(claims, dict):
        raise JoseError("Invalid payload: must be a JSON object")
    _AccessTokenClaims().validate(claims)
    return claims


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    # Every login route passes the Admin-configured lifetime; the default
    # only covers a caller that doesn't (tests, scripts).
    expire = now + (expires_delta or timedelta(days=DEFAULT_SESSION_LIFETIME_DAYS))
    # iat ties the token to the account it was issued to: see token_issued_to.
    to_encode.update({"exp": expire, "iat": int(now.timestamp())})
    # sid names this browser session, so admin mode opened in one browser is
    # not open in another (app/admin_mode.py). A renewal passes the old sid.
    if not to_encode.get("sid"):
        to_encode["sid"] = secrets.token_urlsafe(16)
    logger.debug("AUTH", f"Creating JWT for sub={to_encode.get('sub')}")
    return encode_jwt(to_encode)


def token_issued_to(payload: dict, user, lifetime_days: int) -> bool:
    """False when the token is older than the account it names.

    A token carries only the account id, and SQLite hands a freed id to the
    next new account when the highest one is deleted or merged away. Without
    this, a browser still signed in to the old account would open the new
    one. A token from before iat was added (2026-10-28) is dated from its
    expiry less the session lifetime, the same lifetime it was issued with
    unless an admin has since changed it.
    """
    created = user.created_at
    if created is None:
        return True
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    issued = payload.get("iat")
    if issued is None:
        exp = payload.get("exp")
        if exp is None:
            return False
        issued = exp - lifetime_days * 24 * 60 * 60
    # created_at is stored to the second; a token issued in the same second
    # as its account is that account's.
    return int(issued) >= int(created.timestamp())


def verify_token(token: str, client_ip: str = None):
    try:
        return decode_jwt(token)
    except JoseError as e:
        if client_ip:
            logger.auth_failure(f"JWT decode error: {type(e).__name__}: {str(e)}", client_ip)
        else:
            logger.warning("AUTH", f"JWT decode error: {type(e).__name__}: {str(e)}")
        return None
    except Exception as e:
        if client_ip:
            logger.auth_failure(f"Unexpected error decoding token: {type(e).__name__}: {str(e)}", client_ip)
        else:
            logger.error("AUTH", f"Unexpected error decoding token: {type(e).__name__}: {str(e)}")
        return None


def create_magic_link_token(email: str) -> str:
    """Create a magic link token that expires based on config setting"""
    return serializer.dumps(email, salt='magic-link')


def verify_magic_link_token(token: str, max_age: int = None) -> Optional[str]:
    """Verify magic link token with configurable expiry"""
    from app.config import settings
    if max_age is None:
        max_age = settings.magic_link_expire_days * 24 * 60 * 60  # Convert days to seconds
    try:
        email = serializer.loads(token, salt='magic-link', max_age=max_age)
        return email
    except:
        return None


def magic_link_email_ignoring_age(token: str) -> Optional[str]:
    """The address a magic link was issued for, however old, if this server
    signed it; None for a forged or mangled token. Only for offering a fresh
    link in place of an expired one (it goes to this same address), never
    for signing anyone in."""
    try:
        return serializer.loads(token, salt='magic-link')
    except BadSignature:
        return None
