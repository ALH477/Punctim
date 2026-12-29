/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC. */
#include "punctim.h"
#include "punctim_opus.h"

#include <stdio.h>
#include <string.h>

#ifdef PUNCTIM_WITH_OPUS
#include <opus/opus.h>
#endif

static int g_fails;

static void expect(int cond, const char *msg)
{
    if (!cond) {
        fprintf(stderr, "FAIL: %s\n", msg);
        g_fails++;
    }
}

static void test_stub_or_live_create(void)
{
    punctim_opus_t *dec = punctim_opus_create(48000, 1);
    if (punctim_opus_available()) {
        expect(dec != NULL, "create 48k mono");
        punctim_opus_destroy(dec);
        expect(punctim_opus_create(44100, 1) == NULL, "reject 44.1 kHz");
        expect(punctim_opus_create(48000, 3) == NULL, "reject 3 channels");
    } else {
        expect(dec == NULL, "stub create returns NULL");
        expect(punctim_opus_ingest_packet(NULL, NULL, "p", NULL, 0, NULL, NULL)
                   == PUNCTIM_ERR_UNSUPPORTED,
               "stub ingest unsupported");
    }
}

#ifdef PUNCTIM_WITH_OPUS
static void test_roundtrip_voice(void)
{
    OpusEncoder *enc;
    punctim_opus_t *dec;
    punctim_ctx_t *ctx;
    int err = OPUS_OK;
    int16_t pcm[960];
    unsigned char packet[400];
    int nbytes;
    int i;
    punctim_audio_event_t ev;
    punctim_verdict_t v;
    int rc;

    enc = opus_encoder_create(48000, 1, OPUS_APPLICATION_VOIP, &err);
    expect(enc != NULL && err == OPUS_OK, "encoder");
    dec = punctim_opus_create(48000, 1);
    ctx = punctim_ctx_create(PUNCTIM_POLICY_GAME_SERVER);
    expect(dec != NULL && ctx != NULL, "decoder+ctx");

    for (i = 0; i < 960; i++)
        pcm[i] = 2500;
    nbytes = opus_encode(enc, pcm, 960, packet, (opus_int32)sizeof(packet));
    expect(nbytes > 0, "encode voice");

    memset(&ev, 0, sizeof(ev));
    rc = punctim_opus_ingest_packet(dec, ctx, "00aa", packet, (size_t)nbytes, &ev, &v);
    expect(rc == PUNCTIM_OK, "ingest opus voice");
    expect(ev.vad == 1, "decoded voice vad");
    expect(ev.kind == PUNCTIM_AUDIO_VOICE || ev.kind == PUNCTIM_AUDIO_CLIPPING
               || ev.kind == PUNCTIM_AUDIO_MIC_SPAM,
           "decoded voice kind");

    rc = punctim_opus_ingest_packet(dec, ctx, "00aa", NULL, 0, &ev, &v);
    expect(rc == PUNCTIM_OK, "plc ingest");

    rc = punctim_opus_ingest_packet(dec, ctx, "00aa", packet, 1, &ev, &v);
    expect(rc == PUNCTIM_ERR_DECODE || rc == PUNCTIM_OK, "short packet handled");

    punctim_opus_destroy(dec);
    punctim_ctx_destroy(ctx);
    opus_encoder_destroy(enc);
}

static void test_stereo_downmix(void)
{
    OpusEncoder *enc;
    punctim_opus_t *dec;
    punctim_ctx_t *ctx;
    int err = OPUS_OK;
    int16_t pcm[960 * 2];
    unsigned char packet[400];
    int nbytes;
    int i;
    punctim_audio_event_t ev;
    punctim_verdict_t v;

    enc = opus_encoder_create(48000, 2, OPUS_APPLICATION_VOIP, &err);
    expect(enc != NULL && err == OPUS_OK, "stereo encoder");
    dec = punctim_opus_create(48000, 2);
    ctx = punctim_ctx_create(PUNCTIM_POLICY_GAME_SERVER);
    expect(dec != NULL && ctx != NULL, "stereo decoder");
    for (i = 0; i < 960; i++) {
        pcm[i * 2] = 3000;
        pcm[i * 2 + 1] = 3000;
    }
    nbytes = opus_encode(enc, pcm, 960, packet, (opus_int32)sizeof(packet));
    expect(nbytes > 0, "encode stereo");
    expect(punctim_opus_ingest_packet(dec, ctx, "00bb", packet, (size_t)nbytes, &ev, &v)
               == PUNCTIM_OK,
           "ingest stereo");
    expect(ev.vad == 1, "stereo downmix vad");
    punctim_opus_destroy(dec);
    punctim_ctx_destroy(ctx);
    opus_encoder_destroy(enc);
}
#endif

int main(void)
{
    printf("punctim_opus_available=%d\n", punctim_opus_available());
    test_stub_or_live_create();
#ifdef PUNCTIM_WITH_OPUS
    if (punctim_opus_available()) {
        test_roundtrip_voice();
        test_stereo_downmix();
    }
#endif
    if (g_fails) {
        fprintf(stderr, "%d opus checks failed\n", g_fails);
        return 1;
    }
    printf("punctim opus tests: ok\n");
    return 0;
}
