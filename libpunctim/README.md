# libpunctim

C11 library for game text chat, post-decoder voice taps, and DeModFrame
digest moderation. See [`../Documentation/LIBPUNCTIM_AND_FLUXER.md`](../Documentation/LIBPUNCTIM_AND_FLUXER.md).

```sh
make -C libpunctim          # libpunctim.a and libpunctim.so
make -C libpunctim test     # -Wall -Wextra -Werror
make -C libpunctim example
```

When `exsc` is available the certified Exsecutor codec is compiled with
`--emitte c`. Without `exsc` the C11 fallback codec is used.
