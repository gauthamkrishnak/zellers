import hashlib
import hmac
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from database import SessionLocal
from models import PaymentEvent, PendingPayment

logger = logging.getLogger(__name__)
ACTIVE_STATES = ("queued", "refund_pending")
RECONCILIATION_WINDOW = timedelta(days=7)


def enqueue_capture(db, order_id, payment_id, event_id=None, *, captured=False):
    event = insert(PaymentEvent).values(
        payment_id=payment_id, provider_order_id=order_id, event_id=event_id,
    )
    if captured:
        event = event.on_conflict_do_update(
            index_elements=[PaymentEvent.payment_id],
            set_={"status": "queued", "attempts": 0, "next_attempt": datetime.now(timezone.utc)},
            where=(PaymentEvent.provider_order_id == order_id)
            & (PaymentEvent.status == "awaiting_capture"),
        )
    else:
        event = event.on_conflict_do_nothing()
    db.execute(event)


def receive_webhook(db, body, signature, event_id):
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(status_code=503, detail="Webhook is unavailable.")
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(expected.encode(), signature.encode()):
        raise HTTPException(status_code=400, detail="Invalid webhook signature.")
    try:
        event = json.loads(body)
        if event["event"] != "payment.captured":
            return
        entity = event["payload"]["payment"]["entity"]
        order_id, payment_id = entity["order_id"], entity["id"]
        if not event_id or not all(isinstance(value, str) and value for value in (order_id, payment_id)):
            raise ValueError
    except (KeyError, ValueError, TypeError) as error:
        raise HTTPException(status_code=400, detail="Invalid webhook event.") from error
    # Record the event by payment ID even if the browser queued it first.
    enqueue_capture(db, order_id, payment_id, event_id, captured=True)
    db.commit()


def process_capture(db, event, client):
    from main import fetch_captured_payment, finalize_boost, finalize_checkout

    pending = db.get(PendingPayment, event.provider_order_id, with_for_update=True)
    if not pending:
        event.status = "needs_review"
        return
    previous_payment = pending.provider_payment_id
    if pending.completed_id and previous_payment == event.payment_id:
        event.status = "fulfilled"
        return
    try:
        fetch_captured_payment(client, pending, event.payment_id)
    except HTTPException as error:
        if error.status_code == 425:
            event.status = "awaiting_capture"
            return
        if error.status_code != 409:
            raise
        event.status = "needs_review"
        return
    if not pending.completed_id:
        try:
            # The finalizers commit, so the event outcome is included in their transaction.
            event.status = "fulfilled"
            if pending.kind == "boost":
                finalize_boost(db, pending, int(next(iter(pending.items))))
            else:
                finalize_checkout(db, pending)
            return
        except HTTPException as error:
            if error.status_code not in (404, 409):
                raise
    pending.provider_payment_id = previous_payment
    event.status = "refund_pending"
    event.attempts = 0
    event.next_attempt = datetime.now(timezone.utc)


def process_refund(event, client):
    key = hashlib.sha256(f"zellers-full-refund:{event.payment_id}".encode()).hexdigest()
    if event.refund_id:
        refund = client.payment.fetch_refund_id(event.payment_id, event.refund_id)
    else:
        refund = client.payment.refund(
            event.payment_id, {"speed": "normal"}, headers={"X-Refund-Idempotency": key},
        )
        event.refund_id = refund["id"]
    if refund["status"] == "processed":
        event.status = "refunded"
    elif refund["status"] == "failed":
        event.status = "needs_review"
    else:
        event.next_attempt = datetime.now(timezone.utc) + timedelta(minutes=2)


def process_next(client):
    with SessionLocal() as db:
        event = db.scalar(select(PaymentEvent).where(
            PaymentEvent.status.in_(ACTIVE_STATES),
            PaymentEvent.next_attempt <= datetime.now(timezone.utc),
        ).order_by(PaymentEvent.next_attempt).limit(1).with_for_update(skip_locked=True))
        if not event:
            return False
        payment_id = event.payment_id
        try:
            if event.status == "queued":
                process_capture(db, event, client)
            else:
                process_refund(event, client)
            db.commit()
        except Exception:
            db.rollback()
            retry_event = db.get(PaymentEvent, payment_id, with_for_update=True)
            if retry_event.status in ACTIVE_STATES:
                retry_event.attempts += 1
                retry_event.next_attempt = datetime.now(timezone.utc) + timedelta(
                    seconds=min(600, 10 * 2 ** min(retry_event.attempts, 6)),
                )
                if retry_event.attempts >= 10:
                    retry_event.status = "needs_review"
                db.commit()
            logger.exception("Payment processing failed for %s", payment_id)
    return True


def reconcile_next(client):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        has_event_to_process = select(PaymentEvent.payment_id).where(
            PaymentEvent.provider_order_id == PendingPayment.provider_order_id,
            PaymentEvent.status != "awaiting_capture",
        ).exists()
        pending = db.scalar(select(PendingPayment).where(
            PendingPayment.completed_id.is_(None),
            PendingPayment.created_at >= now - RECONCILIATION_WINDOW,
            PendingPayment.reconcile_after <= now,
            ~has_event_to_process,
        ).order_by(PendingPayment.reconcile_after, PendingPayment.provider_order_id)
            .limit(1).with_for_update(skip_locked=True))
        if not pending:
            return
        order_id = pending.provider_order_id
        age = now - pending.created_at
        interval = timedelta(minutes=2) if age < timedelta(hours=1) else timedelta(hours=1)
        pending.reconcile_after = now + interval
        db.commit()

    # Release the order lock before calling Razorpay or touching event rows.
    payments = client.order.payments(order_id)["items"]
    with SessionLocal() as db:
        for payment in payments:
            if payment.get("status") == "captured" and not payment.get("amount_refunded"):
                enqueue_capture(db, order_id, payment["id"], captured=True)
        db.commit()


def run_worker():
    import main

    main.require_test_payments()
    client = main.razorpay.Client(
        auth=(main.RAZORPAY_KEY_ID, main.RAZORPAY_KEY_SECRET), timeout=15,
    )
    while True:
        try:
            process_next(client)
        except Exception:
            logger.exception("Payment worker failed to claim an event")
        try:
            reconcile_next(client)
        except Exception:
            logger.exception("Payment worker could not reconcile an order")
        time.sleep(5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_worker()
