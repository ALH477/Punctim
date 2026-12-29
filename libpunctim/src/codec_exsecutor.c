/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Host wrapper around the certified Exsecutor codec emitted by
 * `exsc --emitte c`. Decode uses `exs_lege`; CRC stays local so SuperPack
 * packing can rebuild inner frames without depending on private symbols.
 */
#include "codec.h"

#include <stdint.h>

/* Face of the emitted unit. Integers are carried as uint64_t. */
uint64_t exs_lege(unsigned char *w);

uint16_t punctim_crc16(const uint8_t *data, unsigned n)
{
    uint16_t crc = 0xFFFFu;
    unsigned i;
    int b;
    for (i = 0; i < n; i++) {
        crc ^= (uint16_t)((uint16_t)data[i] << 8);
        for (b = 0; b < 8; b++) {
            if (crc & 0x8000u)
                crc = (uint16_t)(((uint16_t)(crc << 1)) ^ 0x1021u);
            else
                crc = (uint16_t)(crc << 1);
        }
    }
    return crc;
}

int punctim_codec_decode_raw(const uint8_t in[17], uint8_t *verdict_out)
{
    unsigned char tmp[17];
    unsigned i;
    uint64_t v;
    for (i = 0; i < 17; i++)
        tmp[i] = in[i];
    v = exs_lege(tmp);
    if (v > 3u)
        v = 3u;
    if (verdict_out)
        *verdict_out = (uint8_t)v;
    return v == 0 ? 0 : -1;
}

int punctim_codec_validate_frame(const uint8_t in[17])
{
    return punctim_codec_decode_raw(in, 0);
}
