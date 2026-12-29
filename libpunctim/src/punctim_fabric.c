/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Thin commodity-crypto shim for the Event Fabric. Protocol matching,
 * ACL verdicts, framing, handshake state, and nonce counters are the
 * Exsecutor unit (or its C11 fallback). This file only calls libsodium.
 */
#include "punctim_fabric.h"
#include "fabric_exs.h"

#include <string.h>

#ifdef PUNCTIM_HAVE_EXSECUTOR
static const char punctim_fabric_logic_name[] = "exsecutor";
#else
static const char punctim_fabric_logic_name[] = "c11-fallback";
#endif

#ifdef PUNCTIM_WITH_SODIUM
#include <sodium.h>
#endif

int punctim_fabric_available(void)
{
#ifdef PUNCTIM_WITH_SODIUM
    return 1;
#else
    return 0;
#endif
}

const char *punctim_fabric_backend(void)
{
#ifdef PUNCTIM_WITH_SODIUM
    return "libsodium";
#else
    return "stub";
#endif
}

const char *punctim_fabric_logic_backend(void)
{
    return punctim_fabric_logic_name;
}

size_t punctim_fabric_box_seal_bytes(size_t plain_len)
{
    return (size_t)PUNCTIM_FABRIC_BOX_NONCE_BYTES
         + (size_t)PUNCTIM_FABRIC_BOX_MAC_BYTES
         + plain_len;
}

size_t punctim_fabric_session_seal_bytes(size_t plain_len)
{
    return 8u + (size_t)PUNCTIM_FABRIC_AEAD_ABYTES + plain_len;
}

int punctim_fabric_topic_match(const char *pattern, const char *topic)
{
    unsigned char pat[64];
    unsigned char top[64];
    size_t plen, tlen;
    if (!pattern || !topic)
        return 0;
    plen = strlen(pattern);
    tlen = strlen(topic);
    if (plen == 0 || tlen == 0 || plen > 64 || tlen > 64)
        return 0;
    memset(pat, 0, sizeof pat);
    memset(top, 0, sizeof top);
    memcpy(pat, pattern, plen);
    memcpy(top, topic, tlen);
    return exs_lege_titulus(pat, plen, top, tlen) == 1 ? 1 : 0;
}

int punctim_fabric_acl_check(const uint8_t grant[128],
                             const uint8_t issuer[32],
                             const uint8_t subject[32],
                             uint8_t action, uint64_t now,
                             const char *topic)
{
    unsigned char top[64];
    unsigned char iss[32];
    unsigned char sub[32];
    unsigned char g[128];
    size_t tlen;
    if (!grant || !issuer || !subject || !topic)
        return PUNCTIM_ERR_INVALID;
    tlen = strlen(topic);
    if (tlen == 0 || tlen > 64)
        return PUNCTIM_ERR_INVALID;
    memcpy(g, grant, 128);
    memcpy(iss, issuer, 32);
    memcpy(sub, subject, 32);
    memset(top, 0, sizeof top);
    memcpy(top, topic, tlen);
    return (int)exs_concede(g, iss, sub, action, now, top, tlen);
}

int punctim_fabric_envelope_seal_header(uint8_t out[24], uint8_t flags,
                                        uint16_t topic_len, uint32_t payload_len,
                                        uint32_t seq, uint64_t timestamp_ns)
{
    if (!out)
        return PUNCTIM_ERR_INVALID;
    return exs_obsigna_caput(out, flags, topic_len, payload_len, seq, timestamp_ns) == 0
               ? PUNCTIM_OK
               : PUNCTIM_ERR_INVALID;
}

int punctim_fabric_envelope_open_header(const uint8_t in[24])
{
    unsigned char tmp[24];
    if (!in)
        return PUNCTIM_ERR_INVALID;
    memcpy(tmp, in, 24);
    return exs_lege_caput(tmp) == 0 ? PUNCTIM_OK : PUNCTIM_ERR_DECODE;
}

