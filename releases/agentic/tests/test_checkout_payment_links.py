from urllib.parse import parse_qs, urlsplit

import pytest

from checkout.agentic_api import checkout_payment_links


def params(uri):
    parsed = urlsplit(uri)
    assert (parsed.scheme, parsed.netloc) == ("upi", "pay")
    return parse_qs(parsed.query)


@pytest.mark.parametrize("mode,account_type", [
    ("P2P", "PERSONAL"), ("P2P", "MERCHANT"), ("P2M", "PERSONAL"),
    ("P2M", None),
])
def test_nonmerchant_orders_do_not_offer_app_intent(mode, account_type):
    links = checkout_payment_links("receiver@bank", "Actual Payee", 101, "a"*48,
                                   mode, account_type, "5411")
    assert links["upi_intent"] is None
    assert params(links["upi_qr"]) == {
        "pa": ["receiver@bank"], "pn": ["Actual Payee"], "am": ["1.01"], "cu": ["INR"]
    }


def test_registered_merchant_order_uses_one_payload_for_qr_and_intent():
    links = checkout_payment_links("receiver@bank", "Actual & Co", 100, "a"*48,
                                   "P2M", "MERCHANT", "5411")
    assert links["upi_intent"] == links["upi_qr"]
    assert params(links["upi_qr"]) == {
        "pa": ["receiver@bank"], "pn": ["Actual & Co"], "am": ["1.00"], "cu": ["INR"],
        "tr": ["a"*48], "mc": ["5411"]
    }


def test_missing_mcc_is_not_invented():
    links = checkout_payment_links("receiver@bank", "Actual Payee", 100, "a"*48,
                                   "P2M", "MERCHANT", None)
    assert "mc" not in params(links["upi_qr"])
