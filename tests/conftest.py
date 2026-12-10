"""Operator key for tests. Not written into a store and not a production secret."""

from __future__ import annotations

import base64

import pytest

TEST_KEY = bytes.fromhex("22" * 32)


@pytest.fixture(autouse=True)
def whistlelock_test_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WHISTLELOCK_KEY", base64.b64encode(TEST_KEY).decode("ascii"))
