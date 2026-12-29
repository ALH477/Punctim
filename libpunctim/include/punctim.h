/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * libpunctim — C11 game text-chat, voice-tap, and moderation core.
 *
 * Game engines feed 17-byte DeModFrames, 32-byte SuperPacks, chat text,
 * and post-decoder PCM16 windows. The library returns structured verdicts
 * and never opens a socket or spends LLM tokens.
 */
#ifndef PUNCTIM_H
#define PUNCTIM_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define PUNCTIM_FRAME_LEN     17
#define PUNCTIM_SUPER_LEN     32
#define PUNCTIM_PEER_ID_MAX   64
#define PUNCTIM_RATIONALE_MAX 192

typedef enum {
    PUNCTIM_POLICY_FAMILY_SAFE = 0,
    PUNCTIM_POLICY_GAME_SERVER = 1,
    PUNCTIM_POLICY_CHAT_COMMUNITY = 2
} punctim_policy_t;

typedef enum {
    PUNCTIM_SEV_INFO = 0,
    PUNCTIM_SEV_WARN = 1,
    PUNCTIM_SEV_HIGH = 2,
    PUNCTIM_SEV_CRITICAL = 3
} punctim_severity_t;

typedef enum {
    PUNCTIM_CAT_NONE = 0,
    PUNCTIM_CAT_PII = 1,
    PUNCTIM_CAT_OFF_PLATFORM = 2,
    PUNCTIM_CAT_CHILD_SAFETY = 3,
    PUNCTIM_CAT_HARASSMENT = 4,
    PUNCTIM_CAT_EXPLICIT = 5,
    PUNCTIM_CAT_SCAM = 6,
    PUNCTIM_CAT_IMPERSONATION = 7,
    PUNCTIM_CAT_FLOOD = 8,
    PUNCTIM_CAT_REPLAY = 9,
    PUNCTIM_CAT_SEQ_GAP = 10,
    PUNCTIM_CAT_TAMPER = 11,
    PUNCTIM_CAT_AUDIO_FLOOD = 12,
    PUNCTIM_CAT_SPAM = 13
} punctim_category_t;

typedef enum {
    PUNCTIM_ACT_ALLOW = 0,
    PUNCTIM_ACT_LOG = 1,
    PUNCTIM_ACT_WARN = 2,
    PUNCTIM_ACT_RATE_LIMIT = 3,
    PUNCTIM_ACT_MUTE = 4,
    PUNCTIM_ACT_KICK = 5,
    PUNCTIM_ACT_QUARANTINE = 6,
    PUNCTIM_ACT_ESCALATE_HUMAN = 7
} punctim_action_t;

typedef enum {
    PUNCTIM_AUDIO_SILENCE = 0,
    PUNCTIM_AUDIO_VOICE = 1,
    PUNCTIM_AUDIO_CLIPPING = 2,
    PUNCTIM_AUDIO_MIC_SPAM = 3
} punctim_audio_kind_t;

typedef struct {
    int32_t severity;
    int32_t category;
    int32_t recommended_action;
    int32_t auto_escalate;
    int32_t child_safety;
    char peer_id[PUNCTIM_PEER_ID_MAX];
    char rationale[PUNCTIM_RATIONALE_MAX];
} punctim_verdict_t;

typedef struct {
    int32_t kind;
    int32_t vad;
    float rms;
    float clip_ratio;
    char peer_id[PUNCTIM_PEER_ID_MAX];
} punctim_audio_event_t;

typedef struct {
    uint8_t verdict; /* 0 ok, 1 sync, 2 version, 3 crc, 4 length */
    uint8_t frame_type;
    uint16_t seq;
    uint16_t src;
    uint16_t dst;
    uint32_t ts_us;
    uint8_t payload[4];
} punctim_frame_t;

typedef struct punctim_ctx punctim_ctx_t;

typedef void (*punctim_verdict_cb)(const punctim_verdict_t *verdict, void *user);
typedef void (*punctim_event_cb)(const punctim_audio_event_t *event, void *user);

punctim_ctx_t *punctim_ctx_create(punctim_policy_t policy);
void punctim_ctx_destroy(punctim_ctx_t *ctx);
punctim_policy_t punctim_ctx_policy(const punctim_ctx_t *ctx);
const char *punctim_codec_backend(void);

int punctim_set_verdict_cb(punctim_ctx_t *ctx, punctim_verdict_cb cb, void *user);
int punctim_set_event_cb(punctim_ctx_t *ctx, punctim_event_cb cb, void *user);

int punctim_frame_encode(uint8_t frame_type, uint16_t seq, uint16_t src, uint16_t dst,
                         const uint8_t payload[4], uint32_t ts_us, uint8_t out[PUNCTIM_FRAME_LEN]);
int punctim_frame_decode(const uint8_t in[PUNCTIM_FRAME_LEN], punctim_frame_t *out);
int punctim_superpack_encode(const uint8_t a[PUNCTIM_FRAME_LEN], const uint8_t b[PUNCTIM_FRAME_LEN],
                             uint8_t out[PUNCTIM_SUPER_LEN]);
int punctim_superpack_decode(const uint8_t in[PUNCTIM_SUPER_LEN],
                             uint8_t a[PUNCTIM_FRAME_LEN], uint8_t b[PUNCTIM_FRAME_LEN]);

/* Ingest one 17-byte frame or 32-byte SuperPack. Writes the highest-severity
 * digest verdict into *out when out is non-NULL. Returns 0 on success. */
int punctim_ingest_unit(punctim_ctx_t *ctx, const uint8_t *buf, size_t len, punctim_verdict_t *out);

int punctim_ingest_text(punctim_ctx_t *ctx, const char *peer_id, const char *text,
                        punctim_verdict_t *out);

int punctim_ingest_pcm16(punctim_ctx_t *ctx, const char *peer_id,
                         const int16_t *samples, size_t nsamples,
                         punctim_audio_event_t *event_out, punctim_verdict_t *verdict_out);

#ifdef __cplusplus
}
#endif

#endif /* PUNCTIM_H */
