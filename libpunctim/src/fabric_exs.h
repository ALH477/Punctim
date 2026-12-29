/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Face of the Exsecutor Event Fabric unit (`exsc --emitte c`) or the
 * matching C11 fallback. Integers travel as uint64_t.
 */
#ifndef PUNCTIM_FABRIC_EXS_H
#define PUNCTIM_FABRIC_EXS_H

#include <stdint.h>

uint64_t exs_lege_titulus(unsigned char *pat, uint64_t plen,
                          unsigned char *top, uint64_t tlen);
uint64_t exs_concede(unsigned char *grant, unsigned char *issuer,
                     unsigned char *subject, uint64_t actio, uint64_t nunc,
                     unsigned char *top, uint64_t tlen);
uint64_t exs_obsigna_caput(unsigned char *out, uint64_t vexilla,
                           uint64_t titulus_mensura, uint64_t onus_mensura,
                           uint64_t numerus, uint64_t tempus_ns);
uint64_t exs_lege_caput(unsigned char *w);
uint64_t exs_obsigna_nuntium(unsigned char *out, uint64_t genus, uint64_t role,
                             unsigned char *eph, unsigned char *stat,
                             unsigned char *nonce, unsigned char *sig);
uint64_t exs_lege_nuntium(unsigned char *w);
uint64_t exs_pone_status(unsigned char *st, uint64_t role);
uint64_t exs_cape_status(unsigned char *st);
uint64_t exs_ordina_status(unsigned char *st, uint64_t eventus, uint64_t genus);
uint64_t exs_numera_nonce(unsigned char *st, uint64_t dir, uint64_t expect);
uint64_t exs_tene_numerum(unsigned char *st, uint64_t dir);

#endif
