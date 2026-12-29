/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC. */
#include "punctim_opus.h"

#include <stdlib.h>
#include <string.h>

#ifdef PUNCTIM_WITH_OPUS
#include <opus/opus.h>
#endif

struct punctim_opus {
    int sample_rate;
    int channels;
#ifdef PUNCTIM_WITH_OPUS
    OpusDecoder *dec;
#endif
};

int punctim_opus_available(void)
{
#ifdef PUNCTIM_WITH_OPUS
    return 1;
#else
    return 0;
#endif
}

punctim_opus_t *punctim_opus_create(int sample_rate, int channels)
{
#ifdef PUNCTIM_WITH_OPUS
    punctim_opus_t *st;
    int err = OPUS_OK;

    if (channels != 1 && channels != 2)
        return NULL;
    if (sample_rate != 8000 && sample_rate != 12000 && sample_rate != 16000
        && sample_rate != 24000 && sample_rate != 48000)
        return NULL;

    st = (punctim_opus_t *)calloc(1, sizeof(*st));
    if (!st)
        return NULL;
    st->sample_rate = sample_rate;
    st->channels = channels;
    st->dec = opus_decoder_create(sample_rate, channels, &err);
    if (!st->dec || err != OPUS_OK) {
        free(st);
        return NULL;
    }
    return st;
#else
    (void)sample_rate;
    (void)channels;
    return NULL;
#endif
}

void punctim_opus_destroy(punctim_opus_t *dec)
{
    if (!dec)
        return;
#ifdef PUNCTIM_WITH_OPUS
    if (dec->dec)
        opus_decoder_destroy(dec->dec);
#endif
    free(dec);
}

int punctim_opus_ingest_packet(punctim_opus_t *dec, punctim_ctx_t *ctx,
                               const char *peer_id, const uint8_t *packet,
                               size_t packet_len, punctim_audio_event_t *event_out,
                               punctim_verdict_t *verdict_out)
{
#ifdef PUNCTIM_WITH_OPUS
    int16_t interleaved[PUNCTIM_OPUS_MAX_FRAME * 2];
    int16_t mono[PUNCTIM_OPUS_MAX_FRAME];
    int nsamples;
    int plc_frame;
    int i;

    if (!dec || !dec->dec || !ctx)
        return PUNCTIM_ERR_INVALID;
    if (packet_len > 0 && !packet)
        return PUNCTIM_ERR_INVALID;
    if (packet_len > 0x7fffffff)
        return PUNCTIM_ERR_INVALID;

    /* PLC needs an exact missing duration that is a multiple of 2.5 ms.
     * 20 ms is the usual voice frame. */
    plc_frame = dec->sample_rate / 50;
    if (!packet || packet_len == 0) {
        nsamples = opus_decode(dec->dec, NULL, 0, interleaved, plc_frame, 0);
    } else {
        nsamples = opus_decode(dec->dec, packet, (opus_int32)packet_len, interleaved,
                               PUNCTIM_OPUS_MAX_FRAME, 0);
    }
    if (nsamples < 0)
        return PUNCTIM_ERR_DECODE;

    if (dec->channels == 1) {
        return punctim_ingest_pcm16(ctx, peer_id, interleaved, (size_t)nsamples, event_out,
                                    verdict_out);
    }
    for (i = 0; i < nsamples; i++) {
        int left = interleaved[i * 2];
        int right = interleaved[i * 2 + 1];
        mono[i] = (int16_t)((left + right) / 2);
    }
    return punctim_ingest_pcm16(ctx, peer_id, mono, (size_t)nsamples, event_out, verdict_out);
#else
    (void)dec;
    (void)ctx;
    (void)peer_id;
    (void)packet;
    (void)packet_len;
    (void)event_out;
    (void)verdict_out;
    return PUNCTIM_ERR_UNSUPPORTED;
#endif
}
