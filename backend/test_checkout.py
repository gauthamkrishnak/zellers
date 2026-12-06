import asyncio
import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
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
from models import Cart, ListingReservation, OrderItem, Payment, PaymentEvent, PendingPayment, Product, User
from payment_events import enqueue_capture, process_next, receive_webhook, reconcile_next
from schemas import PaymentVerifyRequest


class CheckoutTests(unittest.TestCase):
    def test_reconciliation_recovers_capture_after_browser_confirmation(self):
        suffix = uuid4().hex
        order_id, payment_id = f"order_{suffix}", f"pay_{suffix}"
        with SessionLocal() as db:
            buyer = User(email=f"poll-{suffix}@example.com", hashed_password="unused")
            listing = Product(title="Reconciliation listing", price=100)
            db.add_all([buyer, listing])
            db.flush()
            main.save_pending_payment(db, order_id, buyer.id, "buynow", 100, {str(listing.id): 100})
            db.get(PendingPayment, order_id).reconcile_after = datetime(2000, 1, 1, tzinfo=timezone.utc)
            enqueue_capture(db, order_id, payment_id)
            db.commit()

        client = patch("main.razorpay.Client").start()
        self.addCleanup(patch.stopall)
        provider = client.return_value
        payment = {"id": payment_id, "order_id": order_id, "amount": 10000, "currency": "INR"}
        provider.payment.fetch.return_value = {**payment, "status": "authorized"}
        self.assertTrue(process_next(provider))
        with SessionLocal() as db:
            self.assertEqual(db.get(PaymentEvent, payment_id).status, "awaiting_capture")

        captured = {**payment, "status": "captured"}
        provider.payment.fetch.return_value = captured
        provider.order.payments.return_value = {"items": [captured]}
        reconcile_next(provider)
        provider.order.payments.assert_called_once_with(order_id)
        self.assertTrue(process_next(provider))
        with SessionLocal() as db:
            self.assertEqual(db.get(PaymentEvent, payment_id).status, "fulfilled")
            self.assertIsNotNone(db.get(PendingPayment, order_id).completed_id)

    def test_demo_listing_is_rejected_before_creating_provider_order(self):
        with SessionLocal() as db:
            buyer = User(email=f"demo-block-{uuid4().hex}@example.com", hashed_password="unused")
            listing = Product(title="[Demo] Unavailable", price=100)
            db.add_all([buyer, listing])
            db.commit()
            user, listing_id = SimpleNamespace(id=buyer.id), listing.id
        with (
            patch.object(main, "RAZORPAY_KEY_ID", "rzp_test_ci"),
            patch.object(main, "RAZORPAY_KEY_SECRET", "test-secret"),
            patch.object(main.razorpay, "Client") as client,
        ):
            with self.assertRaises(HTTPException) as failure:
                main.initiate_checkout("buynow", str(listing_id), None, user)
            self.assertEqual(failure.exception.status_code, 400)
            client.assert_not_called()

    def test_signed_webhook_completes_checkout_without_browser_and_deduplicates(self):
        self.run_capture_event(sold=False)

    def test_signed_webhook_refunds_captured_payment_for_unavailable_listing(self):
        self.run_capture_event(sold=True)

    def run_capture_event(self, sold):
        suffix = uuid4().hex
        order_id, payment_id = f"order_{suffix}", f"pay_{suffix}"
        body = json.dumps({
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"order_id": order_id, "id": payment_id}}},
        }).encode()
        signature = hmac.new(b"test-webhook-secret", body, hashlib.sha256).hexdigest()
        with SessionLocal() as db:
            buyer = User(email=f"event-{suffix}@example.com", hashed_password="unused")
            listing = Product(title="Webhook listing", price=100, is_sold=sold)
            db.add_all([buyer, listing])
            db.flush()
            main.save_pending_payment(db, order_id, buyer.id, "buynow", 100, {str(listing.id): 100})
            with patch.dict("os.environ", {"RAZORPAY_WEBHOOK_SECRET": "test-webhook-secret"}):
                with self.assertRaises(HTTPException):
                    receive_webhook(db, body, "invalid", f"evt_{suffix}")
                receive_webhook(db, body, signature, f"evt_{suffix}")
                receive_webhook(db, body, signature, f"evt_{suffix}")

        with patch("main.razorpay.Client") as factory:
            client = factory.return_value
            client.payment.fetch.return_value = {
                "id": payment_id, "order_id": order_id, "amount": 10000,
                "currency": "INR", "status": "captured",
            }
            client.payment.refund.side_effect = [
                TimeoutError("provider response lost"),
                {"id": f"rfnd_{suffix}", "status": "processed"},
            ]
            self.assertTrue(process_next(client))
            if sold:
                with self.assertLogs("payment_events", level="ERROR"):
                    self.assertTrue(process_next(client))
                with SessionLocal() as db:
                    event = db.get(PaymentEvent, payment_id)
                    self.assertEqual(event.status, "refund_pending")
                    event.next_attempt = datetime.now(timezone.utc)
                    db.commit()
                self.assertTrue(process_next(client))
                self.assertEqual(client.payment.refund.call_count, 2)
                self.assertEqual(client.payment.refund.call_args_list[0], client.payment.refund.call_args_list[1])
                client.payment.refund.assert_called_with(
                    payment_id, {"speed": "normal"}, headers={
                        "X-Refund-Idempotency": hashlib.sha256(
                            f"zellers-full-refund:{payment_id}".encode()
                        ).hexdigest(),
                    },
                )
            else:
                client.payment.refund.assert_not_called()
            self.assertFalse(process_next(client))

        with SessionLocal() as db:
            self.assertEqual(db.get(PaymentEvent, payment_id).status, "refunded" if sold else "fulfilled")
            self.assertEqual(bool(db.get(PendingPayment, order_id).completed_id), not sold)
    def test_buyers_cannot_start_two_payments_for_the_same_listing(self):
        suffix = uuid4().hex
        first_order = f"order_first_{suffix}"
        second_order = f"order_second_{suffix}"
        with SessionLocal() as db:
            buyers = [User(email=f"{index}-{suffix}@example.com", hashed_password="unused") for index in range(2)]
            listing = Product(title="Reserved item", price=100)
            db.add_all([*buyers, listing])
            db.flush()
            users = [SimpleNamespace(id=buyer.id) for buyer in buyers]
            listing_id = listing.id
            db.commit()

        def attempt(buyer):
            try:
                return main.initiate_checkout("buynow", str(listing_id), None, buyer)
            except HTTPException as error:
                return error.status_code

        with (
            patch.object(main, "RAZORPAY_KEY_ID", "rzp_test_ci"),
            patch.object(main, "RAZORPAY_KEY_SECRET", "test-secret"),
            patch.object(main.razorpay, "Client") as client,
        ):
            create = client.return_value.order.create
            create.side_effect = [{"id": first_order}, {"id": second_order}]
            with ThreadPoolExecutor(max_workers=2) as workers:
                outcomes = list(workers.map(attempt, users))
            self.assertEqual(outcomes.count(409), 1)
            winner = users[0] if isinstance(outcomes[0], dict) else users[1]
            other = users[1] if winner is users[0] else users[0]
            self.assertEqual(attempt(winner)["razorpay_order_id"], first_order)
            self.assertEqual(create.call_count, 1)

            with SessionLocal() as db:
                reservation = db.get(ListingReservation, listing_id)
                reservation.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                db.commit()

            self.assertEqual(attempt(other)["razorpay_order_id"], second_order)
            self.assertEqual(create.call_count, 2)
            client.return_value.payment.fetch.return_value = {
                "order_id": first_order,
                "amount": 10000,
                "currency": "INR",
                "status": "captured",
            }
            with self.assertRaises(HTTPException) as late_payment:
                main.verify_checkout(PaymentVerifyRequest(
                    razorpay_order_id=first_order,
                    razorpay_payment_id=f"pay_{suffix}",
                    razorpay_signature="provider-signature",
                ), winner)
            self.assertEqual(late_payment.exception.status_code, 409)

        with SessionLocal() as db:
            self.assertFalse(db.get(Product, listing_id).is_sold)
            self.assertEqual(db.get(ListingReservation, listing_id).provider_order_id, second_order)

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
