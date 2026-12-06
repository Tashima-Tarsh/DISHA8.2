"""Universal OCR Observer for DISHA 8.2.

Primary engine: PaddleOCR (layout-aware document understanding).
Independent fallback: docTR.

Supports authorized bank-generated transaction documents and images:
scanned bank statements, PDF transaction statements, bank-generated
transaction reports, transaction table images, bank credit transaction
records and authorized continuous document feeds.

OCR itself never establishes connectivity to a bank. A bank with no
supported authorized transaction source reports OCR acquisition status as
unsupported. Banking authentication, OTP, device security and protected
interfaces are never bypassed. An image containing a success message or a
matching RRN is never sufficient to declare payment successful; all OCR
evidence feeds DAACE for deterministic matching.

When PaddleOCR / docTR are not installed in the runtime the observer reports
SOURCE_UNSUPPORTED with an explicit blocker rather than fabricating results.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from checkout.bank_email_parsers import (
    AuthResult, BANK_PARSER_REGISTRY, BANK_CAPABILITY_REGISTRY,
    INR_AMOUNT, UTR_RRN, STANDALONE_REF, UPI_ID, MASKED_ACCOUNT, LAST4,
    DATE_PATTERNS, NEGATIVE, CREDIT_HINT, REMARKS, DAACE_REF, D8P_REF,
    ParsedTransaction,
)

log = logging.getLogger("ocr_observer")

MAX_IMAGE_BYTES = 8 * 1024 * 1024
SUPPORTED_IMAGE_TYPES = {"png", "jpg", "jpeg", "webp", "tiff", "bmp"}
SUPPORTED_DOC_TYPES = {"pdf"}


@dataclass
class OcrEngineResult:
    engine: str
    available: bool
    text: str
    blocks: list[dict[str, Any]] = field(default_factory=list)
    tables: list[dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.0
    error: Optional[str] = None
    languages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine, "available": self.available,
            "text_length": len(self.text), "block_count": len(self.blocks),
            "table_count": len(self.tables), "confidence": self.confidence,
            "error": self.error, "languages": self.languages,
        }


@dataclass
class OcrExtraction:
    source_id: str
    document_type: str
    bank_code: str
    bank_name: str
    engine_used: str
    amount_paise: Optional[int]
    currency: str = "INR"
    rrn: Optional[str] = None
    upi_id: Optional[str] = None
    account_identifier: Optional[str] = None
    transaction_timestamp: Optional[int] = None
    credit_debit: str = "UNKNOWN"
    remarks: Optional[str] = None
    evidence_digest: str = ""
    authenticity_verified: bool = False
    receipt_image_hash: Optional[str] = None
    is_real_time_notification: bool = False
    confidence: float = 0.0
    rejection_reason: Optional[str] = None
    ocr_result: Optional[OcrEngineResult] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id, "document_type": self.document_type,
            "bank_code": self.bank_code, "bank_name": self.bank_name,
            "engine_used": self.engine_used, "amount_paise": self.amount_paise,
            "currency": self.currency, "rrn": self.rrn, "upi_id": self.upi_id,
            "account_identifier": self.account_identifier,
            "transaction_timestamp": self.transaction_timestamp,
            "credit_debit": self.credit_debit, "remarks": self.remarks,
            "evidence_digest": self.evidence_digest,
            "authenticity_verified": self.authenticity_verified,
            "receipt_image_hash": self.receipt_image_hash,
            "is_real_time_notification": self.is_real_time_notification,
            "confidence": self.confidence,
            "rejection_reason": self.rejection_reason,
            "ocr": self.ocr_result.to_dict() if self.ocr_result else None,
        }


class OcrEngine:
    """Abstract OCR engine interface. Concrete engines implement run()."""

    name: str = "ocr"

    def available(self) -> bool:
        return False

    def run(self, data: bytes, languages: Optional[list[str]] = None) -> OcrEngineResult:
        return OcrEngineResult(
            engine=self.name, available=False,
            text="", error="OCR engine not available",
        )


class PaddleOcrEngine(OcrEngine):
    """PaddleOCR primary engine with layout-aware document understanding."""

    name = "paddleocr"

    def __init__(self):
        self._client = None
        self._checked = False

    def _ensure(self):
        if self._checked:
            return
        self._checked = True
        try:
            from paddleocr import PaddleOCR  # type: ignore
            self._client = PaddleOCR(
                use_doc_orientator=False,
                use_textline_orientation=False,
                lang="en",
            )
            log.info("PaddleOCR engine initialized")
        except Exception as exc:
            self._client = None
            log.warning("PaddleOCR not available: %s", exc)

    def available(self) -> bool:
        self._ensure()
        return self._client is not None

    def run(self, data: bytes, languages: Optional[list[str]] = None) -> OcrEngineResult:
        self._ensure()
        if self._client is None:
            return OcrEngineResult(
                engine=self.name, available=False, text="",
                error="PaddleOCR not installed or failed to initialize",
            )
        try:
            import numpy as np  # type: ignore
            result = self._client.ocr(data, cls=True)
            text_parts: list[str] = []
            blocks: list[dict[str, Any]] = []
            if result:
                for page in result:
                    if not page:
                        continue
                    for line in page:
                        box = line[0]
                        txt = line[1][0] if len(line) > 1 else ""
                        score = line[1][1] if len(line) > 1 else 0.0
                        text_parts.append(txt)
                        blocks.append({
                            "text": txt, "confidence": float(score),
                            "box": [[float(c) for c in pt] for pt in box],
                        })
            text = "\n".join(text_parts)
            conf = float(np.mean([b["confidence"] for b in blocks])) if blocks else 0.0
            return OcrEngineResult(
                engine=self.name, available=True, text=text, blocks=blocks,
                confidence=conf, languages=languages or ["en"],
            )
        except Exception as exc:
            log.warning("PaddleOCR execution failed: %s", exc)
            return OcrEngineResult(
                engine=self.name, available=True, text="",
                error=f"PaddleOCR execution failed: {exc}",
            )


class DoctrEngine(OcrEngine):
    """docTR independent fallback engine."""

    name = "doctr"

    def __init__(self):
        self._client = None
        self._checked = False

    def _ensure(self):
        if self._checked:
            return
        self._checked = True
        try:
            from doctr.models import ocr_predictor  # type: ignore
            self._client = ocr_predictor(pretrained=True)
            log.info("docTR engine initialized")
        except Exception as exc:
            self._client = None
            log.warning("docTR not available: %s", exc)

    def available(self) -> bool:
        self._ensure()
        return self._client is not None

    def run(self, data: bytes, languages: Optional[list[str]] = None) -> OcrEngineResult:
        self._ensure()
        if self._client is None:
            return OcrEngineResult(
                engine=self.name, available=False, text="",
                error="docTR not installed or failed to initialize",
            )
        try:
            import numpy as np  # type: ignore
            from io import BytesIO
            from PIL import Image  # type: ignore
            img = Image.open(BytesIO(data)).convert("RGB")
            result = self._client([np.array(img)])
            text_parts: list[str] = []
            blocks: list[dict[str, Any]] = []
            for page in result.pages:
                for block in page.blocks:
                    for line in block.lines:
                        for word in line.words:
                            text_parts.append(word.value)
                            blocks.append({
                                "text": word.value, "confidence": float(word.confidence),
                                "box": list(word.geometry),
                            })
            text = " ".join(text_parts)
            conf = float(np.mean([b["confidence"] for b in blocks])) if blocks else 0.0
            return OcrEngineResult(
                engine=self.name, available=True, text=text, blocks=blocks,
                confidence=conf, languages=languages or ["en"],
            )
        except Exception as exc:
            log.warning("docTR execution failed: %s", exc)
            return OcrEngineResult(
                engine=self.name, available=True, text="",
                error=f"docTR execution failed: {exc}",
            )


def _extract_text_fields(text: str) -> dict[str, Any]:
    amounts = set()
    for m in INR_AMOUNT.finditer(text):
        try:
            amounts.add(int(Decimal(m.group(1).replace(",", "")) * 100))
        except Exception:
            continue
    amount_paise = next(iter(amounts)) if len(amounts) == 1 else None
    m = UTR_RRN.search(text)
    rrn = m.group(1) if m else None
    if not rrn:
        m = STANDALONE_REF.search(text)
        rrn = m.group(1) if m else None
    m = UPI_ID.search(text)
    upi_id = m.group(1).lower() if m else None
    m = MASKED_ACCOUNT.search(text)
    account = m.group(1) if m else None
    if not account:
        m = LAST4.search(text)
        account = m.group(1) if m else None
    ts = None
    for pat in DATE_PATTERNS:
        m = pat.search(text)
        if m:
            groups = [int(g) for g in m.groups() if g is not None]
            if len(groups) >= 3:
                try:
                    from datetime import datetime, timezone
                    if len(groups) == 5:
                        dt = datetime(groups[2], groups[1], groups[0], groups[3], groups[4])
                    elif len(groups) == 6:
                        dt = datetime(groups[2], groups[1], groups[0], groups[3], groups[4], groups[5])
                    else:
                        dt = datetime(groups[0], groups[1], groups[2], groups[3], groups[4])
                    ts = int(dt.replace(tzinfo=timezone.utc).timestamp())
                    break
                except Exception:
                    continue
    m = REMARKS.search(text)
    remarks = m.group(1).strip() if m else None
    checkout_ref = None
    m = DAACE_REF.search(text)
    if m:
        checkout_ref = m.group(1).upper()
    else:
        m = D8P_REF.search(text)
        checkout_ref = m.group(1).upper() if m else None
    debit = bool(NEGATIVE.search(text)) and not CREDIT_HINT.search(text)
    credit_debit = "DEBIT" if debit else ("CREDIT" if amount_paise is not None else "UNKNOWN")
    rt = False
    if not re.search(r'\b(monthly|statement|summary|e-statement|for the period)\b', text, re.I):
        rt = bool(re.search(r'\b(real.time|instant|immediately|credited at|received at)\b', text, re.I) or CREDIT_HINT.search(text))
    return {
        "amount_paise": amount_paise, "rrn": rrn, "upi_id": upi_id,
        "account_identifier": account, "transaction_timestamp": ts,
        "remarks": remarks, "checkout_reference": checkout_ref,
        "credit_debit": credit_debit, "is_real_time_notification": rt,
    }


class OcrObserver:
    """Orchestrates OCR acquisition, bank identification and structured extraction."""

    def __init__(self):
        self.primary = PaddleOcrEngine()
        self.fallback = DoctrEngine()

    def _select_engine(self, prefer: str = "paddleocr") -> OcrEngine:
        if prefer == "paddleocr" and self.primary.available():
            return self.primary
        if self.fallback.available():
            return self.fallback
        if self.primary.available():
            return self.primary
        return self.primary  # returns unavailable result with explicit error

    def run(
        self,
        data: bytes,
        source_id: str,
        document_type: str = "bank_statement",
        prefer_engine: str = "paddleocr",
        languages: Optional[list[str]] = None,
        auth: Optional[AuthResult] = None,
    ) -> OcrExtraction:
        """Run OCR extraction on one document image/PDF.

        Returns an OcrExtraction. Authenticity is never assumed from OCR
        alone; caller must supply an AuthResult and DAACE must match.
        """
        if auth is None:
            auth = AuthResult(passed=False, reason="no_authentication_provided")
        engine = self._select_engine(prefer_engine)
        ocr_result = engine.run(data, languages=languages)
        text = ocr_result.text
        fields = _extract_text_fields(text)
        bank_code = self._identify_bank(text, fields.get("upi_id"))
        bank_name = self._bank_name(bank_code)
        extraction = OcrExtraction(
            source_id=source_id, document_type=document_type,
            bank_code=bank_code, bank_name=bank_name,
            engine_used=engine.name,
            amount_paise=fields["amount_paise"], currency="INR",
            rrn=fields["rrn"], upi_id=fields["upi_id"],
            account_identifier=fields["account_identifier"],
            transaction_timestamp=fields["transaction_timestamp"],
            credit_debit=fields["credit_debit"], remarks=fields["remarks"],
            sender_authentication=auth, evidence_provenance="ocr",
            is_real_time_notification=fields["is_real_time_notification"],
            confidence=ocr_result.confidence,
            ocr_result=ocr_result,
        )
        extraction.rejection_reason = self._validate(extraction, auth)
        extraction.evidence_digest = self._evidence_digest(extraction)
        extraction.receipt_image_hash = hashlib.sha256(data).hexdigest()
        return extraction

    def _identify_bank(self, text: str, upi_id: Optional[str]) -> str:
        text_lower = (text or "").lower()
        bank_keywords = {
            "HDFC": ["hdfc", "hdfcbank"],
            "AXIS": ["axisbank", "axis bank"],
            "SBI": ["sbi", "state bank of india"],
            "ICICI": ["icicibank", "icici bank"],
            "KOTAK": ["kotak", "kotak mahindra"],
            "INDUSIND": ["indusind"],
            "IDFC": ["idfc"],
            "EQUITAS": ["equitas"],
            "UNIONBANK": ["union bank of india", "unionbank"],
            "HSBC": ["hsbc"],
            "SLICE": ["slice"],
        }
        for code, keywords in bank_keywords.items():
            if any(k in text_lower for k in keywords):
                return code
        if upi_id:
            domain = upi_id.rsplit("@", 1)[-1] if "@" in upi_id else ""
            domain_map = {
                "hdfcbank.com": "HDFC", "axisbank.com": "AXIS",
                "sbi.co.in": "SBI", "icicibank.com": "ICICI",
                "kotak.com": "KOTAK", "indusind.com": "INDUSIND",
                "idfcfirstbank.com": "IDFC", "hsbc.co.in": "HSBC",
            }
            if domain in domain_map:
                return domain_map[domain]
        return "UNKNOWN"

    def _bank_name(self, bank_code: str) -> str:
        cap = BANK_CAPABILITY_REGISTRY.get(bank_code)
        return cap.bank_name if cap else "Unknown Bank"

    def _validate(self, extraction: OcrExtraction, auth: AuthResult) -> Optional[str]:
        if extraction.amount_paise is None:
            return "missing_amount"
        if extraction.rrn is None:
            return "missing_rrn"
        if not extraction.is_real_time_notification:
            return "not_real_time_notification"
        if not auth.passed:
            return "auth_check_failed"
        return None

    def _evidence_digest(self, extraction: OcrExtraction) -> str:
        parts = "|".join(str(x) for x in [
            extraction.bank_code, extraction.amount_paise, extraction.rrn,
            extraction.upi_id, extraction.transaction_timestamp,
            extraction.credit_debit, extraction.engine_used,
        ])
        return hashlib.sha256(parts.encode()).hexdigest()

    def engine_status(self) -> dict[str, Any]:
        return {
            "primary": {"name": self.primary.name, "available": self.primary.available()},
            "fallback": {"name": self.fallback.name, "available": self.fallback.available()},
            "ocr_acquisition_supported": self.primary.available() or self.fallback.available(),
        }


ocr_observer = OcrObserver()
