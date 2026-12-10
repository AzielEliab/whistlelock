"""SEC-069: file bytes are confidential at rest and readable only after an approved release."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from whistlelock.cli import main
from whistlelock.engine import (
    CONFIDENTIALITY_SEALED,
    ENCRYPTION,
    ENVELOPE_MAGIC,
    ENV_KEY,
    EvidenceKeyError,
    arm,
    drop,
    force_overdue,
    init,
    list_store,
    place_packet,
    tick,
    verify,
)

MARKER = b"synthetic-secret-SEC069-evidence"
KEY_A = bytes.fromhex("aa" * 32)
KEY_B = bytes.fromhex("bb" * 32)


def _tree_bytes(root: Path) -> bytes:
    blob = b""
    for path in root.rglob("*"):
        if path.is_file():
            blob += path.read_bytes()
    return blob


def test_sec069_evidence_sealed_at_rest_and_released_only_when_overdue(tmp_path: Path) -> None:
    store = tmp_path / "wl"
    init(store)
    src = tmp_path / "evidence.bin"
    src.write_bytes(MARKER)
    dropped = drop(store, src, "sample drop", key=KEY_A)
    stored = store / "drops" / dropped["drop_id"] / "evidence.bin"
    sealed = stored.read_bytes()
    assert sealed.startswith(ENVELOPE_MAGIC)
    assert MARKER not in sealed
    assert MARKER not in (store / "ledger.jsonl").read_bytes()
    assert MARKER not in (stored.parent / "meta.json").read_bytes()
    assert KEY_A not in _tree_bytes(store)

    listing = list_store(store)
    assert listing["confidentiality"] == CONFIDENTIALITY_SEALED
    assert listing["encryption_at_rest"] == ENCRYPTION
    assert listing["key_stored"] is False
    assert listing["ledger_labels_encrypted"] is False
    assert listing["plaintext_evidence"] == []
    assert listing["readable_release"] == []
    report = verify(store, key=KEY_A)
    assert report["ok"] is True

    other = tmp_path / "other.bin"
    other.write_bytes(MARKER)
    place_packet(store, src, key=KEY_A)
    place_packet(store, other, key=KEY_A)
    packet = (store / "deadman" / "packet" / "evidence.bin").read_bytes()
    other_sealed = (store / "deadman" / "packet" / "other.bin").read_bytes()
    assert packet.startswith(ENVELOPE_MAGIC)
    assert MARKER not in packet
    assert packet != other_sealed

    arm(store, 1)
    early = tick(store, key=KEY_A)
    assert early["released"] is False
    assert early["reason"] == "inside window"
    assert list((store / "deadman" / "released").iterdir()) == []

    force_overdue(store)
    blocked = tick(store, key=KEY_B)
    assert blocked["released"] is False
    assert blocked["reason"] == "evidence could not be opened"
    assert list((store / "deadman" / "released").iterdir()) == []
    assert MARKER not in _tree_bytes(store)

    opened = tick(store, key=KEY_A)
    assert opened["released"] is True
    released = Path(opened["dest"]) / "evidence.bin"
    assert released.read_bytes() == MARKER
    assert MARKER not in (store / "deadman" / "packet" / "evidence.bin").read_bytes()
    after = list_store(store)
    assert after["confidentiality"] == CONFIDENTIALITY_SEALED
    assert after["plaintext_evidence"] == []
    assert any(name.endswith("/evidence.bin") for name in after["readable_release"])
    assert KEY_A not in _tree_bytes(store)


def test_sec069_missing_key_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_KEY, raising=False)
    store = tmp_path / "wl"
    init(store)
    src = tmp_path / "evidence.bin"
    src.write_bytes(MARKER)
    with pytest.raises(EvidenceKeyError):
        drop(store, src, "sample drop")
    assert list((store / "drops").iterdir()) == []
    assert MARKER not in (store / "ledger.jsonl").read_bytes()
    place_packet(store, src, key=KEY_A)
    arm(store, 1)
    force_overdue(store)
    blocked = tick(store)
    assert blocked["released"] is False
    assert blocked["reason"] == "key required"
    assert list((store / "deadman" / "released").iterdir()) == []


def test_sec069_wrong_key_does_not_open_or_release(tmp_path: Path) -> None:
    store = tmp_path / "wl"
    init(store)
    src = tmp_path / "evidence.bin"
    src.write_bytes(MARKER)
    drop(store, src, "sample drop", key=KEY_A)
    report = verify(store, key=KEY_B)
    assert report["ok"] is False
    assert any("could not be opened" in err for err in report["errors"])
    assert MARKER not in _tree_bytes(store)


def test_sec069_plaintext_packet_is_not_released(tmp_path: Path) -> None:
    store = tmp_path / "wl"
    init(store)
    sneak = store / "deadman" / "packet" / "sneak.txt"
    sneak.write_bytes(MARKER)
    arm(store, 1)
    force_overdue(store)
    result = tick(store, key=KEY_A)
    assert result["released"] is False
    assert result["reason"] == "plaintext packet refused"
    released_root = store / "deadman" / "released"
    assert list(released_root.iterdir()) == []
    assert (store / "deadman" / "packet" / "sneak.txt").read_bytes() == MARKER
    listing = list_store(store)
    assert listing["confidentiality"] == "none"
    assert "sneak.txt" in listing["plaintext_evidence"]


def test_sec069_explicit_key_beats_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENV_KEY, base64.b64encode(KEY_B).decode("ascii"))
    store = tmp_path / "wl"
    init(store)
    src = tmp_path / "evidence.bin"
    src.write_bytes(MARKER)
    drop(store, src, "sample drop", key=KEY_A)
    assert verify(store, key=KEY_A)["ok"] is True
    assert verify(store)["ok"] is False


def test_sec069_cli_refuses_drop_without_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(ENV_KEY, raising=False)
    store = tmp_path / "wl"
    assert main(["init", str(store)]) == 0
    capsys.readouterr()
    src = tmp_path / "evidence.bin"
    src.write_bytes(MARKER)
    assert main(["drop", str(store), str(src), "--summary", "sample drop"]) == 1
    err = capsys.readouterr().err
    assert "WHISTLELOCK_KEY" in err
    assert "Traceback" not in err
    assert list((store / "drops").iterdir()) == []
