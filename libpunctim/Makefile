# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
#
# Build libpunctim.a / libpunctim.so. When `exsc` is on PATH (or $EXSC),
# the certified Exsecutor codec is emitted to C11 and linked in. Without
# exsc the C11 fallback codec is used so a plain checkout still builds.
#
# Optional libopus: auto-detected via `pkg-config opus`. Override with
# OPUS=1 (require) or OPUS=0 (force the stub). Default builds never fail
# when libopus is absent.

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

LIB_OBJS := $(BUILD)/punctim.o $(BUILD)/punctim_opus.o
CODEC_DEF :=
OPUS_DEF :=
OPUS_CFLAGS :=
OPUS_LIBS :=
OPUS     ?= auto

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

ifeq ($(OPUS),0)
  HAVE_OPUS := no
else ifeq ($(OPUS),1)
  HAVE_OPUS := yes
  OPUS_CFLAGS := $(shell pkg-config --cflags opus)
  OPUS_LIBS := $(shell pkg-config --libs opus)
else
  ifeq ($(shell pkg-config --exists opus && echo yes),yes)
    HAVE_OPUS := yes
    OPUS_CFLAGS := $(shell pkg-config --cflags opus)
    OPUS_LIBS := $(shell pkg-config --libs opus)
  else
    HAVE_OPUS := no
  endif
endif

ifeq ($(HAVE_OPUS),yes)
  OPUS_DEF := -DPUNCTIM_WITH_OPUS
endif

PREFIX     ?= /usr/local
DESTDIR    ?=
LIBDIR     ?= $(PREFIX)/lib
INCLUDEDIR ?= $(PREFIX)/include
VERSION    ?= $(shell tr -d '[:space:]' < $(HERE)/VERSION)
INSTALL    ?= install

.PHONY: all static shared test test-no-opus example clean emit-status \
        punctim.pc install uninstall

all: static shared

emit-status:
	@if [ "$(HAVE_EXSC)" = "yes" ]; then \
	  echo "libpunctim: using Exsecutor --emitte c ($(EXSC))"; \
	else \
	  echo "libpunctim: exsc unavailable; building C11 fallback codec"; \
	fi
	@if [ "$(HAVE_OPUS)" = "yes" ]; then \
	  echo "libpunctim: libopus decode helper enabled"; \
	else \
	  echo "libpunctim: libopus unavailable; building Opus stub"; \
	fi

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/exsecutor_codec.c: $(EXSC_SRC) | $(BUILD)
	$(EXSC) aedifica --hospes x86_64-linux --emitte c $(EXSC_SRC) -o $@

$(BUILD)/punctim.o: $(HERE)/src/punctim.c $(HERE)/include/punctim.h $(HERE)/src/codec.h | $(BUILD)
	$(CC) $(CFLAGS) $(CODEC_DEF) -c $< -o $@

$(BUILD)/punctim_opus.o: $(HERE)/src/punctim_opus.c $(HERE)/include/punctim_opus.h $(HERE)/include/punctim.h | $(BUILD)
	$(CC) $(CFLAGS) $(OPUS_DEF) $(OPUS_CFLAGS) -c $< -o $@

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
	$(CC) $(LDFLAGS_SO) -o $@ $(LIB_OBJS) -lm $(OPUS_LIBS)

$(BUILD)/test_libpunctim: $(HERE)/tests/test_libpunctim.c static
	$(CC) $(CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm $(OPUS_LIBS)

$(BUILD)/test_abi_layout: $(HERE)/tests/test_abi_layout.c $(HERE)/include/punctim.h $(HERE)/include/punctim_opus.h | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $<

$(BUILD)/test_punctim_opus: $(HERE)/tests/test_punctim_opus.c static
	$(CC) $(CFLAGS) $(OPUS_DEF) $(OPUS_CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm $(OPUS_LIBS)

$(BUILD)/game_lobby_demo: $(HERE)/examples/game_lobby_demo.c static
	$(CC) $(CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm $(OPUS_LIBS)

test: $(BUILD)/test_libpunctim $(BUILD)/test_abi_layout $(BUILD)/test_punctim_opus
	$(BUILD)/test_libpunctim
	$(BUILD)/test_abi_layout
	$(BUILD)/test_punctim_opus
	@if [ "$(OPUS)" != "0" ]; then \
	  echo "libpunctim: re-running Opus helper tests with OPUS=0 stub"; \
	  $(MAKE) -C $(HERE) clean; \
	  $(MAKE) -C $(HERE) OPUS=0 test-no-opus; \
	  $(MAKE) -C $(HERE) clean; \
	  $(MAKE) -C $(HERE) all; \
	fi

test-no-opus: $(BUILD)/test_libpunctim $(BUILD)/test_abi_layout $(BUILD)/test_punctim_opus
	$(BUILD)/test_libpunctim
	$(BUILD)/test_abi_layout
	$(BUILD)/test_punctim_opus

example: $(BUILD)/game_lobby_demo
	$(BUILD)/game_lobby_demo

punctim.pc: $(HERE)/punctim.pc.in $(HERE)/VERSION
	sed -e 's|@PREFIX@|$(PREFIX)|g' \
	    -e 's|@LIBDIR@|$(LIBDIR)|g' \
	    -e 's|@INCLUDEDIR@|$(INCLUDEDIR)|g' \
	    -e 's|@VERSION@|$(VERSION)|g' \
	    -e 's|@LIBS_PRIVATE@|$(OPUS_LIBS)|g' \
	    $< > $@

install: all punctim.pc
	$(INSTALL) -d $(DESTDIR)$(INCLUDEDIR) $(DESTDIR)$(LIBDIR) \
		$(DESTDIR)$(LIBDIR)/pkgconfig
	$(INSTALL) -m 644 $(HERE)/include/punctim.h $(DESTDIR)$(INCLUDEDIR)/punctim.h
	$(INSTALL) -m 644 $(HERE)/include/punctim_opus.h $(DESTDIR)$(INCLUDEDIR)/punctim_opus.h
	$(INSTALL) -m 644 $(HERE)/libpunctim.a $(DESTDIR)$(LIBDIR)/libpunctim.a
	$(INSTALL) -m 755 $(HERE)/libpunctim.so $(DESTDIR)$(LIBDIR)/libpunctim.so
	$(INSTALL) -m 644 $(HERE)/punctim.pc $(DESTDIR)$(LIBDIR)/pkgconfig/punctim.pc

uninstall:
	rm -f $(DESTDIR)$(INCLUDEDIR)/punctim.h \
	      $(DESTDIR)$(INCLUDEDIR)/punctim_opus.h \
	      $(DESTDIR)$(LIBDIR)/libpunctim.a \
	      $(DESTDIR)$(LIBDIR)/libpunctim.so \
	      $(DESTDIR)$(LIBDIR)/pkgconfig/punctim.pc

clean:
	rm -rf $(BUILD) $(HERE)/libpunctim.a $(HERE)/libpunctim.so $(HERE)/punctim.pc
