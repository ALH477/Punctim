/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC. */
#include "punctim_fabric.h"

#include <stdio.h>
#include <string.h>

static int g_fails;

static void expect(int cond, const char *msg)
{
    if (!cond) {
        fprintf(stderr, "FAIL: %s\n", msg);
        g_fails++;
    }
}

static void test_topics_and_acl(void)
{
    uint8_t grant[128];
    uint8_t issuer[32];
    uint8_t subject[32];
    memset(grant, 0, sizeof grant);
    memset(issuer, 0xa1, 32);
    memset(subject, 0xb2, 32);
    memcpy(grant, issuer, 32);
    memcpy(grant + 32, subject, 32);
    grant[64] = PUNCTIM_FABRIC_ACT_PUBLISH | PUNCTIM_FABRIC_ACT_SUBSCRIBE;
    grant[72] = 10;
    grant[80] = 20;
    grant[81] = 6;
    memcpy(grant + 82, "game/#", 6);

    expect(punctim_fabric_topic_match("game/lobby", "game/lobby") == 1, "exact");
    expect(punctim_fabric_topic_match("game/+", "game/lobby") == 1, "plus");
    expect(punctim_fabric_topic_match("game/+", "game/a/b") == 0, "plus span");
    expect(punctim_fabric_topic_match("sport/#", "sport/tennis") == 1, "hash");
    expect(punctim_fabric_topic_match("sport/#", "sport") == 1, "hash parent");
    expect(punctim_fabric_acl_check(grant, issuer, subject, PUNCTIM_FABRIC_ACT_PUBLISH, 15, "game/x") == 0, "acl allow");
    expect(punctim_fabric_acl_check(grant, issuer, subject, PUNCTIM_FABRIC_ACT_MODERATE, 15, "game/x") == 1, "acl action");
    expect(punctim_fabric_acl_check(grant, issuer, subject, PUNCTIM_FABRIC_ACT_PUBLISH, 21, "game/x") == 2, "acl expiry");
}

static void test_header(void)
{
    uint8_t cap[24];
    expect(punctim_fabric_envelope_seal_header(cap, 1, 4, 8, 9, 11) == 0, "seal header");
    expect(punctim_fabric_envelope_open_header(cap) == 0, "open header");
    cap[0] ^= 0xff;
    expect(punctim_fabric_envelope_open_header(cap) != 0, "bad magic");
}

static void test_crypto_or_stub(void)
{
    uint8_t pk[32], sk[64], sig[64], pk2[32], sk2[64];
    uint8_t bpk[32], bsk[32], bpk2[32], bsk2[32];
    uint8_t sealed[128], plain[64];
    size_t slen = sizeof sealed, plen = sizeof plain;
    const uint8_t msg[] = "fabric";

    printf("fabric crypto backend: %s logic: %s\n",
           punctim_fabric_backend(), punctim_fabric_logic_backend());

    if (!punctim_fabric_available()) {
        expect(punctim_fabric_keygen(pk, sk) == PUNCTIM_ERR_UNSUPPORTED, "stub keygen");
        expect(punctim_fabric_box_seal(msg, 6, pk, sk, sealed, &slen) == PUNCTIM_ERR_UNSUPPORTED, "stub box");
        return;
    }

    expect(punctim_fabric_keygen(pk, sk) == 0, "keygen");
    expect(punctim_fabric_sign(msg, 6, sk, sig) == 0, "sign");
    expect(punctim_fabric_verify(msg, 6, sig, pk) == 0, "verify");
    sig[0] ^= 1;
    expect(punctim_fabric_verify(msg, 6, sig, pk) == PUNCTIM_ERR_AUTH, "tamper sig");

    expect(punctim_fabric_keygen(pk2, sk2) == 0, "keygen2");
    expect(punctim_fabric_box_keygen(bpk, bsk) == 0, "box keygen");
    expect(punctim_fabric_box_keygen(bpk2, bsk2) == 0, "box keygen2");
    slen = sizeof sealed;
    expect(punctim_fabric_box_seal(msg, 6, bpk2, bsk, sealed, &slen) == 0, "box seal");
    plen = sizeof plain;
    expect(punctim_fabric_box_open(sealed, slen, bpk, bsk2, plain, &plen) == 0, "box open");
    expect(plen == 6 && memcmp(plain, msg, 6) == 0, "box payload");
    sealed[30] ^= 1;
    plen = sizeof plain;
    expect(punctim_fabric_box_open(sealed, slen, bpk, bsk2, plain, &plen) == PUNCTIM_ERR_AUTH, "box tamper");
}

