"""Password hashes: PBKDF2-SHA256 with a salt each. Apart from app.py, so that tools/set_password.py can make one without
starting the server."""
import hashlib
import secrets

ROUNDS = 600_000  # hashes made with fewer rounds still work, and are redone at the next sign-in
SHORTEST, LONGEST = 8, 256


def problem(pw: str) -> str:
    """Why this can't be a password, or ''."""
    if len(pw) < SHORTEST:
        return f"Pick a password of at least {SHORTEST} characters."
    return f"That password is too long ({LONGEST} characters at most)." if len(pw) > LONGEST else ""


def make(pw: str) -> str:
    salt = secrets.token_bytes(16)
    return f"pbkdf2${ROUNDS}${salt.hex()}${hashlib.pbkdf2_hmac('sha256', pw.encode(), salt, ROUNDS).hex()}"


def fits(pw: str, stored: str) -> bool:
    try:
        _, n, salt, want = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(n)).hex()
    except ValueError:
        return False
    return secrets.compare_digest(got, want)


def stale(stored: str) -> bool:
    try:
        return int(stored.split("$")[1]) < ROUNDS
    except (ValueError, IndexError):
        return True
