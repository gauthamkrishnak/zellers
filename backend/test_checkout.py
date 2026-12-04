import asyncio
from io import BytesIO
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from PIL import Image

from auth import create_access_token
from chat import _get_current_user_from_token, create_socket_token
from database import SessionLocal
import main
from reconcile_payment import reconcile
from models import Cart, OrderItem, Payment, PendingPayment, Product, User
from schemas import PaymentVerifyRequest


class CheckoutTests(unittest.TestCase):
    def test_chat_credentials_have_distinct_audience(self):
        with SessionLocal() as db:
            user = User(email=f"chat-{uuid4().hex}@example.com", hashed_password="unused")
            db.add(user)
            db.commit()
            access_token = create_access_token({"sub": user.email, "user_id": user.id})
            socket_token = create_socket_token(f"Bearer {access_token}", db)["token"]
            self.assertEqual(_get_current_user_from_token(socket_token, db, "zellers-chat").id, user.id)
            with self.assertRaises(HTTPException):
                _get_current_user_from_token(access_token, db, "zellers-chat")
            with self.assertRaises(HTTPException):
                _get_current_user_from_token(socket_token, db)

    def test_checkout_uses_saved_items_and_finishes_once(self):
        suffix = uuid4().hex
        provider_order = f"order_{suffix}"
        provider_payment = f"pay_{suffix}"
        with SessionLocal() as db:
            buyer = User(email=f"buyer-{suffix}@example.com", hashed_password="unused")
            seller = User(email=f"seller-{suffix}@example.com", hashed_password="unused")
            db.add_all([buyer, seller])
            db.flush()
            original = Product(title="Original item", price=100, user_id=seller.id)
            added_later = Product(title="Another item", price=200, user_id=seller.id)
            db.add_all([original, added_later])
            db.flush()
            buyer_id, original_id, added_later_id = buyer.id, original.id, added_later.id
            db.add(Cart(user_id=buyer_id, product_id=original_id))
            main.save_pending_payment(db, provider_order, buyer_id, "checkout", 100, {str(original_id): 100})
            original.price = 150
            db.add(Cart(user_id=buyer_id, product_id=added_later_id))
            db.commit()

        request = PaymentVerifyRequest(
            razorpay_order_id=provider_order,
            razorpay_payment_id=provider_payment,
            razorpay_signature="provider-signature",
        )
        user = SimpleNamespace(id=buyer_id)
        with (
            patch.object(main, "RAZORPAY_KEY_ID", "rzp_test_ci"),
            patch.object(main, "RAZORPAY_KEY_SECRET", "test-secret"),
            patch.object(main.razorpay, "Client") as client,
        ):
            client.return_value.payment.fetch.return_value = {
                "order_id": provider_order,
                "amount": 10000,
                "currency": "INR",
                "status": "captured",
            }
            first = main.verify_checkout(request, user)
            second = main.verify_checkout(request, user)
            client.return_value.payment.fetch.assert_called_once_with(provider_payment)

        self.assertEqual(first["order_id"], second["order_id"])
        self.assertEqual(first["total_amount"], 100)
        with SessionLocal() as db:
            self.assertEqual(db.query(Payment).filter_by(payment_id=provider_payment).count(), 1)
            self.assertEqual(db.query(OrderItem).filter_by(order_id=first["order_id"]).one().price, 100)
            self.assertTrue(db.get(Product, original_id).is_sold)
            remaining = db.query(Cart).filter_by(user_id=buyer_id).one()
            self.assertEqual(remaining.product_id, added_later_id)
            self.assertEqual(db.get(PendingPayment, provider_order).completed_id, first["order_id"])

    def test_provider_amount_mismatch_does_not_mark_payment_verified(self):
        pending = SimpleNamespace(provider_order_id="order_test", amount=100, provider_payment_id=None)
        request = PaymentVerifyRequest(
            razorpay_order_id="order_test",
            razorpay_payment_id="pay_test",
            razorpay_signature="provider-signature",
        )
        with patch.object(main.razorpay, "Client") as client:
            client.return_value.payment.fetch.return_value = {
                "order_id": "order_test",
                "amount": 5000,
                "currency": "INR",
                "status": "captured",
            }
            with self.assertRaises(HTTPException) as error:
                main.verify_provider_payment(request, pending)
        self.assertEqual(error.exception.status_code, 409)
        self.assertIsNone(pending.provider_payment_id)

    def test_listing_image_format_comes_from_decoded_content(self):
        buffer = BytesIO()
        Image.new("RGB", (10, 10)).save(buffer, format="PNG")
        buffer.seek(0)
        _, extension = asyncio.run(main.read_listing_image(UploadFile(buffer, filename="fake.jpg")))
        self.assertEqual(extension, ".png")
        with self.assertRaises(HTTPException) as error:
            asyncio.run(main.read_listing_image(UploadFile(BytesIO(b"invalid image"), filename="fake.png")))
        self.assertEqual(error.exception.status_code, 400)

    def test_captured_payment_can_be_recovered_without_browser_callback(self):
        suffix = uuid4().hex
        provider_order = f"order_{suffix}"
        provider_payment = f"pay_{suffix}"
        with SessionLocal() as db:
            buyer = User(email=f"recovery-{suffix}@example.com", hashed_password="unused")
            listing = Product(title="Recoverable item", price=100)
            db.add_all([buyer, listing])
            db.flush()
            main.save_pending_payment(db, provider_order, buyer.id, "buynow", 100, {str(listing.id): 100})

        with patch.object(main, "RAZORPAY_KEY_ID", "rzp_test_ci"), patch.object(
            main, "RAZORPAY_KEY_SECRET", "test-secret"
        ), patch.object(main.razorpay, "Client") as client:
            payment = {
                "id": provider_payment,
                "order_id": provider_order,
                "amount": 10000,
                "currency": "INR",
                "status": "captured",
            }
            client.return_value.order.payments.return_value = {"items": [payment]}
            client.return_value.payment.fetch.return_value = payment
            order_id = reconcile(provider_order)
            self.assertEqual(reconcile(provider_order), order_id)
            client.return_value.order.payments.assert_called_once_with(provider_order)
