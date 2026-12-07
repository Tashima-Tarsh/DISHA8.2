from checkout.google_pay_response import verify_response

# Official Google documentation signature example, not a live payment.
RAW = '{"Status":"SUCCESS","amount":"10.01","txnRef":"test reference id","toVpa":"merchant3@icici","txnId":"ICI6a88c3ae581649f7b0e2157504358ead","responseCode":"0"}'
SIG = "30450221008f32b3ac01a00e5b3c1f53e71e6f111546b60a9f6911df2ad75af5921f8681d002203b090e25a1b6dc7132530116d03024f8ab25795931f34a1724bed8f7389909cc"
EXPECTED = dict(vpa="merchant3@icici", amount_paise=1001, reference="test reference id")


def test_documented_signature_matches_published_key():
    result = verify_response(RAW, SIG, "PAYMENT_RESPONSE_V1", **EXPECTED)
    assert result["signature_verified"] and result["order_bound"]
    assert result["provider_status"] == "SUCCESS"
    assert not result["financially_verified"] and result["rrn"] is None


def test_tampered_payload_fails_signature():
    assert not verify_response(RAW.replace("10.01", "10.02"), SIG, "PAYMENT_RESPONSE_V1", **EXPECTED)["signature_verified"]


def test_wrong_key_and_missing_signature_fail_closed():
    for key, signature in [("PAYMENT_RESPONSE_V2", SIG), ("UNKNOWN", SIG), ("PAYMENT_RESPONSE_V1", "")]:
        assert not verify_response(RAW, signature, key, **EXPECTED)["signature_verified"]


def test_signed_message_does_not_bind_to_another_order():
    for field, value in [("vpa", "another@bank"), ("reference", "other"), ("amount_paise", 1002)]:
        result = verify_response(RAW, SIG, "PAYMENT_RESPONSE_V1", **dict(EXPECTED, **{field: value}))
        assert result["signature_verified"] and not result["order_bound"]
        assert not result["financially_verified"]


def test_replay_never_authorizes_settlement():
    for _ in range(2):
        result = verify_response(RAW, SIG, "PAYMENT_RESPONSE_V1", **EXPECTED)
        assert result["rrn"] is None and not result["financially_verified"]
