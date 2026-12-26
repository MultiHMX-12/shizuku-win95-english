# shizuku-win95-english
Tools and installer for an English Shizuku (Leaf, 1996), Windows 95 version.

The translation starts from the PC-98 English patch: its script is read from that patch's
hard disk image (.hdi) and mapped onto the Windows 95 script block by block. Nothing from the
game or from either translation is in this repository.

## Features

* Custom soundtracks (PC-98, Renewal)
* Support for Renewal's dubbing
* Text Skip (the game's original behaviour is referred to as Full Page display)

## Building a patch
Needs Python 3.10+ (numpy, Pillow, unicorn), ffmpeg, xdelta3, gcc with 32-bit support and
binutils (the EXE patches), vgm2wav (libvgm), NSIS and mingw-w64 (the installer).

1. `cp paths.example.ini paths.ini` and fill it in.
2. `python3 tools/szmap.py` writes `map/scnNNN.tsv` (JP from your W95 game, the PC-98 English
   as a start; see `examples/map/` for the columns) and `python3 tools/szexetext.py` the EXE
   strings (`map/exe.tsv`). Edit the EN columns. To translate from scratch or from a Japanese
   copy only, see `tools/GUIDE.md`.
3. `python3 tools/build.py` builds the English game into `W95/build/`.
4. `installer/make.sh` (see its header for the bundled tools it wants) makes
   `build/release/Shizuku_W95_EN.exe`: xdelta patches of the player's files plus a recipe that
   rebuilds your text from the player's own PC-98 English patch image.

## Layout
- `tools/`: script codec, mapper, inserter, EXE patcher (`patches/*.c`, `*.S`), font, music, voices
- `tools/hdi.py`: reads the English PC-98 image (FAT) and decodes its script
- `installer/`: NSIS installer (`w95/w95.nsi`, `common.nsh`) and what it runs (`w95/install.py`)
- `examples/map/`: the map files' format

## Credits
- **The PC-98 English patch** (Shizuku Translation Project, 2024-2026), which this work is
  built on: her-saki (translation, coding, and documentation of the PC-98 game); Rei, Toast and FCC (script editing); TeamSM, J and Aebe09
  (text insertion tools); and the patch's testers.
- Shizuku (1996) and Shizuku Renewal (2004): Leaf / AQUAPLUS.
- Formats after xlvns (script codes, LFG images, Leaf LZSS); compression after Haruhiko
  Okumura's LZSS.C; the PC-98 music is played by P.M.D. (KAJA) from the player's image.
- CD audio from files: _inmm 2.38 by irori (https://cryo.jp/_inmm/). Voices: from the player's Shizuku Renewal.
- The installer's tools and what it downloads: `installer/licenses_head.txt`.
