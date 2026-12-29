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
#
# Optional libsodium: auto-detected via `pkg-config libsodium`. Override
# with SODIUM=1 (require) or SODIUM=0 (force the stub). Default builds
# never fail when libsodium is absent. Event Fabric protocol logic is
# compiled from exsecutor/fabric via `exsc --emitte c` when exsc is
# present; otherwise the C11 fallback is used.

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

LIB_OBJS := $(BUILD)/punctim.o $(BUILD)/punctim_opus.o $(BUILD)/punctim_fabric.o
CODEC_DEF :=
OPUS_DEF :=
OPUS_CFLAGS :=
OPUS_LIBS :=
OPUS     ?= auto
SODIUM_DEF :=
SODIUM_CFLAGS :=
SODIUM_LIBS :=
SODIUM   ?= auto
FABRIC_SRC := $(ROOT)/exsecutor/fabric/caput.exsc \
              $(ROOT)/exsecutor/fabric/titulus.exsc \
              $(ROOT)/exsecutor/fabric/concede.exsc \
              $(ROOT)/exsecutor/fabric/nuntium.exsc \
              $(ROOT)/exsecutor/fabric/iunge.exsc

ifneq ($(strip $(EXSC)),)
  HAVE_EXSC := yes
endif

ifeq ($(HAVE_EXSC),yes)
  CODEC_DEF := -DPUNCTIM_HAVE_EXSECUTOR
  LIB_OBJS += $(BUILD)/codec_exsecutor.o $(BUILD)/exsrt_shim.o $(BUILD)/exsecutor_codec.o
  LIB_OBJS += $(BUILD)/exsecutor_fabric.o
  EMITTED := $(BUILD)/exsecutor_codec.c
else
  LIB_OBJS += $(BUILD)/codec_fallback.o $(BUILD)/fabric_fallback.o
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

ifeq ($(SODIUM),0)
  HAVE_SODIUM := no
else ifeq ($(SODIUM),1)
  HAVE_SODIUM := yes
  SODIUM_CFLAGS := $(shell pkg-config --cflags libsodium)
  SODIUM_LIBS := $(shell pkg-config --libs libsodium)
else
  ifeq ($(shell pkg-config --exists libsodium && echo yes),yes)
    HAVE_SODIUM := yes
    SODIUM_CFLAGS := $(shell pkg-config --cflags libsodium)
    SODIUM_LIBS := $(shell pkg-config --libs libsodium)
  else
    HAVE_SODIUM := no
  endif
endif

ifeq ($(HAVE_SODIUM),yes)
  SODIUM_DEF := -DPUNCTIM_WITH_SODIUM
endif

PREFIX     ?= /usr/local
DESTDIR    ?=
LIBDIR     ?= $(PREFIX)/lib
INCLUDEDIR ?= $(PREFIX)/include
VERSION    ?= $(shell tr -d '[:space:]' < $(HERE)/VERSION)
INSTALL    ?= install

.PHONY: all static shared test test-no-opus test-no-sodium example clean emit-status \
        punctim.pc install uninstall fabric-selftest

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
	@if [ "$(HAVE_SODIUM)" = "yes" ]; then \
	  echo "libpunctim: libsodium Event Fabric crypto enabled"; \
	else \
	  echo "libpunctim: libsodium unavailable; building Fabric crypto stub"; \
	fi
	@if [ "$(HAVE_EXSC)" = "yes" ]; then \
	  echo "libpunctim: Event Fabric logic from exsc --emitte c"; \
	else \
	  echo "libpunctim: exsc unavailable; building Fabric C11 fallback"; \
	fi

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/exsecutor_codec.c: $(EXSC_SRC) | $(BUILD)
	$(EXSC) aedifica --hospes x86_64-linux --emitte c $(EXSC_SRC) -o $@

$(BUILD)/punctim.o: $(HERE)/src/punctim.c $(HERE)/include/punctim.h $(HERE)/src/codec.h | $(BUILD)
	$(CC) $(CFLAGS) $(CODEC_DEF) -c $< -o $@

$(BUILD)/punctim_opus.o: $(HERE)/src/punctim_opus.c $(HERE)/include/punctim_opus.h $(HERE)/include/punctim.h | $(BUILD)
	$(CC) $(CFLAGS) $(OPUS_DEF) $(OPUS_CFLAGS) -c $< -o $@

$(BUILD)/punctim_fabric.o: $(HERE)/src/punctim_fabric.c $(HERE)/include/punctim_fabric.h $(HERE)/src/fabric_exs.h | $(BUILD)
	$(CC) $(CFLAGS) $(CODEC_DEF) $(SODIUM_DEF) $(SODIUM_CFLAGS) -c $< -o $@

$(BUILD)/fabric_fallback.o: $(HERE)/src/fabric_fallback.c $(HERE)/src/fabric_exs.h | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

$(BUILD)/exsecutor_fabric.c: $(FABRIC_SRC) | $(BUILD)
	$(EXSC) aedifica --hospes x86_64-linux --emitte c $(FABRIC_SRC) -o $@

$(BUILD)/exsecutor_fabric.o: $(BUILD)/exsecutor_fabric.c
	$(CC) -std=c11 -O2 -fPIC -ffp-contract=off -fno-fast-math -Wno-unused-function -Wno-cpp -c $< -o $@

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
	$(CC) $(LDFLAGS_SO) -o $@ $(LIB_OBJS) -lm $(OPUS_LIBS) $(SODIUM_LIBS)

