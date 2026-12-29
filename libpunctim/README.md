# libpunctim

C11 library for game text chat, post-decoder voice taps, and DeModFrame
digest moderation. See [`../Documentation/LIBPUNCTIM_AND_FLUXER.md`](../Documentation/LIBPUNCTIM_AND_FLUXER.md).

```sh
make -C libpunctim          # libpunctim.a and libpunctim.so
make -C libpunctim test     # -Wall -Wextra -Werror
make -C libpunctim example
make -C libpunctim install PREFIX=/usr/local
# staged install:
# make -C libpunctim install PREFIX=/usr DESTDIR=/tmp/stage
pkg-config --cflags --libs punctim
```

When `exsc` is available the certified Exsecutor codec is compiled with
`--emitte c`. Without `exsc` the C11 fallback codec is used.

Optional Opus decode: `pkg-config opus` enables `punctim_opus_*`
(`include/punctim_opus.h`). Without libopus the helper is a stub.

Engine bindings: [`bindings/`](bindings/) and
[`../Documentation/ENGINE_BINDINGS.md`](../Documentation/ENGINE_BINDINGS.md).