#ifdef PUNCTIM_WITH_SODIUM

static int fabric_ready(void)
{
    return sodium_init() < 0 ? PUNCTIM_ERR_UNSUPPORTED : PUNCTIM_OK;
}

int punctim_fabric_keygen(uint8_t pk[PUNCTIM_FABRIC_SIGN_PK_BYTES],
                          uint8_t sk[PUNCTIM_FABRIC_SIGN_SK_BYTES])
{
    int rc;
    if (!pk || !sk)
        return PUNCTIM_ERR_INVALID;
    rc = fabric_ready();
    if (rc != PUNCTIM_OK)
        return rc;
    crypto_sign_ed25519_keypair(pk, sk);
    return PUNCTIM_OK;
}

int punctim_fabric_sign(const uint8_t *msg, size_t msg_len,
                        const uint8_t sk[PUNCTIM_FABRIC_SIGN_SK_BYTES],
                        uint8_t sig[PUNCTIM_FABRIC_SIGN_BYTES])
{
    int rc;
    if (!sk || !sig || (msg_len > 0 && !msg))
        return PUNCTIM_ERR_INVALID;
    rc = fabric_ready();
    if (rc != PUNCTIM_OK)
        return rc;
    if (crypto_sign_ed25519_detached(sig, NULL, msg, (unsigned long long)msg_len, sk) != 0)
        return PUNCTIM_ERR_INVALID;
    return PUNCTIM_OK;
}

int punctim_fabric_verify(const uint8_t *msg, size_t msg_len,
                          const uint8_t sig[PUNCTIM_FABRIC_SIGN_BYTES],
                          const uint8_t pk[PUNCTIM_FABRIC_SIGN_PK_BYTES])
{
    int rc;
    if (!sig || !pk || (msg_len > 0 && !msg))
        return PUNCTIM_ERR_INVALID;
    rc = fabric_ready();
    if (rc != PUNCTIM_OK)
        return rc;
    if (crypto_sign_ed25519_verify_detached(sig, msg, (unsigned long long)msg_len, pk) != 0)
        return PUNCTIM_ERR_AUTH;
    return PUNCTIM_OK;
}

int punctim_fabric_box_keygen(uint8_t pk[PUNCTIM_FABRIC_BOX_PK_BYTES],
                              uint8_t sk[PUNCTIM_FABRIC_BOX_SK_BYTES])
{
    int rc;
    if (!pk || !sk)
        return PUNCTIM_ERR_INVALID;
    rc = fabric_ready();
    if (rc != PUNCTIM_OK)
        return rc;
    crypto_box_keypair(pk, sk);
    return PUNCTIM_OK;
}

int punctim_fabric_box_seal(const uint8_t *plain, size_t plain_len,
                            const uint8_t recipient_pk[PUNCTIM_FABRIC_BOX_PK_BYTES],
                            const uint8_t sender_sk[PUNCTIM_FABRIC_BOX_SK_BYTES],
                            uint8_t *out, size_t *out_len)
{
    uint8_t nonce[PUNCTIM_FABRIC_BOX_NONCE_BYTES];
    size_t need;
    int rc;
    if (!recipient_pk || !sender_sk || !out || !out_len)
        return PUNCTIM_ERR_INVALID;
    if (plain_len > 0 && !plain)
        return PUNCTIM_ERR_INVALID;
    need = punctim_fabric_box_seal_bytes(plain_len);
    if (*out_len < need)
        return PUNCTIM_ERR_NOMEM;
    rc = fabric_ready();
    if (rc != PUNCTIM_OK)
        return rc;
    randombytes_buf(nonce, sizeof nonce);
    memcpy(out, nonce, sizeof nonce);
    if (crypto_box_easy(out + sizeof nonce, plain, (unsigned long long)plain_len,
                        nonce, recipient_pk, sender_sk) != 0)
        return PUNCTIM_ERR_INVALID;
    *out_len = need;
    return PUNCTIM_OK;
}

