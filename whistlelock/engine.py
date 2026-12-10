#!/usr/bin/env python3
"""WhistleLock v0 — local drop ledger + dead-man packet.

Not an anonymous mailer. Not an IP mask. Not an inbox scraper.
File bytes are AES-256-GCM at rest. The operator holds the key.
The operator moves anything that leaves this store.

Spec: whistlelock-v0. Paper: WL-WP-0.1. Author: Aziel Eliab.
Ledger hashing is stdlib hashlib. File confidentiality is cryptography AESGCM.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENGINE_VERSION = "0.1.0"
SPEC = "whistlelock-v0"
SPEC_STRING = SPEC
PAPER_ID = "WL-WP-0.1"
GENESIS = "0" * 64
GENESIS_PREV = GENESIS
KINDS = ("drop", "checkin", "arm", "release", "verify", "note")
HASHED_FIELDS = (
    "entry_id",
    "timestamp",
    "kind",
    "summary",
    "drop_id",
    "payload_sha256",
    "source_note",
    "prev_hash",
)
ENV_KEY = "WHISTLELOCK_KEY"
ENCRYPTION = "AES-256-GCM"
# New writes seal file bytes. An empty store has no plaintext evidence.
CONFIDENTIALITY_SEALED = "file-bytes-aes-256-gcm"
ENVELOPE_MAGIC = b"WL1"
NONCE_LEN = 12
KEY_LEN = 32
LIMITATION = (
    "THIS IS: local directory store + TemporalLock-shaped rows + local dead-man "
    "copy + optional refresh of an operator-supplied source_url at verify. "
    "File bytes at rest are AES-256-GCM under an operator-held key that this store does not keep. "
    "THIS IS NOT: confidential ledger labels; a key stored in the folder; rotating encrypted "
    "identity mailbox; IP-masking/proxy; mixnet/anonymous relay; boot scraper of inboxes; "
    "a public website; UL; FoldLock; EmployeeLock; GodLock; legal advice. "
    "SHA-256 and check-in do not make storage confidential. "
    "A readable copy is written only after the armed window lapses. "
    "The operator moves released packets on a channel they already control. "
    "WhistleLock does not mail."
)


class EvidenceKeyError(ValueError):
    """Operator key missing or rejected. Evidence bytes were not written."""


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    n = 0
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest(), n


def sha256_bytes(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def drop_aad(drop_id: str) -> bytes:
    return b"drop:" + drop_id.encode("utf-8")


def packet_aad(name: str) -> bytes:
    return b"packet:" + name.encode("utf-8")


def resolve_key(key: bytes | None = None) -> bytes:
    """Return the operator key. Never reads or writes a key inside the store."""
    if key is not None:
        if not isinstance(key, (bytes, bytearray)) or len(key) != KEY_LEN:
            raise EvidenceKeyError("operator key must be 32 bytes")
        return bytes(key)
    raw = os.environ.get(ENV_KEY, "").strip()
    if not raw:
        raise EvidenceKeyError(
            "WHISTLELOCK_KEY is required to store or open evidence. "
            "Provide 32 bytes as base64. The store does not keep the key. "
            "SHA-256 does not make evidence confidential."
        )
    try:
        decoded = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise EvidenceKeyError("WHISTLELOCK_KEY must be base64-encoded 32 bytes") from exc
    if len(decoded) != KEY_LEN:
        raise EvidenceKeyError("WHISTLELOCK_KEY must decode to 32 bytes")
    return decoded


def seal(key: bytes, plaintext: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(NONCE_LEN)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return ENVELOPE_MAGIC + nonce + ciphertext


def open_envelope(key: bytes, blob: bytes, aad: bytes) -> bytes:
    need = len(ENVELOPE_MAGIC) + NONCE_LEN + 16
    if len(blob) < need or not blob.startswith(ENVELOPE_MAGIC):
        raise EvidenceKeyError("stored evidence is not an AES-256-GCM envelope")
    off = len(ENVELOPE_MAGIC)
    nonce = blob[off : off + NONCE_LEN]
    ciphertext = blob[off + NONCE_LEN :]
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise EvidenceKeyError("evidence could not be opened") from exc


def is_envelope(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as handle:
        return handle.read(len(ENVELOPE_MAGIC)) == ENVELOPE_MAGIC


def _write_private(path: Path, blob: bytes) -> None:
    path.write_bytes(blob)
    try:
        os.chmod(path, 0o600)
    except OSError:
        return


def confidentiality_report(root: Path) -> dict:
    """Report what is actually on disk. Hashing is not treated as confidentiality."""
    p = store_paths(root)
    plaintext: list[str] = []
    sealed: list[str] = []
    if p["drops"].exists():
        for meta_path in sorted(p["drops"].glob("*/meta.json")):
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            drop_id = str(meta.get("drop_id") or meta_path.parent.name)
            stored = Path(str(meta.get("stored_path") or ""))
            if stored.is_file() and is_envelope(stored):
                sealed.append(drop_id)
            else:
                plaintext.append(drop_id)
    if p["packet"].exists():
        for item in sorted(p["packet"].iterdir(), key=lambda entry: entry.name):
            label = item.name + ("/" if item.is_dir() else "")
            if item.is_file() and is_envelope(item):
                sealed.append(item.name)
            else:
                plaintext.append(label)
    if plaintext and sealed:
        state = "mixed"
    elif plaintext:
        state = "none"
    else:
        state = CONFIDENTIALITY_SEALED
    readable: list[str] = []
    if p["released"].exists():
        for stamp in sorted(p["released"].iterdir(), key=lambda entry: entry.name):
            if not stamp.is_dir():
                continue
            for item in sorted(stamp.rglob("*")):
                if item.is_file() and item.name != "RELEASE_NOTICE.txt" and not is_envelope(item):
                    readable.append(f"{stamp.name}/{item.name}")
    return {
        "confidentiality": state,
        "encryption_at_rest": ENCRYPTION if state == CONFIDENTIALITY_SEALED else state,
        "plaintext_evidence": plaintext,
        "readable_release": readable,
        "key_stored": False,
        "ledger_labels_encrypted": False,
    }


def canon(fields: dict) -> str:
    body = {
        "entry_id": fields["entry_id"],
        "timestamp": fields["timestamp"],
        "kind": fields["kind"],
        "summary": fields["summary"],
        "drop_id": fields["drop_id"],
        "payload_sha256": fields["payload_sha256"],
        "source_note": fields["source_note"],
        "prev_hash": fields["prev_hash"],
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_json(fields: dict) -> str:
    return canon(fields)


def row_hash(fields: dict) -> str:
    return hashlib.sha256(canon(fields).encode("utf-8")).hexdigest()


def store_paths(root: Path) -> dict:
    root = Path(root)
    return {
        "root": root,
        "header": root / "HEADER.json",
        "ledger": root / "ledger.jsonl",
        "drops": root / "drops",
        "packet": root / "deadman" / "packet",
        "released": root / "deadman" / "released",
        "deadman": root / "deadman" / "state.json",
    }


def load_header(p: dict) -> dict:
    return json.loads(p["header"].read_text(encoding="utf-8"))


def write_header(p: dict, header: dict) -> None:
    p["header"].write_text(json.dumps(header, indent=2) + "\n", encoding="utf-8")


def last_hash(p: dict) -> str:
    if not p["ledger"].exists() or p["ledger"].stat().st_size == 0:
        return GENESIS
    last = ""
    with p["ledger"].open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                last = line
    return json.loads(last)["row_hash"]


def next_id(p: dict, prefix: str) -> str:
    n = 0
    if p["ledger"].exists():
        with p["ledger"].open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    n += 1
    return f"{prefix}-{n+1:04d}"


def append(p: dict, kind: str, summary: str, drop_id: str = "", payload: str = "", source: str = "") -> dict:
    if kind not in KINDS:
        raise ValueError(f"bad kind {kind}")
    fields = {
        "entry_id": next_id(p, "WL"),
        "timestamp": utc_now(),
        "kind": kind,
        "summary": summary,
        "drop_id": drop_id,
        "payload_sha256": payload,
        "source_note": source,
        "prev_hash": last_hash(p),
    }
    digest = row_hash(fields)
    rec = dict(fields)
    rec["canonical"] = canon(fields)
    rec["row_hash"] = digest
    with p["ledger"].open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, separators=(",", ":"), ensure_ascii=False) + "\n")
    return rec


def read_ledger(root: Path) -> list[dict]:
    p = store_paths(root)
    rows: list[dict] = []
    if not p["ledger"].exists():
        return rows
    with p["ledger"].open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def init(root: Path) -> dict:
    p = store_paths(root)
    if p["header"].exists():
        raise ValueError(f"store already exists: {root}")
    p["drops"].mkdir(parents=True)
    p["packet"].mkdir(parents=True)
    p["released"].mkdir(parents=True)
    header = {
        "spec": SPEC,
        "created": utc_now(),
        "encryption_at_rest": ENCRYPTION,
        "key_stored": False,
        "ledger_labels_encrypted": False,
        "note": (
            "Local drop ledger. File bytes are AES-256-GCM. The operator holds the key. "
            "Operator moves released packets. No anonymous send path."
        ),
    }
    write_header(p, header)
    p["ledger"].write_text("", encoding="utf-8")
    p["deadman"].write_text(
        json.dumps(
            {
                "armed": False,
                "interval_hours": 0,
                "armed_at": "",
                "last_checkin": "",
                "released": False,
                "last_release": "",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    rec = append(p, "note", "store genesis")
    return {
        "store": str(root),
        "spec": SPEC,
        "genesis": rec["row_hash"],
        "encryption_at_rest": ENCRYPTION,
        "key_stored": False,
        "confidentiality": CONFIDENTIALITY_SEALED,
    }


def drop(
    root: Path,
    src: Path,
    summary: str,
    source: str = "",
    url: str = "",
    key: bytes | None = None,
) -> dict:
    p = store_paths(root)
    if not p["header"].exists():
        raise ValueError("init the store first")
    src = Path(src)
    if not src.is_file():
        raise FileNotFoundError(src)
    file_key = resolve_key(key)
    plaintext = src.read_bytes()
    digest = sha256_bytes(plaintext)
    size = len(plaintext)
    drop_id = f"DR-{digest[:12]}"
    dest_dir = p["drops"] / drop_id
    dest = dest_dir / src.name
    if not dest.exists() or not is_envelope(dest):
        blob = seal(file_key, plaintext, drop_aad(drop_id))
        dest_dir.mkdir(parents=True, exist_ok=True)
        _write_private(dest, blob)
    meta = {
        "drop_id": drop_id,
        "original_name": src.name,
        "stored_path": str(dest),
        "size_bytes": size,
        "payload_sha256": digest,
        "source_note": source,
        "source_url": url,
        "imported": utc_now(),
        "encryption": ENCRYPTION,
    }
    _write_private(dest_dir / "meta.json", (json.dumps(meta, indent=2) + "\n").encode("utf-8"))
    rec = append(
        p,
        "drop",
        summary,
        drop_id=drop_id,
        payload=digest,
        source=source or url,
    )
    return {"drop_id": drop_id, "payload_sha256": digest, "size": size, "entry_id": rec["entry_id"]}


def load_deadman(p: dict) -> dict:
    return json.loads(p["deadman"].read_text(encoding="utf-8"))


def save_deadman(p: dict, state: dict) -> None:
    p["deadman"].write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def checkin(root: Path) -> dict:
    p = store_paths(root)
    state = load_deadman(p)
    state["last_checkin"] = utc_now()
    save_deadman(p, state)
    rec = append(p, "checkin", f"checkin at {state['last_checkin']}")
    return {"last_checkin": state["last_checkin"], "armed": state["armed"], "entry_id": rec["entry_id"]}


def arm(root: Path, hours: int) -> dict:
    if hours <= 0:
        raise ValueError("hours must be > 0")
    p = store_paths(root)
    state = load_deadman(p)
    state["armed"] = True
    state["interval_hours"] = hours
    state["armed_at"] = utc_now()
    state["last_checkin"] = state["armed_at"]
    state["released"] = False
    state["last_release"] = ""
    save_deadman(p, state)
    rec = append(p, "arm", f"armed {hours}h")
    return {"armed": True, "interval_hours": hours, "entry_id": rec["entry_id"]}


def parse_ts(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def tick(root: Path, key: bytes | None = None) -> dict:
    p = store_paths(root)
    state = load_deadman(p)
    if not state.get("armed"):
        return {"released": False, "reason": "not armed"}
    if state.get("released"):
        return {"released": True, "reason": "already released", "at": state.get("last_release")}
    last = state.get("last_checkin") or state.get("armed_at")
    if not last:
        return {"released": False, "reason": "no checkin clock"}
    age_h = (datetime.now(timezone.utc) - parse_ts(last)).total_seconds() / 3600.0
    if age_h < float(state["interval_hours"]):
        return {
            "released": False,
            "reason": "inside window",
            "age_hours": round(age_h, 4),
            "interval_hours": state["interval_hours"],
        }
    stamp = utc_now().replace(":", "")
    dest = p["released"] / stamp
    n = 2
    while dest.exists():
        dest = p["released"] / f"{stamp}-{n}"
        n += 1
    files: list[Path] = []
    refused: list[str] = []
    if p["packet"].exists():
        for item in sorted(p["packet"].iterdir(), key=lambda entry: entry.name):
            if item.is_file() and is_envelope(item):
                files.append(item)
            else:
                refused.append(item.name + ("/" if item.is_dir() else ""))
    if refused:
        return {"released": False, "reason": "plaintext packet refused", "refused": refused}
    file_key = None
    opened: list[tuple[str, bytes]] = []
    if files:
        try:
            file_key = resolve_key(key)
            for item in files:
                opened.append(
                    (item.name, open_envelope(file_key, item.read_bytes(), packet_aad(item.name)))
                )
        except EvidenceKeyError as exc:
            if "could not be opened" in str(exc):
                return {"released": False, "reason": "evidence could not be opened"}
            return {"released": False, "reason": "key required"}
    dest.mkdir(parents=True)
    copied = []
    try:
        for name, plain in opened:
            _write_private(dest / name, plain)
            copied.append(name)
        extra = ""
        if copied:
            extra = (
                "This packet was opened from AES-256-GCM envelopes into this folder.\n"
                "drops/ and packet/ stay encrypted. This folder is the readable copy.\n"
            )
        notice = (
            "WhistleLock dead-man release\n"
            f"released_at: {utc_now()}\n"
            f"last_checkin: {last}\n"
            f"interval_hours: {state['interval_hours']}\n"
            f"{extra}"
            "This packet was copied locally. WhistleLock did not mail it.\n"
            "The operator moves the files.\n"
        )
        _write_private(dest / "RELEASE_NOTICE.txt", notice.encode("utf-8"))
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    state["released"] = True
    state["last_release"] = utc_now()
    save_deadman(p, state)
    rec = append(p, "release", f"dead-man copied {len(copied)} items to {dest.name}")
    return {
        "released": True,
        "dest": str(dest),
        "copied": copied,
        "entry_id": rec["entry_id"],
    }


def verify(root: Path, refresh: bool = False, record: bool = True, key: bytes | None = None) -> dict:
    import urllib.request

    p = store_paths(root)
    errors = []
    expected = GENESIS
    rows = 0
    if not p["ledger"].exists():
        raise ValueError("no ledger")
    with p["ledger"].open(encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            if not line.strip():
                continue
            rec = json.loads(line)
            rows += 1
            fields = {k: rec[k] for k in HASHED_FIELDS}
            if row_hash(fields) != rec.get("row_hash"):
                errors.append(f"line {i} hash mismatch {rec.get('entry_id')}")
            if rec.get("prev_hash") != expected:
                errors.append(f"line {i} chain break {rec.get('entry_id')}")
            expected = rec.get("row_hash")
    missing = []
    url_mismatch = []
    file_key = None
    key_error = ""
    try:
        file_key = resolve_key(key)
    except EvidenceKeyError as exc:
        key_error = str(exc)
    for meta_path in p["drops"].glob("*/meta.json"):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        stored = Path(meta["stored_path"])
        if not stored.is_file():
            missing.append(meta["drop_id"])
            continue
        blob = stored.read_bytes()
        if not blob.startswith(ENVELOPE_MAGIC):
            errors.append(f"drop {meta['drop_id']} plaintext evidence refused")
            continue
        if file_key is None:
            errors.append(f"drop {meta['drop_id']} {key_error}")
            continue
        try:
            plain = open_envelope(file_key, blob, drop_aad(str(meta["drop_id"])))
        except EvidenceKeyError as exc:
            errors.append(f"drop {meta['drop_id']} {exc}")
            continue
        got = sha256_bytes(plain)
        if got != meta["payload_sha256"]:
            errors.append(f"drop {meta['drop_id']} payload hash mismatch")
        if refresh and meta.get("source_url"):
            try:
                with urllib.request.urlopen(meta["source_url"], timeout=20) as resp:
                    remote = hashlib.sha256(resp.read()).hexdigest()
                if remote != meta["payload_sha256"]:
                    url_mismatch.append(meta["drop_id"])
            except Exception as e:  # noqa: BLE001 — verify must not crash the store
                errors.append(f"drop {meta['drop_id']} refresh failed: {e}")
    out = {
        "ok": not errors and not missing and not url_mismatch,
        "rows": rows,
        "errors": errors,
        "missing_files": missing,
        "url_mismatch": url_mismatch,
        "entry_id": "",
    }
    if record:
        rec = append(
            p,
            "verify",
            f"verify rows={rows} errors={len(errors)} missing={len(missing)} refresh={refresh}",
        )
        out["entry_id"] = rec["entry_id"]
    return out


def list_store(root: Path) -> dict:
    p = store_paths(root)
    drops = []
    for meta_path in sorted(p["drops"].glob("*/meta.json")):
        drops.append(json.loads(meta_path.read_text(encoding="utf-8")))
    rows = 0
    if p["ledger"].exists():
        with p["ledger"].open(encoding="utf-8") as f:
            rows = sum(1 for line in f if line.strip())
    report = confidentiality_report(root)
    return {
        "store": str(root),
        "spec": load_header(p)["spec"],
        "rows": rows,
        "drops": drops,
        "deadman": load_deadman(p),
        "packet_items": [x.name for x in p["packet"].iterdir()] if p["packet"].exists() else [],
        "confidentiality": report["confidentiality"],
        "encryption_at_rest": report["encryption_at_rest"],
        "plaintext_evidence": report["plaintext_evidence"],
        "readable_release": report["readable_release"],
        "key_stored": False,
        "ledger_labels_encrypted": False,
    }


def place_packet(root: Path, src: Path, key: bytes | None = None) -> dict:
    """Seal a file the operator already has into deadman/packet/. Not a mailer."""
    p = store_paths(root)
    if not p["header"].exists():
        raise ValueError("init the store first")
    src = Path(src)
    if not src.is_file():
        raise FileNotFoundError(src)
    file_key = resolve_key(key)
    blob = seal(file_key, src.read_bytes(), packet_aad(src.name))
    p["packet"].mkdir(parents=True, exist_ok=True)
    dest = p["packet"] / src.name
    _write_private(dest, blob)
    return {"packet": str(dest), "name": src.name, "encryption": ENCRYPTION}


def force_overdue(root: Path) -> dict:
    """Test helper: set last_checkin far in the past so the next tick is overdue."""
    p = store_paths(root)
    state = load_deadman(p)
    state["last_checkin"] = "2000-01-01T00:00:00Z"
    save_deadman(p, state)
    return {"last_checkin": state["last_checkin"], "armed": state.get("armed")}
