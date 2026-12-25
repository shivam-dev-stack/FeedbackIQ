import hashlib
import hmac
from abc import ABC, abstractmethod
from typing import Any

import httpx

from app.core.config import settings

RAZORPAY_API_BASE = "https://api.razorpay.com/v1"


class PaymentProvider(ABC):
    @property
    @abstractmethod
    def is_configured(self) -> bool: ...

    @abstractmethod
    async def create_order(
        self,
        *,
        amount_minor: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> dict[str, Any]: ...

    @abstractmethod
    def verify_checkout_signature(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool: ...

    @abstractmethod
    def verify_webhook_signature(
        self, *, raw_body: bytes, signature: str
    ) -> bool: ...


class RazorpayProvider(PaymentProvider):
    def __init__(
        self,
        key_id: str | None = None,
        key_secret: str | None = None,
        webhook_secret: str | None = None,
    ) -> None:
        self.key_id = key_id if key_id is not None else settings.RAZORPAY_KEY_ID
        self.key_secret = key_secret if key_secret is not None else settings.RAZORPAY_KEY_SECRET
        self.webhook_secret = (
            webhook_secret if webhook_secret is not None else settings.RAZORPAY_WEBHOOK_SECRET
        )

    @property
    def is_configured(self) -> bool:
        return bool(self.key_id and self.key_secret)

    async def create_order(
        self,
        *,
        amount_minor: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> dict[str, Any]:
        if not self.is_configured:
            raise RuntimeError("Razorpay credentials are not configured.")

        payload = {
            "amount": int(amount_minor),
            "currency": currency.upper(),
            "receipt": receipt[:40],
            "notes": notes,
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{RAZORPAY_API_BASE}/orders",
                auth=(self.key_id or "", self.key_secret or ""),
                json=payload,
            )
            response.raise_for_status()
            return response.json()

    def verify_checkout_signature(
        self, *, order_id: str, payment_id: str, signature: str
    ) -> bool:
        if not self.key_secret or not order_id or not payment_id or not signature:
            return False
        message = f"{order_id}|{payment_id}".encode("utf-8")
        expected = hmac.new(
            self.key_secret.encode("utf-8"),
            message,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def verify_webhook_signature(self, *, raw_body: bytes, signature: str) -> bool:
        if not self.webhook_secret or not raw_body or not signature:
            return False
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