int punctim_fabric_box_open(const uint8_t *sealed, size_t sealed_len,
                            const uint8_t sender_pk[PUNCTIM_FABRIC_BOX_PK_BYTES],
                            const uint8_t recipient_sk[PUNCTIM_FABRIC_BOX_SK_BYTES],
                            uint8_t *plain, size_t *plain_len)
{
    size_t box_len, need;
    int rc;
    if (!sealed || !sender_pk || !recipient_sk || !plain_len)
        return PUNCTIM_ERR_INVALID;
    if (sealed_len < (size_t)PUNCTIM_FABRIC_BOX_NONCE_BYTES
                       + (size_t)PUNCTIM_FABRIC_BOX_MAC_BYTES)
        return PUNCTIM_ERR_INVALID;
    box_len = sealed_len - (size_t)PUNCTIM_FABRIC_BOX_NONCE_BYTES;
    need = box_len - (size_t)PUNCTIM_FABRIC_BOX_MAC_BYTES;
    if (need > 0 && !plain)
        return PUNCTIM_ERR_INVALID;
    if (*plain_len < need)
        return PUNCTIM_ERR_NOMEM;
    rc = fabric_ready();
    if (rc != PUNCTIM_OK)
        return rc;
    if (crypto_box_open_easy(plain, sealed + PUNCTIM_FABRIC_BOX_NONCE_BYTES,
                             (unsigned long long)box_len, sealed,
                             sender_pk, recipient_sk) != 0)
        return PUNCTIM_ERR_AUTH;
    *plain_len = need;
    return PUNCTIM_OK;
}

static void hs_transcript_client(uint8_t *out, size_t *out_len,
                                 const punctim_fabric_session_t *s)
{
    static const char tag[] = "PXF1-HS-CLIENT";
    size_t n = 0;
    memcpy(out + n, tag, sizeof tag - 1); n += sizeof tag - 1;
    memcpy(out + n, s->sign_pk, 32); n += 32;
    memcpy(out + n, s->kx_pk, 32); n += 32;
    memcpy(out + n, s->local_nonce, 32); n += 32;
    *out_len = n;
}

static void hs_transcript_server(uint8_t *out, size_t *out_len,
                                 const uint8_t client_sign[32],
                                 const uint8_t server_sign[32],
                                 const uint8_t client_kx[32],
                                 const uint8_t server_kx[32],
                                 const uint8_t client_nonce[32],
                                 const uint8_t server_nonce[32])
{
    static const char tag[] = "PXF1-HS-SERVER";
    size_t n = 0;
    memcpy(out + n, tag, sizeof tag - 1); n += sizeof tag - 1;
    memcpy(out + n, client_sign, 32); n += 32;
    memcpy(out + n, server_sign, 32); n += 32;
    memcpy(out + n, client_kx, 32); n += 32;
    memcpy(out + n, server_kx, 32); n += 32;
    memcpy(out + n, client_nonce, 32); n += 32;
    memcpy(out + n, server_nonce, 32); n += 32;
    *out_len = n;
}

static int hs_derive(punctim_fabric_session_t *s)
{
    int rc;
    if (s->role == PUNCTIM_FABRIC_ROLE_CLIENT)
        rc = crypto_kx_client_session_keys(s->rx, s->tx, s->kx_pk, s->kx_sk, s->peer_kx_pk);
    else
        rc = crypto_kx_server_session_keys(s->rx, s->tx, s->kx_pk, s->kx_sk, s->peer_kx_pk);
    return rc == 0 ? PUNCTIM_OK : PUNCTIM_ERR_AUTH;
}

