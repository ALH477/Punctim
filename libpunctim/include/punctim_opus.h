/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Optional Opus → PCM16 helper for libpunctim voice taps.
 *
 * Build with PUNCTIM_WITH_OPUS (the Makefile sets this when `pkg-config opus`
 * succeeds). Without libopus every function is a stub: create returns NULL,
 * ingest returns PUNCTIM_ERR_UNSUPPORTED, and default builds stay intact.
 *
 * The helper never opens a socket. Callers feed already-received Opus packets.
 */
#ifndef PUNCTIM_OPUS_H
#define PUNCTIM_OPUS_H

#include "punctim.h"

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define PUNCTIM_OK                 0
#define PUNCTIM_ERR_INVALID       -1
#define PUNCTIM_ERR_UNSUPPORTED   -2
#define PUNCTIM_ERR_DECODE        -3
#define PUNCTIM_ERR_NOMEM         -4

/* 120 ms at 48 kHz — the longest packet libopus will emit. */
#define PUNCTIM_OPUS_MAX_FRAME    5760

typedef struct punctim_opus punctim_opus_t;

/* 1 when this build linked libopus, 0 for the stub. */
int punctim_opus_available(void);

/* sample_rate must be 8000, 12000, 16000, 24000, or 48000.
 * channels must be 1 or 2. Stereo packets are downmixed to mono before ingest.
 * Returns NULL on bad args, OOM, or when built without libopus. */
punctim_opus_t *punctim_opus_create(int sample_rate, int channels);
void punctim_opus_destroy(punctim_opus_t *dec);

/* Decode one Opus packet and feed the PCM16 window into punctim_ingest_pcm16.
 * packet == NULL && packet_len == 0 runs packet-loss concealment for 20 ms.
 * Stereo is averaged to mono. Returns PUNCTIM_OK or a PUNCTIM_ERR_* code. */
int punctim_opus_ingest_packet(punctim_opus_t *dec, punctim_ctx_t *ctx,
                               const char *peer_id, const uint8_t *packet,
                               size_t packet_len, punctim_audio_event_t *event_out,
                               punctim_verdict_t *verdict_out);

#ifdef __cplusplus
}
#endif

#endif /* PUNCTIM_OPUS_H */