static void test_handshake(void)
{
    punctim_fabric_session_t client, server;
    uint8_t cpk[32], csk[64], spk[32], ssk[64];
    uint8_t hello[168], reply[168], sealed[128], plain[64];
    size_t slen, plen;
    const uint8_t ping[] = "ping";
    const uint8_t pong[] = "pong";

    if (!punctim_fabric_available()) {
        expect(punctim_fabric_session_init(&client, 0, cpk, csk) == PUNCTIM_ERR_UNSUPPORTED, "stub hs");
        return;
    }

    expect(punctim_fabric_keygen(cpk, csk) == 0, "client id");
    expect(punctim_fabric_keygen(spk, ssk) == 0, "server id");
    expect(punctim_fabric_session_init(&client, PUNCTIM_FABRIC_ROLE_CLIENT, cpk, csk) == 0, "client init");
    expect(punctim_fabric_session_init(&server, PUNCTIM_FABRIC_ROLE_SERVER, spk, ssk) == 0, "server init");
    expect(punctim_fabric_hs_hello(&client, hello) == 0, "client hello");
    expect(punctim_fabric_hs_accept(&server, hello, reply) == 0, "server accept");
    expect(punctim_fabric_hs_finish(&client, reply) == 0, "client finish");
    expect(client.status[0] == PUNCTIM_FABRIC_HS_ESTABLISHED, "client established");
    expect(server.status[0] == PUNCTIM_FABRIC_HS_ESTABLISHED, "server established");

    slen = sizeof sealed;
    expect(punctim_fabric_session_seal(&client, ping, 4, sealed, &slen) == 0, "client seal");
    plen = sizeof plain;
    expect(punctim_fabric_session_open(&server, sealed, slen, plain, &plen) == 0, "server open");
    expect(plen == 4 && memcmp(plain, ping, 4) == 0, "ping payload");

    slen = sizeof sealed;
    expect(punctim_fabric_session_seal(&server, pong, 4, sealed, &slen) == 0, "server seal");
    plen = sizeof plain;
    expect(punctim_fabric_session_open(&client, sealed, slen, plain, &plen) == 0, "client open");
    expect(plen == 4 && memcmp(plain, pong, 4) == 0, "pong payload");

    /* replay the last server packet */
    plen = sizeof plain;
    expect(punctim_fabric_session_open(&client, sealed, slen, plain, &plen) == PUNCTIM_ERR_AUTH, "replay");

    /* MITM: flip a signature byte on a fresh handshake */
    expect(punctim_fabric_session_init(&client, PUNCTIM_FABRIC_ROLE_CLIENT, cpk, csk) == 0, "client reinit");
    expect(punctim_fabric_session_init(&server, PUNCTIM_FABRIC_ROLE_SERVER, spk, ssk) == 0, "server reinit");
    expect(punctim_fabric_hs_hello(&client, hello) == 0, "hello2");
    hello[110] ^= 0x01;
    expect(punctim_fabric_hs_accept(&server, hello, reply) == PUNCTIM_ERR_AUTH, "mitm sig");
}

int main(void)
{
    test_topics_and_acl();
    test_header();
    test_crypto_or_stub();
    test_handshake();
    if (g_fails) {
        fprintf(stderr, "%d checks failed\n", g_fails);
        return 1;
    }
    printf("fabric tests: ok\n");
    return 0;
}