int punctim_fabric_session_init(punctim_fabric_session_t *s, uint8_t role,
                                const uint8_t sign_pk[32],
                                const uint8_t sign_sk[64])
{
    int rc;
    if (!s || !sign_pk || !sign_sk)
        return PUNCTIM_ERR_INVALID;
    if (role != PUNCTIM_FABRIC_ROLE_CLIENT && role != PUNCTIM_FABRIC_ROLE_SERVER)
        return PUNCTIM_ERR_INVALID;
    rc = fabric_ready();
    if (rc != PUNCTIM_OK)
        return rc;
    memset(s, 0, sizeof *s);
    s->role = role;
    memcpy(s->sign_pk, sign_pk, 32);
    memcpy(s->sign_sk, sign_sk, 64);
    if (crypto_kx_keypair(s->kx_pk, s->kx_sk) != 0)
        return PUNCTIM_ERR_INVALID;
    randombytes_buf(s->local_nonce, 32);
    exs_pone_status(s->status, role);
    return PUNCTIM_OK;
}

int punctim_fabric_hs_hello(punctim_fabric_session_t *s,
                            uint8_t out[PUNCTIM_FABRIC_HS_MSG_BYTES])
{
    uint8_t transcript[128];
    uint8_t sig[64];
    size_t tlen = 0;
    uint8_t genus;
    if (!s || !out)
        return PUNCTIM_ERR_INVALID;
    if (s->role != PUNCTIM_FABRIC_ROLE_CLIENT)
        return PUNCTIM_ERR_INVALID;
    genus = 1;
    hs_transcript_client(transcript, &tlen, s);
    if (punctim_fabric_sign(transcript, tlen, s->sign_sk, sig) != PUNCTIM_OK)
        return PUNCTIM_ERR_INVALID;
    exs_obsigna_nuntium(out, genus, s->role, s->kx_pk, s->sign_pk, s->local_nonce, sig);
    if (exs_ordina_status(s->status, 1, genus) != 1)
        return PUNCTIM_ERR_INVALID;
    return PUNCTIM_OK;
}

int punctim_fabric_hs_accept(punctim_fabric_session_t *s,
                             const uint8_t in[PUNCTIM_FABRIC_HS_MSG_BYTES],
                             uint8_t out_reply[PUNCTIM_FABRIC_HS_MSG_BYTES])
{
    uint8_t transcript[256]; /* PXF1-HS-SERVER || 6*32 = 206 bytes */
    uint8_t sig[64];
    size_t tlen = 0;
    unsigned char msg[168];
    if (!s || !in || !out_reply)
        return PUNCTIM_ERR_INVALID;
    if (s->role != PUNCTIM_FABRIC_ROLE_SERVER)
        return PUNCTIM_ERR_INVALID;
    memcpy(msg, in, 168);
    if (exs_lege_nuntium(msg) != 0)
        return PUNCTIM_ERR_DECODE;
    if (msg[5] != 1 || msg[6] != PUNCTIM_FABRIC_ROLE_CLIENT)
        return PUNCTIM_ERR_DECODE;
    if (exs_ordina_status(s->status, 2, 1) != 1)
        return PUNCTIM_ERR_AUTH;
    memcpy(s->peer_kx_pk, msg + 8, 32);
    memcpy(s->peer_sign_pk, msg + 40, 32);
    memcpy(s->peer_nonce, msg + 72, 32);
    {
        static const char tag[] = "PXF1-HS-CLIENT";
        size_t n = 0;
        memcpy(transcript + n, tag, sizeof tag - 1); n += sizeof tag - 1;
        memcpy(transcript + n, s->peer_sign_pk, 32); n += 32;
        memcpy(transcript + n, s->peer_kx_pk, 32); n += 32;
        memcpy(transcript + n, s->peer_nonce, 32); n += 32;
        tlen = n;
    }
    if (punctim_fabric_verify(transcript, tlen, msg + 104, s->peer_sign_pk) != PUNCTIM_OK) {
        exs_ordina_status(s->status, 4, 0);
        return PUNCTIM_ERR_AUTH;
    }
    hs_transcript_server(transcript, &tlen,
                         s->peer_sign_pk, s->sign_pk,
                         s->peer_kx_pk, s->kx_pk,
                         s->peer_nonce, s->local_nonce);
    if (punctim_fabric_sign(transcript, tlen, s->sign_sk, sig) != PUNCTIM_OK)
        return PUNCTIM_ERR_INVALID;
    exs_obsigna_nuntium(out_reply, 2, s->role, s->kx_pk, s->sign_pk, s->local_nonce, sig);
    if (exs_ordina_status(s->status, 3, 2) != 2)
        return PUNCTIM_ERR_INVALID;
    return hs_derive(s);
}

