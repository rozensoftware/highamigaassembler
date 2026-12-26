# RozGEfAC Installation Guide

RozGEfAC is the integrated desktop environment for HAS development. This guide
covers running it from a local HAS source checkout on Linux, the current
development platform. Windows packaging is not yet available, so this guide
does not cover Windows installation.

## Requirements

- Linux with a graphical desktop
- Python 3.8 or newer
- Git, if you need to clone the repository

The IDE itself does not require `vasm`, `vlink`, an Amiga emulator, or a Kickstart
ROM. Those are only needed for the corresponding build and emulator workflows.

## Install from a source checkout

Clone the repository if you do not already have a checkout, then run these
commands from its root:

```bash
git clone https://github.com/rozensoftware/highamigaassembler.git
cd highamigaassembler
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[ide]'
```

The `ide` extra installs the PySide6 desktop framework, Pillow, and `pyte`
(VT100 emulation for the Terminal dock). The editable install also installs HAS
and its command-line tools into the same virtual environment.

Launch the IDE:

```bash
.venv/bin/python -m rozgefac
```

To open a project immediately, pass its directory:

```bash
.venv/bin/python -m rozgefac /path/to/project-dir
```

Alternatively, activate the environment and use the installed command:

```bash
source .venv/bin/activate
rozgefac
```

## Optional Amiga development tools

Install and configure these separately if you need their workflows:

- **Build projects:** `make`, `vasmm68k_mot`, and `vlink`. Install `vasm` and
  `vlink` separately and make sure they are available on `PATH`; they are not
  bundled with HAS or RozGEfAC. Configure the compiler and library paths in
  **Edit → Preferences → HAS Toolchain**.
- **Create bootable ADFs:** install `amitools` in the active environment for
  `xdftool`, or configure an existing `xdftool` executable.
- **Run in an emulator:** install FS-UAE or WinUAE, configure its executable in
  **Edit → Preferences → Emulator**, and provide a retail Kickstart ROM mapped
  at `$F80000`. A developer ReCode ROM that resets at `$200000` is rejected.
  Emulator launching is currently Linux-only.
- **Use the Musashi CPU debugger:** build the runner from the repository root:

  ```bash
  ./scripts/build_musashi_runner.sh
  ```

  The debugger emulates the CPU, not the Amiga chipset. See the
  [Musashi user guide](MUSASHI_USER_GUIDE.md) for its capabilities and limits.

For IDE features and project workflows, see the [RozGEfAC README](../rozgefac/README.md).
