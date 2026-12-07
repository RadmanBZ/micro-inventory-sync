import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database import async_session_factory
from app.main import app
from app.models import Order
from tests.conftest import PAGE_ID

URL = "/api/v1/instagram/webhook"


def _signed(payload: dict) -> tuple[bytes, dict]:
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(b"test-app-secret", body, hashlib.sha256).hexdigest()
    return body, {"X-Hub-Signature-256": sig, "Content-Type": "application/json"}


def _dm(text: str, mid: str) -> dict:
    return {
        "object": "instagram",
        "entry": [
            {
                "messaging": [
                    {
                        "sender": {"id": "cust-9"},
                        "recipient": {"id": PAGE_ID},
                        "message": {"mid": mid, "text": text},
                    }
                ]
            }
        ],
    }


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/api/v1/health").json()["status"] == "healthy"


def test_subscription_challenge(client):
    params = {"hub.mode": "subscribe", "hub.verify_token": "test-verify-token", "hub.challenge": "42"}
    res = client.get(URL, params=params)
    assert res.status_code == 200 and res.text == "42"


def test_subscription_wrong_token(client):
    params = {"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"}
    assert client.get(URL, params=params).status_code == 403


def test_unsigned_payload_is_rejected(client):
    assert client.post(URL, json=_dm("hi", "m1")).status_code == 401


def test_invalid_json_with_valid_signature(client):
    body = b"not-json"
    sig = "sha256=" + hmac.new(b"test-app-secret", body, hashlib.sha256).hexdigest()
    res = client.post(URL, content=body, headers={"X-Hub-Signature-256": sig})
    assert res.status_code == 400


async def test_signed_payload_is_accepted_and_processed(shop_with_products, fake_extraction):
    body, headers = _signed(_dm("salam", "m-42"))
    with TestClient(app) as c:
        res = c.post(URL, content=body, headers=headers)
    assert res.status_code == 200
    assert res.json() == {"status": "accepted"}

    async with async_session_factory() as s:
        order = (await s.execute(select(Order))).scalar_one()
        assert "salam" in order.raw_chat_log
