# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
#
# Build libpunctim.a / libpunctim.so. When `exsc` is on PATH (or $EXSC),
# the certified Exsecutor codec is emitted to C11 and linked in. Without
# exsc the C11 fallback codec is used so a plain checkout still builds.

ROOT     := $(abspath ..)
HERE     := $(abspath .)
BUILD    := $(HERE)/build
CC       ?= cc
AR       ?= ar
CFLAGS   ?= -std=c11 -O2 -fPIC -Wall -Wextra -Werror -I$(HERE)/include -I$(HERE)/src
LDFLAGS_SO := -shared
EXSC     ?= $(shell command -v exsc 2>/dev/null)
EXSC_SRC := $(ROOT)/exsecutor/demodframe.exsc $(ROOT)/exsecutor/codex.exsc \
            $(ROOT)/exsecutor/superpack.exsc $(ROOT)/exsecutor/digest.exsc

LIB_OBJS := $(BUILD)/punctim.o
CODEC_DEF :=

ifneq ($(strip $(EXSC)),)
  HAVE_EXSC := yes
endif

ifeq ($(HAVE_EXSC),yes)
  CODEC_DEF := -DPUNCTIM_HAVE_EXSECUTOR
  LIB_OBJS += $(BUILD)/codec_exsecutor.o $(BUILD)/exsrt_shim.o $(BUILD)/exsecutor_codec.o
  EMITTED := $(BUILD)/exsecutor_codec.c
else
  LIB_OBJS += $(BUILD)/codec_fallback.o
endif

.PHONY: all static shared test example clean emit-status

all: static shared

emit-status:
	@if [ "$(HAVE_EXSC)" = "yes" ]; then \
	  echo "libpunctim: using Exsecutor --emitte c ($(EXSC))"; \
	else \
	  echo "libpunctim: exsc unavailable; building C11 fallback codec"; \
	fi

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/exsecutor_codec.c: $(EXSC_SRC) | $(BUILD)
	$(EXSC) aedifica --hospes x86_64-linux --emitte c $(EXSC_SRC) -o $@

$(BUILD)/punctim.o: $(HERE)/src/punctim.c $(HERE)/include/punctim.h $(HERE)/src/codec.h | $(BUILD)
	$(CC) $(CFLAGS) $(CODEC_DEF) -c $< -o $@

$(BUILD)/codec_fallback.o: $(HERE)/src/codec_fallback.c $(HERE)/src/codec.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD)/codec_exsecutor.o: $(HERE)/src/codec_exsecutor.c $(HERE)/src/codec.h | $(BUILD)
	$(CC) $(CFLAGS) $(CODEC_DEF) -c $< -o $@

$(BUILD)/exsrt_shim.o: $(HERE)/src/exsrt_shim.c | $(BUILD)
	$(CC) -std=c11 -O2 -fPIC -Wall -Wextra -c $< -o $@

$(BUILD)/exsecutor_codec.o: $(BUILD)/exsecutor_codec.c
	$(CC) -std=c11 -O2 -fPIC -ffp-contract=off -fno-fast-math -Wno-unused-function -Wno-cpp -c $< -o $@

static: emit-status $(BUILD)/libpunctim.a
shared: emit-status $(HERE)/libpunctim.so

$(BUILD)/libpunctim.a: $(LIB_OBJS)
	$(AR) rcs $@ $(LIB_OBJS)
	cp $@ $(HERE)/libpunctim.a

$(HERE)/libpunctim.so: $(LIB_OBJS)
	$(CC) $(LDFLAGS_SO) -o $@ $(LIB_OBJS) -lm

$(BUILD)/test_libpunctim: $(HERE)/tests/test_libpunctim.c static
	$(CC) $(CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm

$(BUILD)/game_lobby_demo: $(HERE)/examples/game_lobby_demo.c static
	$(CC) $(CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm

test: $(BUILD)/test_libpunctim
	$(BUILD)/test_libpunctim

example: $(BUILD)/game_lobby_demo
	$(BUILD)/game_lobby_demo

clean:
	rm -rf $(BUILD) $(HERE)/libpunctim.a $(HERE)/libpunctim.so
