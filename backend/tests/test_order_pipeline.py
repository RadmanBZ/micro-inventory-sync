from sqlalchemy import select

from app.models import Order, OrderItem, Product
from app.services.instagram_service import process_text_message
from tests.conftest import PAGE_ID


async def _reload(session, model, obj_id):
    session.expire_all()
    return (await session.execute(select(model).where(model.id == obj_id))).scalar_one()


async def test_extracted_items_reserve_stock(session, shop_with_products, fake_extraction):
    _, oud, _ = shop_with_products
    fake_extraction["result"] = {
        "customer_name": "Ahmed",
        "shipping_address": "Al Khuwair, Muscat",
        "items": [{"product_name": "Oud Royal 100ml", "quantity": 2}],
    }

    await process_text_message(
        session,
        recipient_page_id=PAGE_ID,
        sender_id="cust-1",
        message_text="ابي ٢ عود رويال",
        message_id="mid-1",
    )

    oud = await _reload(session, Product, oud.id)
    assert oud.reserved_stock == 2
    order = (await session.execute(select(Order))).scalar_one()
    assert order.customer_name == "Ahmed"
    assert "ابي ٢ عود رويال" in order.raw_chat_log


async def test_insufficient_stock_is_not_reserved(session, shop_with_products, fake_extraction):
    _, _, musk = shop_with_products  # stock = 1
    fake_extraction["result"] = {
        "customer_name": "",
        "shipping_address": "",
        "items": [{"product_name": "White Musk", "quantity": 3}],
    }

    await process_text_message(session, recipient_page_id=PAGE_ID, sender_id="c", message_text="3 musk")

    musk = await _reload(session, Product, musk.id)
    assert musk.reserved_stock == 0
    assert (await session.execute(select(OrderItem))).first() is None


async def test_duplicate_delivery_is_processed_once(session, shop_with_products, fake_extraction):
    for _ in range(3):
        await process_text_message(
            session,
            recipient_page_id=PAGE_ID,
            sender_id="c",
            message_text="hello",
            message_id="same-mid",
        )

    assert fake_extraction["calls"] == 1
    order = (await session.execute(select(Order))).scalar_one()
    assert order.raw_chat_log.count("hello") == 1


async def test_new_extraction_replaces_previous_reservation(session, shop_with_products, fake_extraction):
    _, oud, _ = shop_with_products
    fake_extraction["result"] = {
        "customer_name": "",
        "shipping_address": "",
        "items": [{"product_name": "Oud Royal 100ml", "quantity": 3}],
    }
    await process_text_message(
        session, recipient_page_id=PAGE_ID, sender_id="c", message_text="3 oud", message_id="m1"
    )

    # Customer changes their mind: the order is re-extracted from the full chat.
    fake_extraction["result"]["items"] = [{"product_name": "Oud Royal 100ml", "quantity": 1}]
    await process_text_message(
        session, recipient_page_id=PAGE_ID, sender_id="c", message_text="actually 1", message_id="m2"
    )

    oud = await _reload(session, Product, oud.id)
    assert oud.reserved_stock == 1


async def test_like_wildcards_do_not_match_everything(session, shop_with_products, fake_extraction):
    _, oud, musk = shop_with_products
    oud_id, musk_id = oud.id, musk.id
    fake_extraction["result"] = {
        "customer_name": "",
        "shipping_address": "",
        "items": [{"product_name": "%", "quantity": 1}],
    }

    await process_text_message(session, recipient_page_id=PAGE_ID, sender_id="c", message_text="%")

    assert (await _reload(session, Product, oud_id)).reserved_stock == 0
    assert (await _reload(session, Product, musk_id)).reserved_stock == 0


async def test_unknown_page_is_ignored(session, shop_with_products, fake_extraction):
    await process_text_message(session, recipient_page_id="unknown", sender_id="c", message_text="hi")
    assert fake_extraction["calls"] == 0
    assert (await session.execute(select(Order))).first() is None
