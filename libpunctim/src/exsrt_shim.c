/* SPDX-License-Identifier: LGPL-3.0-only */
/* Copyright (C) 2026 DeMoD LLC.
 *
 * Minimal host runtime for an `exsc --emitte c` library unit.
 * Library mode imports one symbol: exsrt_abortus. A trap is a defect in
 * the caller or the unit, so this shim records the kind and aborts.
 *
 * ADR 0020: abortus returns a verdict int. Older faces declared
 * `_Noreturn void`; returning int is link-compatible with a unit that
 * ignores the result, and a void-returning unit still links because the
 * extra return value is unused.
 */
#include <stdio.h>
#include <stdlib.h>

int exsrt_abortus(unsigned kind)
{
    fprintf(stderr, "libpunctim: exsrt_abortus %u\n", kind);
    abort();
    return 1;
}
