# Preview exported .scr screens.
# Default `make` shows color_lores.scr. `make picture` shows picture_hires.scr.
# `make maze` shows maze_lores.scr. `make scroll` shows scroll_lores.sscr.

.SUFFIXES:

PROJ_ROOT := $(realpath ../..)
LIB_DIR := $(PROJ_ROOT)/lib
RUNTIME_HAS := $(PROJ_ROOT)/runtime/screen_runtime.has
BUILD_DIR := build
SCREEN_DIR := $(BUILD_DIR)/screens

ifneq (,$(wildcard $(PROJ_ROOT)/.venv/bin/python3))
	PYTHON := $(PROJ_ROOT)/.venv/bin/python3
else
	PYTHON := python3
endif
PYTHONPATH := $(PROJ_ROOT)
HASC := $(PYTHON) -m hasc.cli
SCR_EXPORT := $(PYTHON) $(PROJ_ROOT)/tools/scr_export.py
SSCR_EXPORT := $(PYTHON) $(PROJ_ROOT)/tools/sscr_export.py
SSCR_RUNTIME_HAS := $(PROJ_ROOT)/runtime/sscr_runtime.has
BOB_MANAGER_HAS := $(PROJ_ROOT)/runtime/bob_manager.has
VASM := vasmm68k_mot
VLINK := vlink
VASM_FLAGS := -m68000 -Fhunk -kick1hunks -I$(LIB_DIR)
VLINK_FLAGS := -bamigahunk -Bstatic

# screen_runtime.has calls BlitTile, so every preview links tilemap.
LIB_NAMES := takeover graphics sprite helpers keyboard input copper tilemap
LIB_OBJS := $(LIB_NAMES:%=$(BUILD_DIR)/%.o)

COLOR_HAS := $(SCREEN_DIR)/color_lores.has
PICTURE_HAS := $(SCREEN_DIR)/picture_hires.has
MAZE_HAS := $(SCREEN_DIR)/maze_lores.has
RUNTIME_OBJ := $(BUILD_DIR)/screen_runtime.o

.PHONY: all picture maze scroll clean export

all: $(BUILD_DIR)/preview_color.exe

picture: $(BUILD_DIR)/preview_picture.exe

maze: $(BUILD_DIR)/preview_maze.exe

scroll: $(BUILD_DIR)/preview_scroll.exe

export: $(COLOR_HAS) $(PICTURE_HAS) $(MAZE_HAS)

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR) $(SCREEN_DIR) $(BUILD_DIR)/gen

$(COLOR_HAS): color_lores.scr $(PROJ_ROOT)/tools/scr_export.py | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(SCR_EXPORT) color_lores.scr -o $@

$(PICTURE_HAS): picture_hires.scr assets/title.png $(PROJ_ROOT)/tools/scr_export.py | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(SCR_EXPORT) picture_hires.scr -o $@

$(MAZE_HAS): maze_lores.scr assets/maze_tiles.png $(PROJ_ROOT)/tools/scr_export.py | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(SCR_EXPORT) maze_lores.scr -o $@

$(BUILD_DIR)/preview_color.s: preview.has | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) preview.has -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/preview_picture.s: preview_picture.has | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) preview_picture.has -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/preview_maze.s: preview_maze.has | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) preview_maze.has -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/color_lores.s: $(COLOR_HAS) | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) $(COLOR_HAS) -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/picture_hires.s: $(PICTURE_HAS) | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) $(PICTURE_HAS) -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/maze_lores.s: $(MAZE_HAS) | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) $(MAZE_HAS) -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/screen_runtime.s: $(RUNTIME_HAS) | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) $(RUNTIME_HAS) -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/%.o: $(BUILD_DIR)/%.s
	$(VASM) $(VASM_FLAGS) -o $@ $<

$(BUILD_DIR)/%.o: $(LIB_DIR)/%.s | $(BUILD_DIR)
	$(VASM) $(VASM_FLAGS) -o $@ $<

$(BUILD_DIR)/preview_color.exe: $(BUILD_DIR)/preview_color.o $(BUILD_DIR)/color_lores.o $(RUNTIME_OBJ) $(LIB_OBJS)
	$(VLINK) $(VLINK_FLAGS) $^ -o $@

$(BUILD_DIR)/preview_picture.exe: $(BUILD_DIR)/preview_picture.o $(BUILD_DIR)/picture_hires.o $(RUNTIME_OBJ) $(LIB_OBJS)
	$(VLINK) $(VLINK_FLAGS) $^ -o $@

$(BUILD_DIR)/preview_maze.exe: $(BUILD_DIR)/preview_maze.o $(BUILD_DIR)/maze_lores.o $(RUNTIME_OBJ) $(LIB_OBJS)
	$(VLINK) $(VLINK_FLAGS) $^ -o $@

SCROLL_HAS := $(SCREEN_DIR)/scroll_lores.has
SCROLL_LIBS := takeover sprite helpers keyboard input copper tilemap bob bob_animation heap str
SCROLL_LIB_OBJS := $(SCROLL_LIBS:%=$(BUILD_DIR)/%.o) $(BUILD_DIR)/graphics_scroll.o
SCROLL_VASM_FLAGS := $(VASM_FLAGS) -D DISABLE_640x256=1 -D DISABLE_HAM=1 -D DISABLE_DUALPF=1

$(SCROLL_HAS): scroll_lores.sscr assets/maze_tiles.png $(PROJ_ROOT)/tools/sscr_export.py | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(SSCR_EXPORT) scroll_lores.sscr -o $@

$(BUILD_DIR)/preview_scroll.s: preview_scroll.has | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) preview_scroll.has -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/scroll_lores.s: $(SCROLL_HAS) | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) $(SCROLL_HAS) -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/sscr_runtime.s: $(SSCR_RUNTIME_HAS) | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) $(SSCR_RUNTIME_HAS) -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/bob_manager.s: $(BOB_MANAGER_HAS) | $(BUILD_DIR)
	PYTHONPATH="$(PYTHONPATH)" $(HASC) $(BOB_MANAGER_HAS) -o $@ --asset-outdir $(BUILD_DIR)/gen

$(BUILD_DIR)/graphics_scroll.o: $(LIB_DIR)/graphics.s | $(BUILD_DIR)
	$(VASM) $(SCROLL_VASM_FLAGS) -o $@ $<

$(BUILD_DIR)/preview_scroll.exe: $(BUILD_DIR)/preview_scroll.o $(BUILD_DIR)/scroll_lores.o $(BUILD_DIR)/sscr_runtime.o $(BUILD_DIR)/bob_manager.o $(SCROLL_LIB_OBJS)
	$(VLINK) $(VLINK_FLAGS) $^ -o $@

clean:
	rm -rf $(BUILD_DIR)