int punctim_fabric_hs_finish(punctim_fabric_session_t *s,
                             const uint8_t in[PUNCTIM_FABRIC_HS_MSG_BYTES])
{
    uint8_t transcript[256]; /* PXF1-HS-SERVER || 6*32 = 206 bytes */
    size_t tlen = 0;
    unsigned char msg[168];
    if (!s || !in)
        return PUNCTIM_ERR_INVALID;
    if (s->role != PUNCTIM_FABRIC_ROLE_CLIENT)
        return PUNCTIM_ERR_INVALID;
    memcpy(msg, in, 168);
    if (exs_lege_nuntium(msg) != 0)
        return PUNCTIM_ERR_DECODE;
    if (msg[5] != 2 || msg[6] != PUNCTIM_FABRIC_ROLE_SERVER)
        return PUNCTIM_ERR_DECODE;
    memcpy(s->peer_kx_pk, msg + 8, 32);
    memcpy(s->peer_sign_pk, msg + 40, 32);
    memcpy(s->peer_nonce, msg + 72, 32);
    hs_transcript_server(transcript, &tlen,
                         s->sign_pk, s->peer_sign_pk,
                         s->kx_pk, s->peer_kx_pk,
                         s->local_nonce, s->peer_nonce);
    if (punctim_fabric_verify(transcript, tlen, msg + 104, s->peer_sign_pk) != PUNCTIM_OK) {
        exs_ordina_status(s->status, 4, 0);
        return PUNCTIM_ERR_AUTH;
    }
    if (exs_ordina_status(s->status, 3, 2) != 2)
        return PUNCTIM_ERR_AUTH;
    return hs_derive(s);
}

static void aead_npub(uint8_t npub[24], uint64_t counter)
{
    unsigned i;
    memset(npub, 0, 24);
    for (i = 0; i < 8; i++)
        npub[16 + i] = (uint8_t)(counter >> (56 - 8 * i));
}

int punctim_fabric_session_seal(punctim_fabric_session_t *s,
                                const uint8_t *plain, size_t plain_len,
                                uint8_t *out, size_t *out_len)
{
    uint8_t npub[24];
    unsigned long long clen = 0;
    uint64_t counter;
    size_t need;
    if (!s || !out || !out_len || (plain_len > 0 && !plain))
        return PUNCTIM_ERR_INVALID;
    if (exs_cape_status(s->status) != 2)
        return PUNCTIM_ERR_INVALID;
    need = punctim_fabric_session_seal_bytes(plain_len);
    if (*out_len < need)
        return PUNCTIM_ERR_NOMEM;
    counter = exs_tene_numerum(s->status, 0);
    aead_npub(npub, counter);
    {
        unsigned i;
        for (i = 0; i < 8; i++)
            out[i] = npub[16 + i];
    }
    if (crypto_aead_xchacha20poly1305_ietf_encrypt(out + 8, &clen, plain,
            (unsigned long long)plain_len, NULL, 0, NULL, npub, s->tx) != 0)
        return PUNCTIM_ERR_INVALID;
    if (exs_numera_nonce(s->status, 0, 0) != 0)
        return PUNCTIM_ERR_INVALID;
    *out_len = 8u + (size_t)clen;
    return PUNCTIM_OK;
}

