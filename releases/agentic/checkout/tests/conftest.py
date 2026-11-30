"""Mock dkim module for test collection (pyDKIM is Python 2 incompatible)."""
import sys, types

mock_dkim = types.ModuleType("dkim")


class MockDKIM:
    def __init__(self, raw, timeout=5):
        self.raw = raw

    def verify(self, idx=0):
        return True


mock_dkim.DKIM = MockDKIM
sys.modules["dkim"] = mock_dkim
