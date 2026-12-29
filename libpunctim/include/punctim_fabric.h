/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Outer Event Fabric: commodity libsodium identity, envelopes, topic
 * ACLs, and a textbook mutual-authentication handshake.
 *
 * Protocol matching, ACL verdicts, envelope framing, handshake state,
 * and monotonic nonce counters live in the Exsecutor unit
 * (`exsecutor/fabric/`) or its C11 fallback. This header's C file is
 * only the off-the-shelf crypto shim. Nothing here touches the 17-byte
 * DeModFrame or implements a DeMoD Secure Protocol mechanism.
 *
 * Build with PUNCTIM_WITH_SODIUM (`pkg-config libsodium`). Without
 * libsodium every crypto function returns PUNCTIM_ERR_UNSUPPORTED.
 */
#ifndef PUNCTIM_FABRIC_H
#define PUNCTIM_FABRIC_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#ifndef PUNCTIM_OK
#define PUNCTIM_OK                 0
#endif
#ifndef PUNCTIM_ERR_INVALID
#define PUNCTIM_ERR_INVALID       -1
#endif
#ifndef PUNCTIM_ERR_UNSUPPORTED
#define PUNCTIM_ERR_UNSUPPORTED   -2
#endif
#ifndef PUNCTIM_ERR_DECODE
#define PUNCTIM_ERR_DECODE        -3
#endif
#ifndef PUNCTIM_ERR_NOMEM
#define PUNCTIM_ERR_NOMEM         -4
#endif
#ifndef PUNCTIM_ERR_AUTH
#define PUNCTIM_ERR_AUTH          -5
#endif

#define PUNCTIM_FABRIC_SIGN_PK_BYTES     32
#define PUNCTIM_FABRIC_SIGN_SK_BYTES     64
#define PUNCTIM_FABRIC_SIGN_BYTES        64
#define PUNCTIM_FABRIC_BOX_PK_BYTES      32
#define PUNCTIM_FABRIC_BOX_SK_BYTES      32
#define PUNCTIM_FABRIC_BOX_NONCE_BYTES   24
#define PUNCTIM_FABRIC_BOX_MAC_BYTES     16
#define PUNCTIM_FABRIC_KX_PK_BYTES       32
#define PUNCTIM_FABRIC_KX_SK_BYTES       32
#define PUNCTIM_FABRIC_SESSION_KEY_BYTES 32
#define PUNCTIM_FABRIC_HS_NONCE_BYTES    32
#define PUNCTIM_FABRIC_HS_MSG_BYTES      168
#define PUNCTIM_FABRIC_STATUS_BYTES      24
#define PUNCTIM_FABRIC_AEAD_NPUB_BYTES   24
#define PUNCTIM_FABRIC_AEAD_ABYTES       16

#define PUNCTIM_FABRIC_ROLE_CLIENT 0
#define PUNCTIM_FABRIC_ROLE_SERVER 1
#define PUNCTIM_FABRIC_HS_INIT 0
#define PUNCTIM_FABRIC_HS_HELLO_SENT 1
#define PUNCTIM_FABRIC_HS_ESTABLISHED 2
#define PUNCTIM_FABRIC_HS_FAILED 3

#define PUNCTIM_FABRIC_ACT_PUBLISH   1
#define PUNCTIM_FABRIC_ACT_SUBSCRIBE 2
#define PUNCTIM_FABRIC_ACT_MODERATE  4

int punctim_fabric_available(void);
const char *punctim_fabric_backend(void);
const char *punctim_fabric_logic_backend(void);

int punctim_fabric_keygen(uint8_t pk[PUNCTIM_FABRIC_SIGN_PK_BYTES],
                          uint8_t sk[PUNCTIM_FABRIC_SIGN_SK_BYTES]);
int punctim_fabric_sign(const uint8_t *msg, size_t msg_len,
                        const uint8_t sk[PUNCTIM_FABRIC_SIGN_SK_BYTES],
                        uint8_t sig[PUNCTIM_FABRIC_SIGN_BYTES]);
int punctim_fabric_verify(const uint8_t *msg, size_t msg_len,
                          const uint8_t sig[PUNCTIM_FABRIC_SIGN_BYTES],
                          const uint8_t pk[PUNCTIM_FABRIC_SIGN_PK_BYTES]);

