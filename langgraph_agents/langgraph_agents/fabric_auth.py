# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Thin Event Fabric identity, ACL, envelope, and handshake wrapper.

Prefers ``libpunctim.so`` (Exsecutor logic + libsodium) via ctypes.
Falls back to ``cryptography`` Ed25519 / X25519 / ChaCha20-Poly1305
when the native library is absent. No hardcoded keys. Outer envelopes
never touch the 17-byte DeModFrame.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from langgraph_agents.repo_paths import punctim_root

ACTIONS = ("publish", "subscribe", "moderate")
ACTION_BITS = {"publish": 1, "subscribe": 2, "moderate": 4}

_LIB = None
_LOAD_ERROR = ""


def _load_native():
    global _LIB, _LOAD_ERROR
    if _LIB is not None or _LOAD_ERROR:
        return _LIB
    root = punctim_root()
    candidates = []
    env = os.environ.get("LIBPUNCTIM_SO", "")
    if env:
        candidates.append(Path(env))
    candidates.append(root / "libpunctim" / "libpunctim.so")
    for path in candidates:
        if not path.is_file():
            continue
        try:
            lib = ctypes.CDLL(str(path))
        except OSError as exc:
            _LOAD_ERROR = str(exc)
            continue
        if not hasattr(lib, "punctim_fabric_available"):
            continue
        lib.punctim_fabric_available.restype = ctypes.c_int
        lib.punctim_fabric_topic_match.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        lib.punctim_fabric_topic_match.restype = ctypes.c_int
        _LIB = lib
        return _LIB
    _LOAD_ERROR = _LOAD_ERROR or "libpunctim.so not found"
    return None


def native_available() -> bool:
    lib = _load_native()
    return bool(lib and lib.punctim_fabric_available())


def topic_match(pattern: str, topic: str) -> bool:
    lib = _load_native()
    if lib is not None:
        return lib.punctim_fabric_topic_match(pattern.encode(), topic.encode()) == 1
    return _py_topic_match(pattern, topic)


def _py_topic_match(pattern: str, topic: str) -> bool:
    if not pattern or not topic:
        return False
    ps, ts = pattern.split("/"), topic.split("/")
    i = 0
    while i < len(ps):
        if ps[i] == "#":
            return i == len(ps) - 1
        if i >= len(ts):
            return False
        if ps[i] != "+" and ps[i] != ts[i]:
            return False
        i += 1
    return i == len(ts)


def _canonical(obj: dict) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def _write_secret(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, data)
    finally:
        os.close(fd)
    os.chmod(path, 0o600)


@dataclass
class NodeIdentity:
    public_key: bytes
    secret_key: bytes

    @property
    def node_id(self) -> str:
        return hashlib.sha256(self.public_key).hexdigest()[:16]

    @classmethod
    def generate(cls) -> "NodeIdentity":
        lib = _load_native()
        if lib and lib.punctim_fabric_available():
            pk = (ctypes.c_uint8 * 32)()
            sk = (ctypes.c_uint8 * 64)()
            lib.punctim_fabric_keygen.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            if lib.punctim_fabric_keygen(pk, sk) != 0:
                raise RuntimeError("native keygen failed")
            return cls(bytes(pk), bytes(sk))
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        sk = Ed25519PrivateKey.generate()
        raw_sk = sk.private_bytes_raw()
        pk = sk.public_key().public_bytes_raw()
        return cls(pk, raw_sk + pk)

    def sign(self, msg: bytes) -> bytes:
        lib = _load_native()
        if lib and lib.punctim_fabric_available() and len(self.secret_key) == 64:
            sig = (ctypes.c_uint8 * 64)()
            buf = (ctypes.c_uint8 * len(msg)).from_buffer_copy(msg)
            sk = (ctypes.c_uint8 * 64).from_buffer_copy(self.secret_key)
            lib.punctim_fabric_sign.argtypes = [
                ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p
            ]
            if lib.punctim_fabric_sign(buf, len(msg), sk, sig) != 0:
                raise RuntimeError("native sign failed")
            return bytes(sig)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        seed = self.secret_key[:32]
        return Ed25519PrivateKey.from_private_bytes(seed).sign(msg)

    def save(self, path: str | Path) -> None:
        blob = json.dumps({
            "alg": "ed25519",
            "public_key": self.public_key.hex(),
            "secret_key": self.secret_key.hex(),
            "node_id": self.node_id,
        }).encode()
        _write_secret(Path(path), blob)

    @classmethod
    def load(cls, path: str | Path) -> "NodeIdentity":
        data = json.loads(Path(path).read_text())
        return cls(bytes.fromhex(data["public_key"]), bytes.fromhex(data["secret_key"]))


