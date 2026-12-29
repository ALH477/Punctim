/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * C11 mirror of the Exsecutor fabric unit, used when `exsc --emitte c`
 * is unavailable. Same verdicts, same packed layouts.
 */
#include "fabric_exs.h"

#include <string.h>

#define FABRIC_MAGIA 0x50584631u
#define IUNGE_MAGIA  0x50584831u
#define FABRIC_VERSIO 1u

static uint64_t u64_be(const unsigned char *b)
{
    uint64_t v = 0;
    unsigned i;
    for (i = 0; i < 8; i++)
        v = (v << 8) | b[i];
    return v;
}

static void u64_be_put(unsigned char *b, uint64_t v)
{
    unsigned i;
    for (i = 0; i < 8; i++)
        b[i] = (unsigned char)(v >> (56 - 8 * i));
}

static int seg_next(const unsigned char *buf, unsigned len, unsigned off,
                    unsigned *start, unsigned *seglen, unsigned *next)
{
    unsigned i;
    if (off >= len)
        return 0;
    *start = off;
    i = off;
    while (i < len) {
        if (buf[i] == '/') {
            *seglen = i - off;
            *next = i + 1;
            return 1;
        }
        i++;
    }
    *seglen = len - off;
    *next = len;
    return 1;
}

uint64_t exs_lege_titulus(unsigned char *pat, uint64_t plen,
                          unsigned char *top, uint64_t tlen)
{
    unsigned po = 0, to = 0;
    if (!pat || !top || plen == 0 || tlen == 0 || plen > 64 || tlen > 64)
        return 0;
    while (po < (unsigned)plen) {
        unsigned pstart, pseg, pnext, tstart, tseg, tnext;
        if (!seg_next(pat, (unsigned)plen, po, &pstart, &pseg, &pnext))
            return 0;
        if (pseg == 1 && pat[pstart] == '#')
            return pnext == (unsigned)plen ? 1 : 0;
        if (!seg_next(top, (unsigned)tlen, to, &tstart, &tseg, &tnext))
            return 0;
        if (!(pseg == 1 && pat[pstart] == '+')) {
            if (pseg != tseg || memcmp(pat + pstart, top + tstart, pseg) != 0)
                return 0;
        }
        po = pnext;
        to = tnext;
    }
    return to == (unsigned)tlen ? 1 : 0;
}

uint64_t exs_concede(unsigned char *grant, unsigned char *issuer,
                     unsigned char *subject, uint64_t actio, uint64_t nunc,
                     unsigned char *top, uint64_t tlen)
{
    unsigned plen;
    unsigned char pat[64];
    uint64_t issued, expires;
    if (!grant || !issuer || !subject || !top)
        return 7;
    if (memcmp(issuer, grant, 32) != 0)
        return 4;
    if (memcmp(subject, grant + 32, 32) != 0)
        return 5;
    if (grant[64] == 0)
        return 7;
    if ((grant[64] & (unsigned char)actio) == 0 || actio == 0)
        return 1;
    issued = u64_be(grant + 65);
    expires = u64_be(grant + 73);
    if (nunc < issued)
        return 3;
    if (expires != 0 && nunc > expires)
        return 2;
    plen = grant[81];
    if (plen == 0 || plen > 64)
        return 7;
    memset(pat, 0, sizeof pat);
    memcpy(pat, grant + 82, plen);
    if (exs_lege_titulus(pat, plen, top, tlen) == 0)
        return 6;
    return 0;
}

uint64_t exs_obsigna_caput(unsigned char *out, uint64_t vexilla,
                           uint64_t titulus_mensura, uint64_t onus_mensura,
                           uint64_t numerus, uint64_t tempus_ns)
{
    if (!out)
        return 1;
    out[0] = 0x50; out[1] = 0x58; out[2] = 0x46; out[3] = 0x31;
    out[4] = FABRIC_VERSIO;
    out[5] = (unsigned char)vexilla;
    out[6] = (unsigned char)(titulus_mensura >> 8);
    out[7] = (unsigned char)titulus_mensura;
    out[8] = (unsigned char)(onus_mensura >> 24);
    out[9] = (unsigned char)(onus_mensura >> 16);
    out[10] = (unsigned char)(onus_mensura >> 8);
    out[11] = (unsigned char)onus_mensura;
    out[12] = (unsigned char)(numerus >> 24);
    out[13] = (unsigned char)(numerus >> 16);
    out[14] = (unsigned char)(numerus >> 8);
    out[15] = (unsigned char)numerus;
    u64_be_put(out + 16, tempus_ns);
    return 0;
}

