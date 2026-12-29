/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * C11 DeModFrame codec used when `exsc --emitte c` is unavailable.
 * Layout matches Documentation/WIRE_QUANTUM_SPEC.md and the certified
 * Exsecutor codec: sync 0xD3, version nibble 1, CRC-16/CCITT-FALSE.
 */
#include "codec.h"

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
    uint8_t v = 0;
    uint16_t stored;
    if (in[0] != 0xD3u)
        v = 1;
    else if ((uint8_t)(in[1] >> 4) != 1u)
        v = 2;
    else {
        stored = (uint16_t)(((uint16_t)in[15] << 8) | in[16]);
        if (punctim_crc16(in, 15) != stored)
            v = 3;
    }
    if (verdict_out)
        *verdict_out = v;
    return v == 0 ? 0 : -1;
}

int punctim_codec_validate_frame(const uint8_t in[17])
{
    return punctim_codec_decode_raw(in, 0);
}