int punctim_fabric_box_keygen(uint8_t pk[PUNCTIM_FABRIC_BOX_PK_BYTES],
                              uint8_t sk[PUNCTIM_FABRIC_BOX_SK_BYTES]);
size_t punctim_fabric_box_seal_bytes(size_t plain_len);
int punctim_fabric_box_seal(const uint8_t *plain, size_t plain_len,
                            const uint8_t recipient_pk[PUNCTIM_FABRIC_BOX_PK_BYTES],
                            const uint8_t sender_sk[PUNCTIM_FABRIC_BOX_SK_BYTES],
                            uint8_t *out, size_t *out_len);
int punctim_fabric_box_open(const uint8_t *sealed, size_t sealed_len,
                            const uint8_t sender_pk[PUNCTIM_FABRIC_BOX_PK_BYTES],
                            const uint8_t recipient_sk[PUNCTIM_FABRIC_BOX_SK_BYTES],
                            uint8_t *plain, size_t *plain_len);

int punctim_fabric_topic_match(const char *pattern, const char *topic);

/* Packed 128-byte grant; see exsecutor/fabric/concede.exsc. */
int punctim_fabric_acl_check(const uint8_t grant[128],
                             const uint8_t issuer[32],
                             const uint8_t subject[32],
                             uint8_t action, uint64_t now,
                             const char *topic);

int punctim_fabric_envelope_seal_header(uint8_t out[24], uint8_t flags,
                                        uint16_t topic_len, uint32_t payload_len,
                                        uint32_t seq, uint64_t timestamp_ns);
int punctim_fabric_envelope_open_header(const uint8_t in[24]);

typedef struct {
    uint8_t status[PUNCTIM_FABRIC_STATUS_BYTES];
    uint8_t role;
    uint8_t sign_pk[PUNCTIM_FABRIC_SIGN_PK_BYTES];
    uint8_t sign_sk[PUNCTIM_FABRIC_SIGN_SK_BYTES];
    uint8_t kx_pk[PUNCTIM_FABRIC_KX_PK_BYTES];
    uint8_t kx_sk[PUNCTIM_FABRIC_KX_SK_BYTES];
    uint8_t local_nonce[PUNCTIM_FABRIC_HS_NONCE_BYTES];
    uint8_t peer_sign_pk[PUNCTIM_FABRIC_SIGN_PK_BYTES];
    uint8_t peer_kx_pk[PUNCTIM_FABRIC_KX_PK_BYTES];
    uint8_t peer_nonce[PUNCTIM_FABRIC_HS_NONCE_BYTES];
    uint8_t rx[PUNCTIM_FABRIC_SESSION_KEY_BYTES];
    uint8_t tx[PUNCTIM_FABRIC_SESSION_KEY_BYTES];
} punctim_fabric_session_t;

int punctim_fabric_session_init(punctim_fabric_session_t *s, uint8_t role,
                                const uint8_t sign_pk[32],
                                const uint8_t sign_sk[64]);
int punctim_fabric_hs_hello(punctim_fabric_session_t *s,
                            uint8_t out[PUNCTIM_FABRIC_HS_MSG_BYTES]);
int punctim_fabric_hs_accept(punctim_fabric_session_t *s,
                             const uint8_t in[PUNCTIM_FABRIC_HS_MSG_BYTES],
                             uint8_t out_reply[PUNCTIM_FABRIC_HS_MSG_BYTES]);
int punctim_fabric_hs_finish(punctim_fabric_session_t *s,
                             const uint8_t in[PUNCTIM_FABRIC_HS_MSG_BYTES]);

size_t punctim_fabric_session_seal_bytes(size_t plain_len);
int punctim_fabric_session_seal(punctim_fabric_session_t *s,
                                const uint8_t *plain, size_t plain_len,
                                uint8_t *out, size_t *out_len);
int punctim_fabric_session_open(punctim_fabric_session_t *s,
                                const uint8_t *sealed, size_t sealed_len,
                                uint8_t *plain, size_t *plain_len);

#ifdef __cplusplus
}
#endif

#endif /* PUNCTIM_FABRIC_H */
