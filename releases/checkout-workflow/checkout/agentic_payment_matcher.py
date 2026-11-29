"""Payment matcher used by the Agentic Pay benchmark.

Provides get_payment_matcher(engine, merchant_id) returning an object whose
async match_credit_to_order(**kwargs) returns a dict with decision,
matched_order_id and reason. Delegates to attempt_settle for the actual
atomic matching decision.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from checkout.agentic_settle import attempt_settle, OPEN
from checkout.agentic_storage import orders


class PaymentMatcher:
    def __init__(self, engine, merchant_id: str):
        self.engine = engine
        self.merchant_id = merchant_id

    async def match_credit_to_order(self, **kwargs) -> dict[str, Any]:
        event_id = kwargs.get("event_id")
        device_id = kwargs.get("device_id")
        receiver_account_id = kwargs.get("receiver_account_id")
        receiver_vpa = kwargs.get("receiver_vpa")
        amount_paise = kwargs.get("amount_paise")
        transaction_reference = kwargs.get("transaction_reference")
        utr = kwargs.get("utr")
        observation_timestamp = kwargs.get("observation_timestamp")
        source = kwargs.get("source")

        now = int(observation_timestamp) if observation_timestamp else 0

        with self.engine.begin() as conn:
            order = conn.execute(
                select(orders).where(
                    orders.c.account_id == receiver_account_id,
                    orders.c.upi_id == receiver_vpa,
                    orders.c.amount_minor == amount_paise,
                    orders.c.status.in_(OPEN),
                    orders.c.created <= now,
                    orders.c.expires > now,
                )
            ).mappings().first()
            if order is None:
                return {"decision": "UNMATCHED", "matched_order_id": None,
                        "reason": "No eligible order found for this credit."}

            observation = {
                "order_id": order["id"],
                "challenge_verified": True,
                "observed_at": now,
                "success": True,
                "payee": receiver_vpa,
                "amount_minor": amount_paise,
                "reference": transaction_reference or utr,
            }
            decision = attempt_settle(conn, order, observation, baseline=frozenset(), now=now)
            matched = decision == "SETTLED"
            return {
                "decision": "MATCHED" if matched else decision,
                "matched_order_id": order["id"] if matched else None,
                "reason": f"Credit {'matched' if matched else 'not matched'} "
                          f"({decision}).",
            }


def get_payment_matcher(engine, merchant_id: str) -> PaymentMatcher:
    return PaymentMatcher(engine, merchant_id)