uint64_t exs_lege_caput(unsigned char *w)
{
    uint32_t magia;
    uint16_t tlen;
    if (!w)
        return 1;
    magia = ((uint32_t)w[0] << 24) | ((uint32_t)w[1] << 16) |
            ((uint32_t)w[2] << 8) | w[3];
    if (magia != FABRIC_MAGIA)
        return 1;
    if (w[4] != FABRIC_VERSIO)
        return 2;
    tlen = (uint16_t)(((uint16_t)w[6] << 8) | w[7]);
    if (tlen > 64)
        return 3;
    return 0;
}

uint64_t exs_obsigna_nuntium(unsigned char *out, uint64_t genus, uint64_t role,
                             unsigned char *eph, unsigned char *stat,
                             unsigned char *nonce, unsigned char *sig)
{
    if (!out || !eph || !stat || !nonce || !sig)
        return 1;
    out[0] = 0x50; out[1] = 0x58; out[2] = 0x48; out[3] = 0x31;
    out[4] = FABRIC_VERSIO;
    out[5] = (unsigned char)genus;
    out[6] = (unsigned char)role;
    out[7] = 0;
    memcpy(out + 8, eph, 32);
    memcpy(out + 40, stat, 32);
    memcpy(out + 72, nonce, 32);
    memcpy(out + 104, sig, 64);
    return 0;
}

uint64_t exs_lege_nuntium(unsigned char *w)
{
    uint32_t magia;
    if (!w)
        return 1;
    magia = ((uint32_t)w[0] << 24) | ((uint32_t)w[1] << 16) |
            ((uint32_t)w[2] << 8) | w[3];
    if (magia != IUNGE_MAGIA)
        return 1;
    if (w[4] != FABRIC_VERSIO)
        return 2;
    if (w[5] != 1 && w[5] != 2)
        return 3;
    if (w[6] != 0 && w[6] != 1)
        return 4;
    return 0;
}

uint64_t exs_pone_status(unsigned char *st, uint64_t role)
{
    if (!st)
        return 1;
    memset(st, 0, 24);
    st[1] = (unsigned char)role;
    return 0;
}

uint64_t exs_cape_status(unsigned char *st)
{
    return st ? st[0] : 3;
}

uint64_t exs_ordina_status(unsigned char *st, uint64_t eventus, uint64_t genus)
{
    unsigned char cur;
    if (!st)
        return 3;
    cur = st[0];
    if (cur == 3)
        return 3;
    if (eventus == 4) {
        st[0] = 3;
        return 3;
    }
    if (eventus == 1) {
        if (cur != 0) {
            st[0] = 3;
            return 3;
        }
        st[0] = 1;
        st[18] = (unsigned char)genus;
        return 1;
    }
    if (eventus == 2) {
        if (st[1] != 1 || cur != 0 || genus != 1) {
            st[0] = 3;
            return 3;
        }
        st[0] = 1;
        st[18] = (unsigned char)genus;
        return 1;
    }
    if (eventus == 3) {
        if (genus != 2 || cur != 1) {
            st[0] = 3;
            return 3;
        }
        st[0] = 2;
        st[18] = (unsigned char)genus;
        return 2;
    }
    if (eventus == 5) {
        if (cur != 2) {
            st[0] = 3;
            return 3;
        }
        return 2;
    }
    st[0] = 3;
    return 3;
}

uint64_t exs_numera_nonce(unsigned char *st, uint64_t dir, uint64_t expect)
{
    uint64_t cur;
    if (!st || st[0] != 2)
        return 2;
    if (dir == 0) {
        cur = u64_be(st + 2);
        u64_be_put(st + 2, cur + 1);
        return 0;
    }
    cur = u64_be(st + 10);
    if (cur != expect)
        return 1;
    u64_be_put(st + 10, cur + 1);
    return 0;
}

uint64_t exs_tene_numerum(unsigned char *st, uint64_t dir)
{
    if (!st)
        return 0;
    return dir == 0 ? u64_be(st + 2) : u64_be(st + 10);
}
