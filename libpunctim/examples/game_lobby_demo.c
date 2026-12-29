/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Multiplayer lobby demo: feed DeModFrames, SuperPacks, text chat, and
 * post-decoder PCM16 windows into libpunctim.
 */
#include "punctim.h"

#include <stdio.h>
#include <string.h>

static void on_verdict(const punctim_verdict_t *v, void *user)
{
    (void)user;
    printf("verdict peer=%s sev=%d cat=%d act=%d escalate=%d %s\n", v->peer_id, v->severity,
           v->category, v->recommended_action, v->auto_escalate, v->rationale);
}

static void on_event(const punctim_audio_event_t *e, void *user)
{
    (void)user;
    printf("audio peer=%s kind=%d vad=%d rms=%.1f clip=%.3f\n", e->peer_id, e->kind, e->vad,
           e->rms, e->clip_ratio);
}

int main(void)
{
    punctim_ctx_t *ctx = punctim_ctx_create(PUNCTIM_POLICY_FAMILY_SAFE);
    uint8_t a[17], b[17], pack[32];
    uint8_t pa[4] = {'l', 'o', 'b', 'b'};
    uint8_t pb[4] = {'y', '0', '0', '1'};
    punctim_verdict_t verdict;
    punctim_audio_event_t event;
    int16_t pcm[160];
    int i;

    if (!ctx) {
        fprintf(stderr, "failed to create context\n");
        return 1;
    }
    punctim_set_verdict_cb(ctx, on_verdict, NULL);
    punctim_set_event_cb(ctx, on_event, NULL);
    printf("libpunctim lobby demo (codec=%s)\n", punctim_codec_backend());

    punctim_frame_encode(0, 1, 0x00a1, 0xFFFF, pa, 100, a);
    punctim_frame_encode(0, 2, 0x00a1, 0xFFFF, pb, 200, b);
    punctim_ingest_unit(ctx, a, 17, &verdict);
    punctim_superpack_encode(a, b, pack);
    punctim_ingest_unit(ctx, pack, 32, &verdict);

    punctim_ingest_text(ctx, "00a1", "hello lobby", &verdict);
    punctim_ingest_text(ctx, "00b2", "how old are you? add me on snapchat", &verdict);

    memset(pcm, 0, sizeof(pcm));
    punctim_ingest_pcm16(ctx, "00a1", pcm, 160, &event, &verdict);
    for (i = 0; i < 160; i++)
        pcm[i] = 2500;
    for (i = 0; i < 8; i++)
        punctim_ingest_pcm16(ctx, "00b2", pcm, 160, &event, &verdict);

    punctim_ctx_destroy(ctx);
    return 0;
}
