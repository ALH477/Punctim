/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC. */
#include "punctim.h"

#include <stdio.h>
#include <string.h>

static int g_fails;
static int g_verdicts;
static int g_events;
static punctim_verdict_t g_last_verdict;
static punctim_audio_event_t g_last_event;

static void on_verdict(const punctim_verdict_t *v, void *user)
{
    (void)user;
    g_verdicts++;
    g_last_verdict = *v;
}

static void on_event(const punctim_audio_event_t *e, void *user)
{
    (void)user;
    g_events++;
    g_last_event = *e;
}

static void expect(int cond, const char *msg)
{
    if (!cond) {
        fprintf(stderr, "FAIL: %s\n", msg);
        g_fails++;
    }
}

static void test_frame_roundtrip(void)
{
    uint8_t frame[17], again[17];
    uint8_t payload[4] = {0xde, 0xad, 0xbe, 0xef};
    punctim_frame_t decoded;
    expect(punctim_frame_encode(3, 0x1234, 1, 0xFFFF, payload, 0xABC, frame) == 0, "encode");
    expect(punctim_frame_decode(frame, &decoded) == 0, "decode");
    expect(decoded.seq == 0x1234 && decoded.src == 1 && decoded.dst == 0xFFFF, "fields");
    expect(decoded.frame_type == 3 && decoded.ts_us == 0xABC, "type/ts");
    expect(memcmp(decoded.payload, payload, 4) == 0, "payload");
    expect(punctim_frame_encode(decoded.frame_type, decoded.seq, decoded.src, decoded.dst,
                                decoded.payload, decoded.ts_us, again)
               == 0,
           "re-encode");
    expect(memcmp(frame, again, 17) == 0, "round-trip bytes");
    frame[16] ^= 0x01;
    expect(punctim_frame_decode(frame, &decoded) != 0, "crc reject");
}

static void test_superpack_roundtrip(void)
{
    uint8_t a[17], b[17], pack[32], a2[17], b2[17];
    uint8_t pa[4] = {1, 2, 3, 4};
    uint8_t pb[4] = {5, 6, 7, 8};
    punctim_frame_encode(0, 1, 7, 9, pa, 10, a);
    punctim_frame_encode(1, 2, 7, 9, pb, 11, b);
    expect(punctim_superpack_encode(a, b, pack) == 0, "super encode");
    expect(pack[0] == 0xD3 && pack[1] == 0x15, "super tag");
    expect(punctim_superpack_decode(pack, a2, b2) == 0, "super decode");
    expect(memcmp(a, a2, 17) == 0 && memcmp(b, b2, 17) == 0, "super round-trip");
    pack[31] ^= 0x01;
    expect(punctim_superpack_decode(pack, a2, b2) != 0, "super crc reject");
}

static void test_digest_anomalies(void)
{
    punctim_ctx_t *ctx = punctim_ctx_create(PUNCTIM_POLICY_GAME_SERVER);
    uint8_t frame[17];
    uint8_t payload[4] = {0, 0, 0, 0};
    punctim_verdict_t v;
    int i;
    expect(ctx != NULL, "ctx");
    g_verdicts = 0;
    punctim_set_verdict_cb(ctx, on_verdict, NULL);

    punctim_frame_encode(0, 1, 0x11, 1, payload, 0, frame);
    punctim_ingest_unit(ctx, frame, 17, &v);
    punctim_ingest_unit(ctx, frame, 17, &v);
    expect(v.category == PUNCTIM_CAT_REPLAY, "duplicate");

    punctim_frame_encode(0, 20, 0x11, 1, payload, 0, frame);
    punctim_ingest_unit(ctx, frame, 17, &v);
    expect(v.category == PUNCTIM_CAT_SEQ_GAP, "seq gap");

    for (i = 21; i < 21 + 8; i++) {
        punctim_frame_encode(0, (uint16_t)i, 0x22, 1, payload, 0, frame);
        punctim_ingest_unit(ctx, frame, 17, &v);
    }
    expect(v.category == PUNCTIM_CAT_FLOOD, "burst/flood");

    frame[0] = 0;
    punctim_ingest_unit(ctx, frame, 17, &v);
    expect(v.category == PUNCTIM_CAT_TAMPER, "malformed");
    expect(g_verdicts > 0, "digest callbacks");
    punctim_ctx_destroy(ctx);
}

static void test_family_safe_text(void)
{
    punctim_ctx_t *ctx = punctim_ctx_create(PUNCTIM_POLICY_FAMILY_SAFE);
    punctim_verdict_t v;
    g_verdicts = 0;
    punctim_set_verdict_cb(ctx, on_verdict, NULL);
    punctim_ingest_text(ctx, "00a1", "how old are you? add me on snapchat", &v);
    expect(v.child_safety == 1, "child_safety flag");
    expect(v.auto_escalate == 1, "auto escalate");
    expect(v.severity >= PUNCTIM_SEV_HIGH, "high/critical");
    expect(g_verdicts > 0, "text callbacks");
    punctim_ctx_destroy(ctx);
}

static void test_pcm(void)
{
    punctim_ctx_t *ctx = punctim_ctx_create(PUNCTIM_POLICY_GAME_SERVER);
    int16_t silence[160];
    int16_t voice[160];
    int16_t clipped[160];
    punctim_audio_event_t ev;
    punctim_verdict_t v;
    int i;
    memset(silence, 0, sizeof(silence));
    for (i = 0; i < 160; i++) {
        voice[i] = 2000;
        clipped[i] = 32767;
    }
    g_events = 0;
    punctim_set_event_cb(ctx, on_event, NULL);
    punctim_set_verdict_cb(ctx, on_verdict, NULL);

    punctim_ingest_pcm16(ctx, "0003", silence, 160, &ev, &v);
    expect(ev.vad == 0 && ev.kind == PUNCTIM_AUDIO_SILENCE, "vad silence");

    punctim_ingest_pcm16(ctx, "0003", voice, 160, &ev, &v);
    expect(ev.vad == 1, "vad voice");

    punctim_ingest_pcm16(ctx, "0003", clipped, 160, &ev, &v);
    expect(ev.kind == PUNCTIM_AUDIO_CLIPPING || ev.kind == PUNCTIM_AUDIO_MIC_SPAM, "clipping");
    expect(v.category == PUNCTIM_CAT_AUDIO_FLOOD, "clip verdict");

    for (i = 0; i < 8; i++)
        punctim_ingest_pcm16(ctx, "0004", voice, 160, &ev, &v);
    expect(ev.kind == PUNCTIM_AUDIO_MIC_SPAM, "mic spam");
    expect(v.recommended_action == PUNCTIM_ACT_MUTE, "mute spam");
    expect(g_events > 0, "audio callbacks");
    punctim_ctx_destroy(ctx);
}

int main(void)
{
    printf("codec backend: %s\n", punctim_codec_backend());
    test_frame_roundtrip();
    test_superpack_roundtrip();
    test_digest_anomalies();
    test_family_safe_text();
    test_pcm();
    if (g_fails) {
        fprintf(stderr, "%d checks failed\n", g_fails);
        return 1;
    }
    printf("libpunctim tests: ok\n");
    return 0;
}