$(BUILD)/test_libpunctim: $(HERE)/tests/test_libpunctim.c static
	$(CC) $(CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm $(OPUS_LIBS) $(SODIUM_LIBS)

$(BUILD)/test_abi_layout: $(HERE)/tests/test_abi_layout.c $(HERE)/include/punctim.h $(HERE)/include/punctim_opus.h | $(BUILD)
	$(CC) $(CFLAGS) -o $@ $<

$(BUILD)/test_punctim_opus: $(HERE)/tests/test_punctim_opus.c static
	$(CC) $(CFLAGS) $(OPUS_DEF) $(OPUS_CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm $(OPUS_LIBS) $(SODIUM_LIBS)

$(BUILD)/test_fabric: $(HERE)/tests/test_fabric.c static
	$(CC) $(CFLAGS) $(SODIUM_DEF) $(SODIUM_CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm $(OPUS_LIBS) $(SODIUM_LIBS)

$(BUILD)/game_lobby_demo: $(HERE)/examples/game_lobby_demo.c static
	$(CC) $(CFLAGS) -o $@ $< $(HERE)/libpunctim.a -lm $(OPUS_LIBS) $(SODIUM_LIBS)

test: $(BUILD)/test_libpunctim $(BUILD)/test_abi_layout $(BUILD)/test_punctim_opus $(BUILD)/test_fabric
	$(BUILD)/test_libpunctim
	$(BUILD)/test_abi_layout
	$(BUILD)/test_punctim_opus
	$(BUILD)/test_fabric
	@if [ "$(OPUS)" != "0" ]; then \
	  echo "libpunctim: re-running Opus helper tests with OPUS=0 stub"; \
	  $(MAKE) -C $(HERE) clean; \
	  $(MAKE) -C $(HERE) OPUS=0 test-no-opus; \
	fi
	@if [ "$(SODIUM)" != "0" ]; then \
	  echo "libpunctim: re-running Fabric tests with SODIUM=0 stub"; \
	  $(MAKE) -C $(HERE) clean; \
	  $(MAKE) -C $(HERE) SODIUM=0 test-no-sodium; \
	fi
	$(MAKE) -C $(HERE) clean
	$(MAKE) -C $(HERE) all

test-no-opus: $(BUILD)/test_libpunctim $(BUILD)/test_abi_layout $(BUILD)/test_punctim_opus $(BUILD)/test_fabric
	$(BUILD)/test_libpunctim
	$(BUILD)/test_abi_layout
	$(BUILD)/test_punctim_opus
	$(BUILD)/test_fabric

test-no-sodium: $(BUILD)/test_libpunctim $(BUILD)/test_abi_layout $(BUILD)/test_punctim_opus $(BUILD)/test_fabric
	$(BUILD)/test_libpunctim
	$(BUILD)/test_abi_layout
	$(BUILD)/test_punctim_opus
	$(BUILD)/test_fabric

fabric-selftest:
	$(ROOT)/exsecutor/fabric/selftest.sh

example: $(BUILD)/game_lobby_demo
	$(BUILD)/game_lobby_demo

punctim.pc: $(HERE)/punctim.pc.in $(HERE)/VERSION
	sed -e 's|@PREFIX@|$(PREFIX)|g' \
	    -e 's|@LIBDIR@|$(LIBDIR)|g' \
	    -e 's|@INCLUDEDIR@|$(INCLUDEDIR)|g' \
	    -e 's|@VERSION@|$(VERSION)|g' \
	    -e 's|@LIBS_PRIVATE@|$(OPUS_LIBS) $(SODIUM_LIBS)|g' \
	    $< > $@

install: all punctim.pc
	$(INSTALL) -d $(DESTDIR)$(INCLUDEDIR) $(DESTDIR)$(LIBDIR) \
		$(DESTDIR)$(LIBDIR)/pkgconfig
	$(INSTALL) -m 644 $(HERE)/include/punctim.h $(DESTDIR)$(INCLUDEDIR)/punctim.h
	$(INSTALL) -m 644 $(HERE)/include/punctim_opus.h $(DESTDIR)$(INCLUDEDIR)/punctim_opus.h
	$(INSTALL) -m 644 $(HERE)/include/punctim_fabric.h $(DESTDIR)$(INCLUDEDIR)/punctim_fabric.h
	$(INSTALL) -m 644 $(HERE)/libpunctim.a $(DESTDIR)$(LIBDIR)/libpunctim.a
	$(INSTALL) -m 755 $(HERE)/libpunctim.so $(DESTDIR)$(LIBDIR)/libpunctim.so
	$(INSTALL) -m 644 $(HERE)/punctim.pc $(DESTDIR)$(LIBDIR)/pkgconfig/punctim.pc

uninstall:
	rm -f $(DESTDIR)$(INCLUDEDIR)/punctim.h \
	      $(DESTDIR)$(INCLUDEDIR)/punctim_opus.h \
	      $(DESTDIR)$(INCLUDEDIR)/punctim_fabric.h \
	      $(DESTDIR)$(LIBDIR)/libpunctim.a \
	      $(DESTDIR)$(LIBDIR)/libpunctim.so \
	      $(DESTDIR)$(LIBDIR)/pkgconfig/punctim.pc

clean:
	rm -rf $(BUILD) $(HERE)/libpunctim.a $(HERE)/libpunctim.so $(HERE)/punctim.pc
