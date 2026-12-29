# SPDX-License-Identifier: LGPL-3.0-only
# Copyright (C) 2026 DeMoD LLC.
#
# Default: C GDExtension against the vendored gdextension_interface.h.
# Optional: make GODOT_CPP=/path/to/godot-cpp cpp

HERE      := $(abspath .)
LIBPUNCTIM := $(abspath ../..)
CC        ?= cc
CXX       ?= c++
CFLAGS    ?= -std=c11 -O2 -fPIC -Wall -Wextra -I$(HERE)/src -I$(LIBPUNCTIM)/include
CXXFLAGS  ?= -std=c++17 -O2 -fPIC -I$(LIBPUNCTIM)/include
OUT       := $(HERE)/bin/libpunctim_godot.so

.PHONY: all c cpp clean

all: c

$(LIBPUNCTIM)/libpunctim.so:
	$(MAKE) -C $(LIBPUNCTIM) shared

c: $(LIBPUNCTIM)/libpunctim.so
	mkdir -p $(HERE)/bin
	$(CC) $(CFLAGS) -shared -o $(OUT) $(HERE)/src/punctim_gdextension.c \
		-L$(LIBPUNCTIM) -lpunctim -lm -Wl,-rpath,$(LIBPUNCTIM)

cpp:
	@test -n "$(GODOT_CPP)" || { echo "set GODOT_CPP to a godot-cpp checkout"; exit 1; }
	$(MAKE) -C $(LIBPUNCTIM) shared
	mkdir -p $(HERE)/bin
	$(CXX) $(CXXFLAGS) -I$(GODOT_CPP)/include -I$(GODOT_CPP)/gen/include \
		-shared -o $(OUT) $(HERE)/src/punctim_gdextension.cpp \
		-L$(GODOT_CPP)/bin -lgodot-cpp -L$(LIBPUNCTIM) -lpunctim -lm

clean:
	rm -rf $(HERE)/bin
