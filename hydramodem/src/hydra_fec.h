/* hydra_fec.h -- optional legacy forward error correction.
 *
 * This file implements the optional legacy `--rep3` mode: repetition-3 with
 * hard-decision majority vote. It is small and gives real coding gain against
 * random (AWGN-like) bit errors, but is not bandwidth efficient (3x expansion)
 * and does nothing for burst errors. The default profiles use convolutional
 * FEC with soft-decision Viterbi decoding and a block interleaver, implemented
 * in hydra_conv.c / hydra_interleave.c.
 *
 * Bits are represented as one uint8_t per bit, value 0 or 1, MSB-first.
 */
#ifndef HYDRA_FEC_H
#define HYDRA_FEC_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* encode: out must hold 3*n bits. Returns number of output bits (3*n). */
size_t hydra_fec_rep3_encode(const uint8_t *in_bits, size_t n, uint8_t *out_bits);

/* decode: n_coded must be a multiple of 3. out must hold n_coded/3 bits.
 * Returns number of decoded bits (n_coded/3). */
size_t hydra_fec_rep3_decode(const uint8_t *coded_bits, size_t n_coded, uint8_t *out_bits);

#ifdef __cplusplus
}
#endif
#endif
