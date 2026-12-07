import os
import tempfile

# Settings are read once at import time, so configure the environment first.
_DB_DIR = tempfile.mkdtemp(prefix="mis-tests-")
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{_DB_DIR}/test.db"
os.environ["META_APP_SECRET"] = "test-app-secret"
os.environ["INSTAGRAM_WEBHOOK_VERIFY_TOKEN"] = "test-verify-token"
os.environ["GEMINI_API_KEY"] = ""

from decimal import Decimal  # noqa: E402

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlmodel import SQLModel  # noqa: E402

from app.database import async_session_factory, engine  # noqa: E402
from app.models import Product, Shop  # noqa: E402

PAGE_ID = "page-123"


@pytest_asyncio.fixture(autouse=True)
async def fresh_db():
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
        await conn.run_sync(SQLModel.metadata.create_all)
    yield


@pytest_asyncio.fixture
async def session():
    async with async_session_factory() as s:
        yield s


@pytest_asyncio.fixture
async def shop_with_products(session):
    shop = Shop(name="Muscat Perfumes", instagram_page_id=PAGE_ID, opensooq_credentials={})
    session.add(shop)
    await session.flush()
    oud = Product(shop_id=shop.id, title="Oud Royal 100ml", sku="OUD-100", price=Decimal("25.000"), stock=5)
    musk = Product(shop_id=shop.id, title="White Musk", sku="MSK-01", price=Decimal("8.500"), stock=1)
    session.add_all([oud, musk])
    await session.commit()
    return shop, oud, musk


@pytest.fixture
def fake_extraction(monkeypatch):
    """Replace the Gemini call with a deterministic stub; returns a setter."""
    state = {"result": {"customer_name": "", "shipping_address": "", "items": []}, "calls": 0}

    async def _fake(chat_log: str) -> dict:
        state["calls"] += 1
        return state["result"]

    monkeypatch.setattr("app.services.instagram_service.extract_order_from_chat", _fake)
    return state
