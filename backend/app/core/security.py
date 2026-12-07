from __future__ import annotations

import hashlib
import hmac

SIGNATURE_PREFIX = "sha256="


def verify_meta_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """
    Validate Meta's ``X-Hub-Signature-256`` header against the raw request body.

    Meta signs every webhook payload with HMAC-SHA256 using the app secret. Without
    this check anyone who discovers the webhook URL could inject fake customer
    messages, burn LLM tokens and reserve real inventory.
    """
    if not app_secret or not signature_header:
        return False
    if not signature_header.startswith(SIGNATURE_PREFIX):
        return False

    expected = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    received = signature_header.removeprefix(SIGNATURE_PREFIX)
    return hmac.compare_digest(expected, received)
