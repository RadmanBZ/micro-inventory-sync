import hashlib
import hmac

from app.core.security import verify_meta_signature

SECRET = "s3cret"
BODY = b'{"object":"instagram"}'


def _sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_valid_signature_is_accepted():
    assert verify_meta_signature(BODY, _sign(BODY), SECRET)


def test_tampered_body_is_rejected():
    assert not verify_meta_signature(BODY + b" ", _sign(BODY), SECRET)


def test_wrong_secret_is_rejected():
    assert not verify_meta_signature(BODY, _sign(BODY, "other"), SECRET)


def test_missing_header_or_prefix_is_rejected():
    assert not verify_meta_signature(BODY, None, SECRET)
    assert not verify_meta_signature(BODY, _sign(BODY).removeprefix("sha256="), SECRET)


def test_unconfigured_secret_fails_closed():
    assert not verify_meta_signature(BODY, _sign(BODY, ""), "")
