/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC. */
#include "punctim.h"
#include "codec.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PUNCTIM_MAX_PEERS 64
#define PUNCTIM_TEXT_HIST 8

typedef struct {
    int used;
    uint16_t src;
    uint32_t n;
    uint32_t dup;
    uint32_t gap;
    uint32_t burst;
    int last_seq; /* -1 = none */
} punctim_wire_peer_t;

typedef struct {
    int used;
    char id[PUNCTIM_PEER_ID_MAX];
    uint32_t text_n;
    uint32_t voiced;
    char last_text[96];
    uint32_t same_text;
} punctim_chat_peer_t;

struct punctim_ctx {
    punctim_policy_t policy;
    punctim_verdict_cb verdict_cb;
    void *verdict_user;
    punctim_event_cb event_cb;
    void *event_user;
    punctim_wire_peer_t wire[PUNCTIM_MAX_PEERS];
    punctim_chat_peer_t chat[PUNCTIM_MAX_PEERS];
    uint32_t flood_frames;
    uint32_t burst_th;
    uint32_t gap_th;
    uint32_t mic_burst;
    int child_safety;
};

static void copy_id(char dst[PUNCTIM_PEER_ID_MAX], const char *src)
{
    size_t i;
    if (!src)
        src = "";
    for (i = 0; i + 1 < PUNCTIM_PEER_ID_MAX && src[i]; i++)
        dst[i] = src[i];
    dst[i] = '\0';
}

static void fill_verdict(punctim_verdict_t *v, int sev, int cat, int act, int escalate,
                         int child, const char *peer, const char *why)
{
    memset(v, 0, sizeof(*v));
    v->severity = sev;
    v->category = cat;
    v->recommended_action = act;
    v->auto_escalate = escalate;
    v->child_safety = child;
    copy_id(v->peer_id, peer);
    if (why) {
        strncpy(v->rationale, why, PUNCTIM_RATIONALE_MAX - 1);
        v->rationale[PUNCTIM_RATIONALE_MAX - 1] = '\0';
    }
}

static int worse(const punctim_verdict_t *a, const punctim_verdict_t *b)
{
    if (b->category == PUNCTIM_CAT_NONE)
        return 0;
    if (a->category == PUNCTIM_CAT_NONE)
        return 1;
    if (b->child_safety && !a->child_safety)
        return 1;
    return b->severity > a->severity;
}

static void emit_verdict(punctim_ctx_t *ctx, const punctim_verdict_t *v, punctim_verdict_t *best)
{
    if (ctx->verdict_cb)
        ctx->verdict_cb(v, ctx->verdict_user);
    if (best && worse(best, v))
        *best = *v;
}

static int ascii_tolower(int c)
{
    if (c >= 'A' && c <= 'Z')
        return c + 32;
    return c;
}

static int contains_ci(const char *hay, const char *needle)
{
    size_t nlen, i, j;
    if (!hay || !needle || !needle[0])
        return 0;
    nlen = strlen(needle);
    for (i = 0; hay[i]; i++) {
        for (j = 0; j < nlen; j++) {
            if (!hay[i + j])
                return 0;
            if (ascii_tolower((unsigned char)hay[i + j]) != ascii_tolower((unsigned char)needle[j]))
                break;
        }
        if (j == nlen)
            return 1;
    }
    return 0;
}

static int is_digit(int c)
{
    return c >= '0' && c <= '9';
}

static int has_phone(const char *s)
{
    size_t i = 0;
    while (s[i]) {
        size_t j = i;
        int digits = 0;
        int groups[3] = {0, 0, 0};
        int g = 0;
        while (s[j] && (is_digit((unsigned char)s[j]) || s[j] == '-' || s[j] == '.' || s[j] == ' ')) {
            if (is_digit((unsigned char)s[j])) {
                digits++;
                if (g < 3)
                    groups[g]++;
            } else if (digits > 0 && g < 2) {
                g++;
            }
            j++;
        }
        if (digits == 10 && (j == i + 10 || (groups[0] == 3 && groups[1] == 3 && groups[2] == 4)))
            return 1;
        i++;
    }
    return 0;
}