def verify_sig(msg: bytes, sig: bytes, pk: bytes) -> bool:
    lib = _load_native()
    if lib and lib.punctim_fabric_available():
        lib.punctim_fabric_verify.argtypes = [
            ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p
        ]
        rc = lib.punctim_fabric_verify(
            (ctypes.c_uint8 * len(msg)).from_buffer_copy(msg), len(msg),
            (ctypes.c_uint8 * 64).from_buffer_copy(sig),
            (ctypes.c_uint8 * 32).from_buffer_copy(pk),
        )
        return rc == 0
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(pk).verify(sig, msg)
        return True
    except Exception:
        return False


@dataclass
class TopicGrant:
    issuer: str
    subject: str
    topics: list[str]
    actions: list[str]
    issued_at: int
    expires_at: int
    signature: str = ""

    def body(self) -> dict:
        return {
            "actions": list(self.actions),
            "expires_at": int(self.expires_at),
            "issued_at": int(self.issued_at),
            "issuer": self.issuer,
            "subject": self.subject,
            "topics": list(self.topics),
        }

    def sign(self, identity: NodeIdentity) -> "TopicGrant":
        self.signature = identity.sign(_canonical(self.body())).hex()
        return self

    def to_json(self) -> str:
        d = self.body()
        d["signature"] = self.signature
        return json.dumps(d, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> "TopicGrant":
        d = json.loads(text)
        return cls(
            issuer=d["issuer"], subject=d["subject"], topics=list(d["topics"]),
            actions=list(d["actions"]), issued_at=int(d["issued_at"]),
            expires_at=int(d["expires_at"]), signature=d.get("signature", ""),
        )

    def packed(self) -> bytes:
        mask = 0
        for a in self.actions:
            mask |= ACTION_BITS[a]
        topic = self.topics[0].encode() if self.topics else b""
        buf = bytearray(128)
        buf[0:32] = bytes.fromhex(self.issuer)
        buf[32:64] = bytes.fromhex(self.subject)
        buf[64] = mask
        buf[65:73] = int(self.issued_at).to_bytes(8, "big")
        buf[73:81] = int(self.expires_at).to_bytes(8, "big")
        buf[81] = len(topic)
        buf[82:82 + len(topic)] = topic
        return bytes(buf)


class CapabilityACL:
    def __init__(self, trusted_issuers: Iterable[str]):
        self.trusted = {x.lower() for x in trusted_issuers}

    def verify_grant(self, grant: TopicGrant, now: int | None = None) -> bool:
        now = int(time.time()) if now is None else now
        if grant.issuer.lower() not in self.trusted:
            return False
        if grant.expires_at and now > grant.expires_at:
            return False
        if now < grant.issued_at:
            return False
        if not grant.signature:
            return False
        return verify_sig(_canonical(grant.body()), bytes.fromhex(grant.signature),
                          bytes.fromhex(grant.issuer))

    def allows(self, grant: TopicGrant, subject: str, topic: str, action: str,
               now: int | None = None) -> bool:
        if action not in ACTIONS:
            return False
        if grant.subject.lower() != subject.lower():
            return False
        if action not in grant.actions:
            return False
        if not self.verify_grant(grant, now=now):
            return False
        return any(topic_match(p, topic) for p in grant.topics)


@dataclass
class EventEnvelope:
    topic: str
    schema_id: str
    sender_pubkey: str
    seq: int
    timestamp_ns: int
    payload: bytes
    signature: str = ""
    enc: str = "none"
    recipient_pk: str = ""

    def body(self) -> dict:
        return {
            "enc": self.enc,
            "payload": self.payload.hex(),
            "recipient_pk": self.recipient_pk,
            "schema_id": self.schema_id,
            "sender_pubkey": self.sender_pubkey,
            "seq": int(self.seq),
            "timestamp_ns": int(self.timestamp_ns),
            "topic": self.topic,
        }

    def sign(self, identity: NodeIdentity) -> "EventEnvelope":
        self.signature = identity.sign(_canonical(self.body())).hex()
        return self

    def verify(self) -> bool:
        if not self.signature:
            return False
        return verify_sig(_canonical(self.body()), bytes.fromhex(self.signature),
                          bytes.fromhex(self.sender_pubkey))

    def encrypt(self, recipient_x25519_pk: bytes, sender_x25519_sk: bytes) -> "EventEnvelope":
        from cryptography.hazmat.primitives.asymmetric.x25519 import (
            X25519PrivateKey, X25519PublicKey,
        )
        from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
        shared = X25519PrivateKey.from_private_bytes(sender_x25519_sk).exchange(
            X25519PublicKey.from_public_bytes(recipient_x25519_pk)
        )
        key = hashlib.sha256(b"punctim-fabric-envelope" + shared).digest()
        nonce = os.urandom(12)
        ct = ChaCha20Poly1305(key).encrypt(nonce, self.payload, None)
        self.payload = nonce + ct
        self.enc = "x25519-chacha20poly1305"
        self.recipient_pk = recipient_x25519_pk.hex()
        return self

    def decrypt(self, recipient_x25519_sk: bytes, sender_x25519_pk: bytes) -> bytes:
        from cryptography.hazmat.primitives.asymmetric.x25519 import (
            X25519PrivateKey, X25519PublicKey,
        )
        from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
        shared = X25519PrivateKey.from_private_bytes(recipient_x25519_sk).exchange(
            X25519PublicKey.from_public_bytes(sender_x25519_pk)
        )
        key = hashlib.sha256(b"punctim-fabric-envelope" + shared).digest()
        nonce, ct = self.payload[:12], self.payload[12:]
        return ChaCha20Poly1305(key).decrypt(nonce, ct, None)


class Session(ctypes.Structure):
    _fields_ = [
        ("status", ctypes.c_uint8 * 24),
        ("role", ctypes.c_uint8),
        ("sign_pk", ctypes.c_uint8 * 32),
        ("sign_sk", ctypes.c_uint8 * 64),
        ("kx_pk", ctypes.c_uint8 * 32),
        ("kx_sk", ctypes.c_uint8 * 32),
        ("local_nonce", ctypes.c_uint8 * 32),
        ("peer_sign_pk", ctypes.c_uint8 * 32),
        ("peer_kx_pk", ctypes.c_uint8 * 32),
        ("peer_nonce", ctypes.c_uint8 * 32),
        ("rx", ctypes.c_uint8 * 32),
        ("tx", ctypes.c_uint8 * 32),
    ]


@dataclass
class HandshakeSession:
    identity: NodeIdentity
    role: int
    native: Session | None = None
    established: bool = False
    _rx: int = 0
    _tx: int = 0
    _rx_key: bytes = b""
    _tx_key: bytes = b""
    _peer_pk: bytes = b""
    _eph_sk: bytes = b""
    _eph_pk: bytes = b""
    _nonce: bytes = field(default_factory=lambda: os.urandom(32))

    def start(self) -> None:
        lib = _load_native()
        if lib and lib.punctim_fabric_available():
            self.native = Session()
            lib.punctim_fabric_session_init.argtypes = [
                ctypes.POINTER(Session), ctypes.c_uint8, ctypes.c_void_p, ctypes.c_void_p
            ]
            rc = lib.punctim_fabric_session_init(
                ctypes.byref(self.native), self.role,
                (ctypes.c_uint8 * 32).from_buffer_copy(self.identity.public_key),
                (ctypes.c_uint8 * 64).from_buffer_copy(self.identity.secret_key),
            )
            if rc != 0:
                raise RuntimeError("session init failed")
            return
        from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
        sk = X25519PrivateKey.generate()
        self._eph_sk = sk.private_bytes_raw()
        self._eph_pk = sk.public_key().public_bytes_raw()

    def client_hello(self) -> bytes:
        if self.native is not None:
            lib = _load_native()
            out = (ctypes.c_uint8 * 168)()
            lib.punctim_fabric_hs_hello.argtypes = [ctypes.POINTER(Session), ctypes.c_void_p]
            if lib.punctim_fabric_hs_hello(ctypes.byref(self.native), out) != 0:
                raise RuntimeError("hello failed")
            return bytes(out)
        return self._py_hello(1, 0)

    def server_accept(self, hello: bytes) -> bytes:
        if self.native is not None:
            lib = _load_native()
            out = (ctypes.c_uint8 * 168)()
            lib.punctim_fabric_hs_accept.argtypes = [
                ctypes.POINTER(Session), ctypes.c_void_p, ctypes.c_void_p
            ]
            rc = lib.punctim_fabric_hs_accept(
                ctypes.byref(self.native),
                (ctypes.c_uint8 * 168).from_buffer_copy(hello), out,
            )
            if rc != 0:
                raise ValueError("handshake rejected")
            self.established = True
            return bytes(out)
        self._py_check_hello(hello, 1, 0)
        reply = self._py_hello(2, 1, peer=hello)
        self._py_derive(hello[8:40], client=False)
        self.established = True
        return reply

    def client_finish(self, reply: bytes) -> None:
        if self.native is not None:
            lib = _load_native()
            lib.punctim_fabric_hs_finish.argtypes = [ctypes.POINTER(Session), ctypes.c_void_p]
            rc = lib.punctim_fabric_hs_finish(
                ctypes.byref(self.native),
                (ctypes.c_uint8 * 168).from_buffer_copy(reply),
            )
            if rc != 0:
                raise ValueError("handshake rejected")
            self.established = True
            return
        self._py_check_hello(reply, 2, 1)
        self._py_derive(reply[8:40], client=True)
        self.established = True

    def seal(self, plain: bytes) -> bytes:
        if self.native is not None:
            lib = _load_native()
            need = 8 + 16 + len(plain)
            out = (ctypes.c_uint8 * need)()
            n = ctypes.c_size_t(need)
            lib.punctim_fabric_session_seal.argtypes = [
                ctypes.POINTER(Session), ctypes.c_void_p, ctypes.c_size_t,
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
            ]
            rc = lib.punctim_fabric_session_seal(
                ctypes.byref(self.native),
                (ctypes.c_uint8 * len(plain)).from_buffer_copy(plain), len(plain),
                out, ctypes.byref(n),
            )
            if rc != 0:
                raise RuntimeError("seal failed")
            return bytes(out)[: n.value]
        from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
        nonce = self._tx.to_bytes(12, "big")
        ct = ChaCha20Poly1305(self._tx_key).encrypt(nonce, plain, None)
        blob = self._tx.to_bytes(8, "big") + ct
        self._tx += 1
        return blob

    def open(self, sealed: bytes) -> bytes:
        if self.native is not None:
            lib = _load_native()
            out = (ctypes.c_uint8 * max(1, len(sealed)))()
            n = ctypes.c_size_t(len(sealed))
            lib.punctim_fabric_session_open.argtypes = [
                ctypes.POINTER(Session), ctypes.c_void_p, ctypes.c_size_t,
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
            ]
            rc = lib.punctim_fabric_session_open(
                ctypes.byref(self.native),
                (ctypes.c_uint8 * len(sealed)).from_buffer_copy(sealed), len(sealed),
                out, ctypes.byref(n),
            )
            if rc != 0:
                raise ValueError("open rejected")
            return bytes(out)[: n.value]
        from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
        counter = int.from_bytes(sealed[:8], "big")
        if counter != self._rx:
            raise ValueError("replay or out-of-order")
        nonce = counter.to_bytes(12, "big")
        plain = ChaCha20Poly1305(self._rx_key).decrypt(nonce, sealed[8:], None)
        self._rx += 1
        return plain

    def _py_hello(self, genus: int, role: int, peer: bytes | None = None) -> bytes:
        msg = bytearray(168)
        msg[0:4] = bytes.fromhex("50584831")
        msg[4] = 1
        msg[5] = genus
        msg[6] = role
        msg[8:40] = self._eph_pk
        msg[40:72] = self.identity.public_key
        msg[72:104] = self._nonce
        if genus == 1:
            transcript = b"PXF1-HS-CLIENT" + self.identity.public_key + self._eph_pk + self._nonce
        else:
            assert peer is not None
            transcript = (
                b"PXF1-HS-SERVER" + peer[40:72] + self.identity.public_key
                + peer[8:40] + self._eph_pk + peer[72:104] + self._nonce
            )
        msg[104:168] = self.identity.sign(transcript)
        if peer is not None:
            self._peer_hello = peer
        return bytes(msg)

    def _py_check_hello(self, msg: bytes, genus: int, role: int) -> None:
        if len(msg) != 168 or msg[0:4] != bytes.fromhex("50584831") or msg[4] != 1:
            raise ValueError("bad hello")
        if msg[5] != genus or msg[6] != role:
            raise ValueError("bad hello role")
        if genus == 1:
            transcript = b"PXF1-HS-CLIENT" + msg[40:72] + msg[8:40] + msg[72:104]
        else:
            transcript = (
                b"PXF1-HS-SERVER" + self.identity.public_key + msg[40:72]
                + self._eph_pk + msg[8:40] + self._nonce + msg[72:104]
            )
        if not verify_sig(transcript, msg[104:168], msg[40:72]):
            raise ValueError("bad signature")
        self._peer_pk = msg[40:72]
        self._peer_hello = msg

    def _py_derive(self, peer_eph: bytes, client: bool) -> None:
        from cryptography.hazmat.primitives.asymmetric.x25519 import (
            X25519PrivateKey, X25519PublicKey,
        )
        shared = X25519PrivateKey.from_private_bytes(self._eph_sk).exchange(
            X25519PublicKey.from_public_bytes(peer_eph)
        )
        a = hashlib.sha256(b"punctim-hs-a" + shared).digest()
        b = hashlib.sha256(b"punctim-hs-b" + shared).digest()
        if client:
            self._tx_key, self._rx_key = a, b
        else:
            self._tx_key, self._rx_key = b, a
