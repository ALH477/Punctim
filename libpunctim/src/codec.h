/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC. */
#ifndef PUNCTIM_CODEC_H
#define PUNCTIM_CODEC_H

#include <stdint.h>

uint16_t punctim_crc16(const uint8_t *data, unsigned n);
int punctim_codec_decode_raw(const uint8_t in[17], uint8_t *verdict_out);
int punctim_codec_validate_frame(const uint8_t in[17]);

#endif