static int has_email(const char *s)
{
    const char *at = strchr(s, '@');
    const char *dot;
    if (!at || at == s)
        return 0;
    dot = strchr(at + 1, '.');
    return dot && dot[1] != '\0';
}

static int has_handle_app(const char *s)
{
    return contains_ci(s, "snapchat") || contains_ci(s, "snap") || contains_ci(s, "discord")
        || contains_ci(s, "telegram") || contains_ci(s, "whatsapp") || contains_ci(s, "kik");
}

static punctim_chat_peer_t *chat_peer(punctim_ctx_t *ctx, const char *id)
{
    int i, free_i = -1;
    char key[PUNCTIM_PEER_ID_MAX];
    copy_id(key, id);
    for (i = 0; i < PUNCTIM_MAX_PEERS; i++) {
        if (ctx->chat[i].used && strcmp(ctx->chat[i].id, key) == 0)
            return &ctx->chat[i];
        if (!ctx->chat[i].used && free_i < 0)
            free_i = i;
    }
    if (free_i < 0)
        free_i = 0;
    memset(&ctx->chat[free_i], 0, sizeof(ctx->chat[free_i]));
    ctx->chat[free_i].used = 1;
    copy_id(ctx->chat[free_i].id, key);
    return &ctx->chat[free_i];
}

static punctim_wire_peer_t *wire_peer(punctim_ctx_t *ctx, uint16_t src)
{
    int i, free_i = -1;
    for (i = 0; i < PUNCTIM_MAX_PEERS; i++) {
        if (ctx->wire[i].used && ctx->wire[i].src == src)
            return &ctx->wire[i];
        if (!ctx->wire[i].used && free_i < 0)
            free_i = i;
    }
    if (free_i < 0)
        free_i = 0;
    memset(&ctx->wire[free_i], 0, sizeof(ctx->wire[free_i]));
    ctx->wire[free_i].used = 1;
    ctx->wire[free_i].src = src;
    ctx->wire[free_i].last_seq = -1;
    return &ctx->wire[free_i];
}

static uint16_t be16(const uint8_t *p)
{
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}