int punctim_fabric_session_open(punctim_fabric_session_t *s,
                                const uint8_t *sealed, size_t sealed_len,
                                uint8_t *plain, size_t *plain_len)
{
    uint8_t npub[24];
    unsigned long long mlen = 0;
    uint64_t counter = 0;
    unsigned i;
    if (!s || !sealed || !plain_len)
        return PUNCTIM_ERR_INVALID;
    if (sealed_len < 8u + (size_t)PUNCTIM_FABRIC_AEAD_ABYTES)
        return PUNCTIM_ERR_INVALID;
    if (sealed_len - 8u - PUNCTIM_FABRIC_AEAD_ABYTES > 0 && !plain)
        return PUNCTIM_ERR_INVALID;
    if (*plain_len < sealed_len - 8u - PUNCTIM_FABRIC_AEAD_ABYTES)
        return PUNCTIM_ERR_NOMEM;
    for (i = 0; i < 8; i++)
        counter = (counter << 8) | sealed[i];
    if (exs_numera_nonce(s->status, 1, counter) != 0)
        return PUNCTIM_ERR_AUTH;
    aead_npub(npub, counter);
    if (crypto_aead_xchacha20poly1305_ietf_decrypt(plain, &mlen, NULL,
            sealed + 8, (unsigned long long)(sealed_len - 8),
            NULL, 0, npub, s->rx) != 0)
        return PUNCTIM_ERR_AUTH;
    *plain_len = (size_t)mlen;
    return PUNCTIM_OK;
}

#else /* stubs */

int punctim_fabric_keygen(uint8_t pk[32], uint8_t sk[64])
{ (void)pk; (void)sk; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_sign(const uint8_t *msg, size_t msg_len, const uint8_t sk[64], uint8_t sig[64])
{ (void)msg; (void)msg_len; (void)sk; (void)sig; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_verify(const uint8_t *msg, size_t msg_len, const uint8_t sig[64], const uint8_t pk[32])
{ (void)msg; (void)msg_len; (void)sig; (void)pk; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_box_keygen(uint8_t pk[32], uint8_t sk[32])
{ (void)pk; (void)sk; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_box_seal(const uint8_t *plain, size_t plain_len, const uint8_t rpk[32],
                            const uint8_t ssk[32], uint8_t *out, size_t *out_len)
{ (void)plain; (void)plain_len; (void)rpk; (void)ssk; (void)out; (void)out_len; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_box_open(const uint8_t *sealed, size_t sealed_len, const uint8_t spk[32],
                            const uint8_t rsk[32], uint8_t *plain, size_t *plain_len)
{ (void)sealed; (void)sealed_len; (void)spk; (void)rsk; (void)plain; (void)plain_len; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_session_init(punctim_fabric_session_t *s, uint8_t role,
                                const uint8_t sign_pk[32], const uint8_t sign_sk[64])
{ (void)s; (void)role; (void)sign_pk; (void)sign_sk; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_hs_hello(punctim_fabric_session_t *s, uint8_t out[168])
{ (void)s; (void)out; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_hs_accept(punctim_fabric_session_t *s, const uint8_t in[168], uint8_t out_reply[168])
{ (void)s; (void)in; (void)out_reply; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_hs_finish(punctim_fabric_session_t *s, const uint8_t in[168])
{ (void)s; (void)in; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_session_seal(punctim_fabric_session_t *s, const uint8_t *plain, size_t plain_len,
                                uint8_t *out, size_t *out_len)
{ (void)s; (void)plain; (void)plain_len; (void)out; (void)out_len; return PUNCTIM_ERR_UNSUPPORTED; }
int punctim_fabric_session_open(punctim_fabric_session_t *s, const uint8_t *sealed, size_t sealed_len,
                                uint8_t *plain, size_t *plain_len)
{ (void)s; (void)sealed; (void)sealed_len; (void)plain; (void)plain_len; return PUNCTIM_ERR_UNSUPPORTED; }

#endif
