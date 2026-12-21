"""Canonical HMAC-SHA256 dispatch receipt signer matching Control Tower verifier (stdlib only).

Matches aixion-control-tower/backend/app/dispatch_receipt.py byte-for-byte.
Never hardcodes secrets; requires explicit server-managed key_id + secret.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from typing import Any

RECEIPT_VERSION = "1"
REQUIRED_APPROVAL_HASH_VERSION = "v2"
DEFAULT_TTL_SECONDS = 300
_REQUIRED_RECEIPT_FIELDS = (
    "receipt_version",
    "dispatch_id",
    "idempotency_key",
    "work_order_id",
    "work_order_payload_sha256",
    "approval_id",
    "approval_hash_version",
    "project_id",
    "repository",
    "external_agent_id",
    "scope_contract_id",
    "scope_contract_sha256",
    "issued_at",
    "expires_at",
)


def canonical_receipt_payload(receipt: dict[str, Any]) -> dict[str, Any]:
    return {field: receipt.get(field) for field in _REQUIRED_RECEIPT_FIELDS}


def canonical_receipt_bytes(receipt: dict[str, Any]) -> bytes:
    payload = canonical_receipt_payload(receipt)
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def compute_receipt_sha256(receipt: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_receipt_bytes(receipt)).hexdigest()


def sign_dispatch_receipt(receipt: dict[str, Any], *, key_id: str, secret: str) -> str:
    if not key_id or not secret:
        raise ValueError("key_id and secret are required to sign a dispatch receipt.")
    mac = hmac.new(secret.encode("utf-8"), canonical_receipt_bytes(receipt), hashlib.sha256)
    return mac.hexdigest()


def build_signed_dispatch_receipt(
    *,
    dispatch_id: str,
    idempotency_key: str,
    work_order_id: str,
    work_order_payload_sha256: str,
    approval_id: str,
    project_id: str,
    repository: str,
    external_agent_id: str,
    scope_contract_id: str,
    scope_contract_sha256: str,
    key_id: str,
    secret: str,
    approval_hash_version: str = REQUIRED_APPROVAL_HASH_VERSION,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build and HMAC-sign a canonical DispatchReceiptV1 envelope."""
    issued = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    expires = issued + timedelta(seconds=max(1, ttl_seconds))
    receipt = {
        "receipt_version": RECEIPT_VERSION,
        "dispatch_id": dispatch_id,
        "idempotency_key": idempotency_key,
        "work_order_id": work_order_id,
        "work_order_payload_sha256": work_order_payload_sha256,
        "approval_id": approval_id,
        "approval_hash_version": approval_hash_version,
        "project_id": project_id,
        "repository": repository,
        "external_agent_id": external_agent_id,
        "scope_contract_id": scope_contract_id,
        "scope_contract_sha256": scope_contract_sha256,
        "issued_at": issued.isoformat(),
        "expires_at": expires.isoformat(),
    }
    signature = sign_dispatch_receipt(receipt, key_id=key_id, secret=secret)
    return {
        "receipt": receipt,
        "key_id": key_id,
        "signature": signature,
        "receipt_sha256": compute_receipt_sha256(receipt),
    }
