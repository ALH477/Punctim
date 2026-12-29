# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Event Fabric identity, ACL, envelope, handshake, and CLI smoke tests."""
import json
import os
import stat
import time

from langgraph_agents.cli import main
from langgraph_agents.fabric_auth import (
    CapabilityACL,
    EventEnvelope,
    HandshakeSession,
    NodeIdentity,
    TopicGrant,
    topic_match,
)


def test_keygen_sign_and_tamper():
    ident = NodeIdentity.generate()
    msg = b"fabric-auth"
    sig = ident.sign(msg)
    from langgraph_agents.fabric_auth import verify_sig
    assert verify_sig(msg, sig, ident.public_key)
    bad = bytearray(sig)
    bad[0] ^= 1
    assert not verify_sig(msg, bytes(bad), ident.public_key)


def test_identity_save_mode(tmp_path):
    ident = NodeIdentity.generate()
    path = tmp_path / "id.json"
    ident.save(path)
    mode = stat.S_IMODE(path.stat().st_mode)
    assert mode == 0o600
    loaded = NodeIdentity.load(path)
    assert loaded.public_key == ident.public_key
    assert loaded.node_id == ident.node_id


def test_topic_wildcards():
    assert topic_match("game/lobby", "game/lobby")
    assert topic_match("game/+", "game/lobby")
    assert not topic_match("game/+", "game/a/b")
    assert topic_match("sport/#", "sport/tennis")
    assert topic_match("sport/#", "sport")
    assert not topic_match("sport/#", "game")


def _grant(issuer: NodeIdentity, subject: NodeIdentity, topic: str, action: str, ttl: int = 60):
    now = int(time.time())
    return TopicGrant(
        issuer=issuer.public_key.hex(),
        subject=subject.public_key.hex(),
        topics=[topic],
        actions=[action],
        issued_at=now,
        expires_at=now + ttl,
    ).sign(issuer)


def test_acl_actions_and_expiry():
    issuer = NodeIdentity.generate()
    subject = NodeIdentity.generate()
    acl = CapabilityACL([issuer.public_key.hex()])
    grant = _grant(issuer, subject, "game/#", "publish")
    assert acl.allows(grant, subject.public_key.hex(), "game/lobby", "publish")
    assert not acl.allows(grant, subject.public_key.hex(), "game/lobby", "subscribe")
    assert not acl.allows(grant, subject.public_key.hex(), "voice/1", "publish")
    expired = _grant(issuer, subject, "game/#", "publish", ttl=-5)
    assert not acl.verify_grant(expired)
    tampered = TopicGrant.from_json(grant.to_json())
    tampered.topics = ["voice/#"]
    assert not acl.verify_grant(tampered)


def test_acl_moderate():
    issuer = NodeIdentity.generate()
    subject = NodeIdentity.generate()
    acl = CapabilityACL([issuer.public_key.hex()])
    grant = _grant(issuer, subject, "mod/#", "moderate")
    assert acl.allows(grant, subject.public_key.hex(), "mod/lobby", "moderate")
    assert not acl.allows(grant, subject.public_key.hex(), "mod/lobby", "publish")


def test_encrypted_envelope_roundtrip():
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    sender = NodeIdentity.generate()
    rx = X25519PrivateKey.generate()
    tx = X25519PrivateKey.generate()
    env = EventEnvelope(
        topic="game/lobby",
        schema_id="chat.v1",
        sender_pubkey=sender.public_key.hex(),
        seq=1,
        timestamp_ns=time.time_ns(),
        payload=b"hello fabric",
    )
    env.encrypt(rx.public_key().public_bytes_raw(), tx.private_bytes_raw())
    env.sign(sender)
    assert env.verify()
    plain = env.decrypt(rx.private_bytes_raw(), tx.public_key().public_bytes_raw())
    assert plain == b"hello fabric"
    env.payload = env.payload[:-1] + bytes([env.payload[-1] ^ 1])
    try:
        env.decrypt(rx.private_bytes_raw(), tx.public_key().public_bytes_raw())
        assert False, "tamper should fail"
    except Exception:
        pass


def test_handshake_session_and_replay():
    client_id = NodeIdentity.generate()
    server_id = NodeIdentity.generate()
    client = HandshakeSession(client_id, 0)
    server = HandshakeSession(server_id, 1)
    client.start()
    server.start()
    hello = client.client_hello()
    reply = server.server_accept(hello)
    client.client_finish(reply)
    ping = client.seal(b"ping")
    assert server.open(ping) == b"ping"
    pong = server.seal(b"pong")
    assert client.open(pong) == b"pong"
    try:
        client.open(pong)
        assert False, "replay should fail"
    except ValueError:
        pass


def test_handshake_mitm_rejected():
    client_id = NodeIdentity.generate()
    server_id = NodeIdentity.generate()
    client = HandshakeSession(client_id, 0)
    server = HandshakeSession(server_id, 1)
    client.start()
    server.start()
    hello = bytearray(client.client_hello())
    hello[110] ^= 1
    try:
        server.server_accept(bytes(hello))
        assert False, "MITM signature should fail"
    except ValueError:
        pass


def test_cli_identity_and_acl(tmp_path, capsys):
    path = tmp_path / "id.json"
    rc = main(["identity", "init", "--path", str(path)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "node_id" in out
    rc = main(["identity", "show", "--path", str(path)])
    assert rc == 0
    ident = NodeIdentity.load(path)
    subject = NodeIdentity.generate()
    grant_path = tmp_path / "grant.json"
    rc = main([
        "acl", "grant", "--path", str(path),
        "--subject", subject.public_key.hex(),
        "--topic", "game/#", "--action", "publish",
        "--out", str(grant_path),
    ])
    assert rc == 0
    rc = main([
        "acl", "verify", "--grant", str(grant_path),
        "--issuer", ident.public_key.hex(),
        "--topic", "game/lobby", "--action", "publish",
    ])
    assert rc == 0
    rc = main([
        "acl", "verify", "--grant", str(grant_path),
        "--issuer", ident.public_key.hex(),
        "--topic", "game/lobby", "--action", "subscribe",
    ])
    assert rc == 1
