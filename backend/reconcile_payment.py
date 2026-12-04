"""Recover a captured test payment when the browser callback did not finish."""

import argparse

from fastapi import HTTPException
import razorpay

from database import SessionLocal
from main import (
    RAZORPAY_KEY_ID,
    RAZORPAY_KEY_SECRET,
    fetch_captured_payment,
    finalize_boost,
    finalize_checkout,
    require_test_payments,
)
from models import PendingPayment


def reconcile(provider_order_id):
    require_test_payments()
    with SessionLocal() as db:
        pending = (
            db.query(PendingPayment)
            .filter_by(provider_order_id=provider_order_id)
            .with_for_update()
            .first()
        )
        if not pending:
            raise HTTPException(status_code=404, detail="Payment order not found.")
        if pending.completed_id:
            return pending.completed_id

        client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))
        payments = client.order.payments(provider_order_id)["items"]
        captured = [
            payment for payment in payments
            if payment.get("status") == "captured" and not payment.get("amount_refunded")
        ]
        if len(captured) != 1:
            raise HTTPException(status_code=409, detail="Expected one captured payment. Review the provider order.")
        fetch_captured_payment(client, pending, captured[0]["id"])

        if pending.kind == "boost":
            product_id = int(next(iter(pending.items)))
            finalize_boost(db, pending, product_id)
        else:
            finalize_checkout(db, pending)
        return pending.completed_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider_order_id")
    args = parser.parse_args()
    try:
        result_id = reconcile(args.provider_order_id)
    except HTTPException as error:
        parser.exit(1, f"{error.detail}\n")
    print(f"Reconciled record {result_id}")