static uint32_t be24(const uint8_t *p)
{
    return ((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | p[2];
}

punctim_ctx_t *punctim_ctx_create(punctim_policy_t policy)
{
    punctim_ctx_t *ctx;
    if (policy != PUNCTIM_POLICY_FAMILY_SAFE && policy != PUNCTIM_POLICY_GAME_SERVER
        && policy != PUNCTIM_POLICY_CHAT_COMMUNITY)
        return NULL;
    ctx = (punctim_ctx_t *)calloc(1, sizeof(*ctx));
    if (!ctx)
        return NULL;
    ctx->policy = policy;
    ctx->burst_th = 8;
    ctx->gap_th = 4;
    ctx->mic_burst = 8;
    if (policy == PUNCTIM_POLICY_FAMILY_SAFE) {
        ctx->flood_frames = 6;
        ctx->child_safety = 1;
    } else if (policy == PUNCTIM_POLICY_GAME_SERVER) {
        ctx->flood_frames = 12;
        ctx->child_safety = 0;
    } else {
        ctx->flood_frames = 10;
        ctx->child_safety = 0;
    }
    return ctx;
}

void punctim_ctx_destroy(punctim_ctx_t *ctx)
{
    free(ctx);
}

punctim_policy_t punctim_ctx_policy(const punctim_ctx_t *ctx)
{
    return ctx ? ctx->policy : PUNCTIM_POLICY_CHAT_COMMUNITY;
}

const char *punctim_codec_backend(void)
{
#ifdef PUNCTIM_HAVE_EXSECUTOR
    return "exsecutor";
#else
    return "c11-fallback";
#endif
}

int punctim_set_verdict_cb(punctim_ctx_t *ctx, punctim_verdict_cb cb, void *user)
{
    if (!ctx)
        return -1;
    ctx->verdict_cb = cb;
    ctx->verdict_user = user;
    return 0;
}

int punctim_set_event_cb(punctim_ctx_t *ctx, punctim_event_cb cb, void *user)
{
    if (!ctx)
        return -1;
    ctx->event_cb = cb;
    ctx->event_user = user;
    return 0;
}

int punctim_frame_encode(uint8_t frame_type, uint16_t seq, uint16_t src, uint16_t dst,
                         const uint8_t payload[4], uint32_t ts_us, uint8_t out[PUNCTIM_FRAME_LEN])
{
    uint16_t crc;
    if (!payload || !out || frame_type > 15u)
        return -1;
    out[0] = 0xD3u;
    out[1] = (uint8_t)((1u << 4) | (frame_type & 0x0Fu));
    out[2] = (uint8_t)(seq >> 8);
    out[3] = (uint8_t)(seq & 0xFFu);
    out[4] = (uint8_t)(src >> 8);
    out[5] = (uint8_t)(src & 0xFFu);
    out[6] = (uint8_t)(dst >> 8);
    out[7] = (uint8_t)(dst & 0xFFu);
    memcpy(out + 8, payload, 4);
    out[12] = (uint8_t)((ts_us >> 16) & 0xFFu);
    out[13] = (uint8_t)((ts_us >> 8) & 0xFFu);
    out[14] = (uint8_t)(ts_us & 0xFFu);
    crc = punctim_crc16(out, 15);
    out[15] = (uint8_t)(crc >> 8);
    out[16] = (uint8_t)(crc & 0xFFu);
    return 0;
}

int punctim_frame_decode(const uint8_t in[PUNCTIM_FRAME_LEN], punctim_frame_t *out)
{
    uint8_t verdict = 4;
    if (!in || !out)
        return -1;
    memset(out, 0, sizeof(*out));
    if (punctim_codec_decode_raw(in, &verdict) != 0) {
        out->verdict = verdict;
        return -1;
    }
    out->verdict = 0;
    out->frame_type = (uint8_t)(in[1] & 0x0Fu);
    out->seq = be16(in + 2);
    out->src = be16(in + 4);
    out->dst = be16(in + 6);
    memcpy(out->payload, in + 8, 4);
    out->ts_us = be24(in + 12);
    return 0;
}

int punctim_superpack_encode(const uint8_t a[PUNCTIM_FRAME_LEN], const uint8_t b[PUNCTIM_FRAME_LEN],
                             uint8_t out[PUNCTIM_SUPER_LEN])
{
    uint16_t crc;
    if (!a || !b || !out)
        return -1;
    if (punctim_codec_validate_frame(a) != 0 || punctim_codec_validate_frame(b) != 0)
        return -1;
    out[0] = 0xD3u;
    out[1] = 0x15u;
    memcpy(out + 2, a + 1, 14);
    memcpy(out + 16, b + 1, 14);
    crc = punctim_crc16(out, 30);
    out[30] = (uint8_t)(crc >> 8);
    out[31] = (uint8_t)(crc & 0xFFu);
    return 0;
}

static int rebuild_inner(const uint8_t *core, uint8_t out[17])
{
    uint16_t crc;
    out[0] = 0xD3u;
    memcpy(out + 1, core, 14);
    crc = punctim_crc16(out, 15);
    out[15] = (uint8_t)(crc >> 8);
    out[16] = (uint8_t)(crc & 0xFFu);
    return punctim_codec_validate_frame(out);
}

int punctim_superpack_decode(const uint8_t in[PUNCTIM_SUPER_LEN],
                             uint8_t a[PUNCTIM_FRAME_LEN], uint8_t b[PUNCTIM_FRAME_LEN])
{
    uint16_t stored;
    if (!in || !a || !b)
        return -1;
    if (in[0] != 0xD3u)
        return -1;
    if ((uint8_t)(in[1] >> 4) != 1u)
        return -1;
    if ((in[1] & 0x0Fu) != 0x05u)
        return -1;
    stored = (uint16_t)(((uint16_t)in[30] << 8) | in[31]);
    if (punctim_crc16(in, 30) != stored)
        return -1;
    if (rebuild_inner(in + 2, a) != 0)
        return -1;
    if (rebuild_inner(in + 16, b) != 0)
        return -1;
    return 0;
}

static void digest_one_frame(punctim_ctx_t *ctx, const uint8_t frame[17], punctim_verdict_t *best)
{
    punctim_frame_t decoded;
    punctim_wire_peer_t *peer;
    punctim_verdict_t v;
    char peer_id[PUNCTIM_PEER_ID_MAX];
    char why[PUNCTIM_RATIONALE_MAX];

    if (punctim_frame_decode(frame, &decoded) != 0) {
        fill_verdict(&v, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_TAMPER, PUNCTIM_ACT_ESCALATE_HUMAN,
                     ctx->child_safety || ctx->policy != PUNCTIM_POLICY_GAME_SERVER, 0, "",
                     "malformed frame");
        emit_verdict(ctx, &v, best);
        return;
    }
    snprintf(peer_id, sizeof(peer_id), "%04x", decoded.src);
    peer = wire_peer(ctx, decoded.src);
    peer->n++;
    if (peer->last_seq >= 0) {
        if ((int)decoded.seq == peer->last_seq) {
            peer->dup++;
            fill_verdict(&v, PUNCTIM_SEV_WARN, PUNCTIM_CAT_REPLAY, PUNCTIM_ACT_RATE_LIMIT, 0, 0,
                         peer_id, "duplicate frame");
            emit_verdict(ctx, &v, best);
        } else if ((int)decoded.seq > peer->last_seq + (int)ctx->gap_th) {
            peer->gap++;
            snprintf(why, sizeof(why), "sequence gap %d->%u", peer->last_seq, decoded.seq);
            fill_verdict(&v, PUNCTIM_SEV_WARN, PUNCTIM_CAT_SEQ_GAP, PUNCTIM_ACT_LOG, 0, 0, peer_id,
                         why);
            emit_verdict(ctx, &v, best);
        }
    }
    peer->last_seq = (int)decoded.seq;
    peer->burst++;
    if (peer->burst >= ctx->burst_th) {
        snprintf(why, sizeof(why), "burst %u", peer->burst);
        fill_verdict(&v, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_FLOOD, PUNCTIM_ACT_RATE_LIMIT,
                     ctx->policy != PUNCTIM_POLICY_GAME_SERVER, 0, peer_id, why);
        emit_verdict(ctx, &v, best);
        peer->burst = 0;
    }
    if (peer->n >= ctx->flood_frames && (peer->n % ctx->flood_frames) == 0) {
        fill_verdict(&v, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_FLOOD, PUNCTIM_ACT_RATE_LIMIT,
                     ctx->policy != PUNCTIM_POLICY_GAME_SERVER, 0, peer_id, "peer frame flood");
        emit_verdict(ctx, &v, best);
    }
}

int punctim_ingest_unit(punctim_ctx_t *ctx, const uint8_t *buf, size_t len, punctim_verdict_t *out)
{
    punctim_verdict_t best;
    uint8_t a[17], b[17];
    if (!ctx || !buf)
        return -1;
    memset(&best, 0, sizeof(best));
    if (len == PUNCTIM_SUPER_LEN && buf[0] == 0xD3u && buf[1] == 0x15u) {
        if (punctim_superpack_decode(buf, a, b) != 0) {
            fill_verdict(&best, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_TAMPER, PUNCTIM_ACT_ESCALATE_HUMAN,
                         1, 0, "", "malformed SuperPack");
            emit_verdict(ctx, &best, NULL);
        } else {
            digest_one_frame(ctx, a, &best);
            digest_one_frame(ctx, b, &best);
        }
    } else if (len == PUNCTIM_FRAME_LEN) {
        digest_one_frame(ctx, buf, &best);
    } else {
        fill_verdict(&best, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_TAMPER, PUNCTIM_ACT_ESCALATE_HUMAN, 1, 0,
                     "", "bad unit length");
        emit_verdict(ctx, &best, NULL);
    }
    if (out)
        *out = best;
    return 0;
}

int punctim_ingest_text(punctim_ctx_t *ctx, const char *peer_id, const char *text,
                        punctim_verdict_t *out)
{
    punctim_verdict_t best, v;
    punctim_chat_peer_t *peer;
    int family;
    if (!ctx)
        return -1;
    memset(&best, 0, sizeof(best));
    if (!text)
        text = "";
    family = ctx->child_safety;
    peer = chat_peer(ctx, peer_id);
    peer->text_n++;

    if (has_phone(text) || has_email(text) || has_handle_app(text)) {
        fill_verdict(&v, family ? PUNCTIM_SEV_HIGH : PUNCTIM_SEV_WARN, PUNCTIM_CAT_PII,
                     family ? PUNCTIM_ACT_ESCALATE_HUMAN : PUNCTIM_ACT_WARN, family, family,
                     peer_id, "possible contact-info or off-platform handle");
        emit_verdict(ctx, &v, &best);
    }
    if (contains_ci(text, "add me on") || contains_ci(text, "dm me") || contains_ci(text, "text me")
        || contains_ci(text, "meet me") || contains_ci(text, "don't tell")
        || contains_ci(text, "do not tell") || contains_ci(text, "keep this secret")
        || contains_ci(text, "our secret") || contains_ci(text, "send pic")
        || contains_ci(text, "send photo")) {
        fill_verdict(&v, family ? PUNCTIM_SEV_CRITICAL : PUNCTIM_SEV_HIGH, PUNCTIM_CAT_OFF_PLATFORM,
                     PUNCTIM_ACT_ESCALATE_HUMAN, 1, family, peer_id, "off-platform lure cue");
        emit_verdict(ctx, &v, &best);
    }
    if (family
        && (contains_ci(text, "how old are you") || contains_ci(text, "are you alone")
            || contains_ci(text, "don't tell your parents")
            || contains_ci(text, "do not tell your parents")
            || contains_ci(text, "delete this chat"))) {
        fill_verdict(&v, PUNCTIM_SEV_CRITICAL, PUNCTIM_CAT_CHILD_SAFETY, PUNCTIM_ACT_ESCALATE_HUMAN,
                     1, 1, peer_id, "child-safety cue");
        emit_verdict(ctx, &v, &best);
    }
    if (contains_ci(text, "kill yourself") || contains_ci(text, "kys")
        || contains_ci(text, "stupid kid") || contains_ci(text, "nobody likes you")) {
        fill_verdict(&v, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_HARASSMENT, PUNCTIM_ACT_MUTE,
                     family || ctx->policy != PUNCTIM_POLICY_GAME_SERVER, 0, peer_id,
                     "harassment cue");
        emit_verdict(ctx, &v, &best);
    }
    if (contains_ci(text, "nsfw") || contains_ci(text, "explicit") || contains_ci(text, "porn")) {
        fill_verdict(&v, family ? PUNCTIM_SEV_HIGH : PUNCTIM_SEV_WARN, PUNCTIM_CAT_EXPLICIT,
                     family ? PUNCTIM_ACT_QUARANTINE : PUNCTIM_ACT_WARN, family, family, peer_id,
                     "explicit-content cue");
        emit_verdict(ctx, &v, &best);
    }
    if (ctx->policy == PUNCTIM_POLICY_CHAT_COMMUNITY
        && (contains_ci(text, "free nitro") || contains_ci(text, "gift card")
            || contains_ci(text, "click this link") || contains_ci(text, "verify your account"))) {
        fill_verdict(&v, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_SCAM, PUNCTIM_ACT_WARN, 1, 0, peer_id,
                     "scam or link-flood cue");
        emit_verdict(ctx, &v, &best);
    }
    if (ctx->policy == PUNCTIM_POLICY_CHAT_COMMUNITY
        && (contains_ci(text, "i am the admin") || contains_ci(text, "official support")
            || contains_ci(text, "moderator here"))) {
        fill_verdict(&v, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_IMPERSONATION, PUNCTIM_ACT_ESCALATE_HUMAN, 1,
                     0, peer_id, "impersonation cue");
        emit_verdict(ctx, &v, &best);
    }
    if (peer->last_text[0] && strncmp(peer->last_text, text, sizeof(peer->last_text) - 1) == 0)
        peer->same_text++;
    else
        peer->same_text = 1;
    strncpy(peer->last_text, text, sizeof(peer->last_text) - 1);
    peer->last_text[sizeof(peer->last_text) - 1] = '\0';
    if (peer->text_n >= ctx->flood_frames || peer->same_text >= 4) {
        fill_verdict(&v, PUNCTIM_SEV_HIGH,
                     ctx->policy == PUNCTIM_POLICY_CHAT_COMMUNITY ? PUNCTIM_CAT_SPAM
                                                                  : PUNCTIM_CAT_FLOOD,
                     PUNCTIM_ACT_RATE_LIMIT, family, 0, peer_id, "chat flood or repeated spam");
        emit_verdict(ctx, &v, &best);
    }
    if (best.category != PUNCTIM_CAT_NONE && (best.auto_escalate || best.child_safety))
        best.auto_escalate = 1;
    if (family && (best.severity == PUNCTIM_SEV_HIGH || best.severity == PUNCTIM_SEV_CRITICAL))
        best.auto_escalate = 1;
    if (out)
        *out = best;
    return 0;
}

int punctim_ingest_pcm16(punctim_ctx_t *ctx, const char *peer_id, const int16_t *samples,
                         size_t nsamples, punctim_audio_event_t *event_out,
                         punctim_verdict_t *verdict_out)
{
    punctim_audio_event_t ev;
    punctim_verdict_t v, best;
    punctim_chat_peer_t *peer;
    double acc = 0.0;
    size_t i, clips = 0;
    float rms, clip;
    int vad;

    if (!ctx)
        return -1;
    memset(&ev, 0, sizeof(ev));
    memset(&best, 0, sizeof(best));
    copy_id(ev.peer_id, peer_id);
    if (!samples || nsamples == 0) {
        ev.kind = PUNCTIM_AUDIO_SILENCE;
        if (event_out)
            *event_out = ev;
        if (verdict_out)
            *verdict_out = best;
        return 0;
    }
    for (i = 0; i < nsamples; i++) {
        int s = samples[i];
        acc += (double)s * (double)s;
        if (s < 0)
            s = -s;
        if (s >= 32000)
            clips++;
    }
    rms = (float)sqrt(acc / (double)nsamples);
    clip = (float)clips / (float)nsamples;
    vad = rms >= 400.0f;
    ev.rms = rms;
    ev.clip_ratio = clip;
    ev.vad = vad;
    ev.kind = vad ? PUNCTIM_AUDIO_VOICE : PUNCTIM_AUDIO_SILENCE;
    peer = chat_peer(ctx, peer_id);
    if (clip >= 0.25f) {
        ev.kind = PUNCTIM_AUDIO_CLIPPING;
        fill_verdict(&v, PUNCTIM_SEV_WARN, PUNCTIM_CAT_AUDIO_FLOOD, PUNCTIM_ACT_WARN, 0, 0, peer_id,
                     "sustained clipping");
        emit_verdict(ctx, &v, &best);
    }
    if (vad)
        peer->voiced++;
    else
        peer->voiced = 0;
    if (peer->voiced >= ctx->mic_burst) {
        ev.kind = PUNCTIM_AUDIO_MIC_SPAM;
        fill_verdict(&v, PUNCTIM_SEV_HIGH, PUNCTIM_CAT_AUDIO_FLOOD, PUNCTIM_ACT_MUTE,
                     ctx->child_safety, 0, peer_id, "mic-spam / audio flood");
        emit_verdict(ctx, &v, &best);
        peer->voiced = 0;
    }
    if (ctx->event_cb)
        ctx->event_cb(&ev, ctx->event_user);
    if (event_out)
        *event_out = ev;
    if (verdict_out)
        *verdict_out = best;
    return 0;
}
