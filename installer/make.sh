#!/bin/bash
# The installers: build/release/Shizuku_W95_EN.exe and Shizuku_Renewal_EN.exe (w95/w95.nsi,
# renewal/renewal.nsi), with no game data and none of the PC-98 English patch's text in them.
#   installer/make.sh                        (after tools/build.py)
# Needs: makensis, xdelta3, x86_64-w64-mingw32-gcc, 7z, unzip, cmake; DL = a folder with
# xdelta3-3.1.0-x86_64.exe.zip, 7z*-extra.7z, curl-*-win64-mingw.zip and the wheels the
# installer downloads on the player's PC (unicorn-*-win_amd64.whl, numpy-*-cp312-*win_amd64.whl:
# their size and SHA-256 are pinned; UC_URL / NP_URL = where they are on PyPI); LIBVGM = a libvgm
# checkout, ZLIB = a zlib source tarball, XDSRC / SZSRC = the xdelta3 3.1.0 and 7-Zip source
# archives. The GPL/LGPL tools' sources (with this script, which builds vgm2wav) go into
# build/release/Shizuku_EN_installer_sources.tar: publish it next to the installers.
# renewal makes two: Shizuku_Renewal_EN.exe (release) and Shizuku_Renewal_EN_omake.exe (pre-release:
# the same plus the WIP omake script, built here from renewal_omake.tsv).
set -euo pipefail
K="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$K")"
DL="${DL:?DL=folder with the bundled tools archives}"
LIBVGM="${LIBVGM:?LIBVGM=libvgm source checkout}"
ZLIB="${ZLIB:?ZLIB=zlib source tarball (zlib-*.tar.*)}"
XDSRC="${XDSRC:?XDSRC=xdelta3 3.1.0 source archive}"
SZSRC="${SZSRC:?SZSRC=7-Zip source archive (same version as 7za.exe)}"
B="$ROOT/build/installer"
RT="$B/rt"
R="$ROOT/build/release"
mkdir -p "$B" "$R"

echo "== bundled tools ($RT)"
rm -rf "$RT"; mkdir -p "$RT"
unzip -q -j "$DL"/xdelta3-*-x86_64.exe.zip -d "$RT/xd"; mv "$RT"/xd/xdelta3*.exe "$RT/xdelta3.exe"; rm -rf "$RT/xd"
7z e -bd -y -o"$RT" "$DL"/7z*-extra.7z 7za.exe >/dev/null
unzip -q -j "$DL"/curl-*-win64-mingw.zip '*/bin/curl.exe' -d "$RT"
cp /etc/ssl/certs/ca-certificates.crt "$RT/cacert.pem"
x86_64-w64-mingw32-gcc -O2 -s -municode -o "$RT/sha256.exe" "$K/sha256.c" -lbcrypt

echo "== vgm2wav.exe (libvgm + zlib, mingw)"
V="$B/libvgm"
if [[ ! -f "$V/w64/bin/vgm2wav.exe" ]]; then
    rm -rf "$V"; mkdir -p "$V/zroot/lib" "$V/zroot/include"
    tar xf "$ZLIB" -C "$V"
    (cd "$V"/zlib-*/ && make -f win32/Makefile.gcc PREFIX=x86_64-w64-mingw32- libz.a >/dev/null && cp libz.a "$V/zroot/lib/" && cp zlib.h zconf.h "$V/zroot/include/")
    mkdir -p "$V/w64"
    (cd "$V/w64" && cmake "$LIBVGM" -DCMAKE_SYSTEM_NAME=Windows -DCMAKE_C_COMPILER=x86_64-w64-mingw32-gcc \
        -DCMAKE_CXX_COMPILER=x86_64-w64-mingw32-g++ -DCMAKE_RC_COMPILER=x86_64-w64-mingw32-windres \
        -DZLIB_LIBRARY="$V/zroot/lib/libz.a" -DZLIB_INCLUDE_DIR="$V/zroot/include" -DBUILD_LIBAUDIO=OFF \
        -DBUILD_PLAYER=OFF -DBUILD_TESTS=OFF -DUSE_SANITIZERS=OFF -DBUILD_SHARED_LIBS=OFF \
        -DCMAKE_BUILD_TYPE=Release >/dev/null && make -j"$(nproc)" vgm2wav >/dev/null)
fi
x86_64-w64-mingw32-strip -o "$RT/vgm2wav.exe" "$V/w64/bin/vgm2wav.exe"

echo "== pinned wheels (unicorn, numpy)"
wheel() {   # PREFIX GLOB URL
    local f; f="$(ls "$DL"/$2 | head -1)"
    printf '!define %s_URL  "%s"\n!define %s_SIZE %s\n!define %s_SHA  "%s"\n' "$1" "$3" "$1" "$(stat -c %s "$f")" \
        "$1" "$(sha256sum "$f" | cut -d' ' -f1)"
}
{ wheel UC 'unicorn-*-win_amd64.whl' "${UC_URL:?UC_URL=the unicorn wheel URL on files.pythonhosted.org}"
  wheel NP 'numpy-*-cp312-*win_amd64.whl' "${NP_URL:?NP_URL=the numpy cp312 wheel URL on files.pythonhosted.org}"
} > "$B/unicorn.nsh"

echo "== sources of the GPL/LGPL tools"
SRC="$B/sources"; rm -rf "$SRC"; mkdir -p "$SRC"
LV="$(git -C "$LIBVGM" rev-parse --short HEAD)"
git -C "$LIBVGM" archive --format=tar.gz --prefix="libvgm-$LV/" -o "$SRC/libvgm-$LV.tar.gz" HEAD
cp "$ZLIB" "$XDSRC" "$SZSRC" "$SRC/"
cp "$K/make.sh" "$K/sha256.c" "$SRC/"
cat > "$SRC/README.txt" <<EOT
Source code of the programs the Shizuku English Patch installers carry:
  xdelta3.exe   $(basename "$XDSRC")
  7za.exe       $(basename "$SZSRC")
  vgm2wav.exe   libvgm-$LV.tar.gz and $(basename "$ZLIB"), built by make.sh (section "vgm2wav.exe")
                with mingw-w64, unmodified
  sha256.exe    sha256.c (this patch's own)
xdelta3.exe, 7za.exe and curl.exe are the projects' own Windows builds, unmodified.
EOT
tar -C "$SRC" -cf "$R/Shizuku_EN_installer_sources.tar.new" .
mv -f "$R/Shizuku_EN_installer_sources.tar.new" "$R/Shizuku_EN_installer_sources.tar"

licenses() {   # TITLE EXTRA PIL OUT
    sed -e "s|@TITLE@|$1|" -e "s|@LIBVGM@|$(git -C "$LIBVGM" rev-parse --short HEAD)|g" -e "s|@PIL@|$3|" "$K/licenses_head.txt" |
        awk -v x="$2" '{ if ($0 == "@EXTRA@") printf "%s", x; else print }' > "$4"
    cat "$K/licenses_body.txt" >> "$4"
}

for what in "${@:-w95}"; do
  for w in $what; do
    ws="$w"; [[ $w == renewal ]] && ws="renewal renewal_omake"
   for w in $ws; do
    O="$B/$w"
    echo "== payload ($w)"
    if [[ $w == w95 ]]; then
        python3 "$K/w95/payload.py" "$ROOT/W95/build" "$O"
        INMM="$(cd "$ROOT/tools" && python3 -c 'import config; print(config.get("inmm") or "")')"
        cp "$INMM/_inmm.dll" "$INMM/_inmmserv.exe" "$RT/"
        licenses "Shizuku (Windows 95) English Patch" $'\n_inmm.dll, _inmmserv.exe (CD audio from files, installed with the game)\n  irori, version 2.38, freeware, unmodified (reposting allowed unmodified), https://cryo.jp/_inmm/\n' "" "$O/LICENSES.txt"
        NSI="$K/w95/w95.nsi"; EXE="Shizuku_W95_EN.exe"
    else
        OMAKE_SDT=""
        if [[ $w == renewal_omake ]]; then
            rm -rf "$B/omake"
            python3 "$ROOT/tools/renewal/rnscript.py" --omake "$B/omake" | tail -1
            OMAKE_SDT="$B/omake/sdt/SCN801.SDT"
        fi
        OMAKE_SDT="$OMAKE_SDT" python3 "$K/renewal/payload.py" "$ROOT/renewal/build" "$O"
        rm -f "$RT/_inmm.dll" "$RT/_inmmserv.exe"
        licenses "Shizuku Renewal English Patch" "" ", numpy (BSD), Pillow (MIT-CMU)" "$O/LICENSES.txt"
        NSI="$K/renewal/renewal.nsi"; EXE="Shizuku_Renewal_EN.exe"
        [[ $w == renewal_omake ]] && EXE="Shizuku_Renewal_EN_omake.exe"
    fi
    cp "$K/fetch.cmd" "$O/"
    DEFS=(); [[ $w == renewal_omake ]] && DEFS=(-DOMAKE)
    makensis -V2 "${DEFS[@]}" -DOUT="$O" -DRT="$RT" -DUCNSH="$B/unicorn.nsh" -DOUTFILE="$R/$EXE.new" "$NSI"
    mv -f "$R/$EXE.new" "$R/$EXE"
    ls -l "$R/$EXE"
   done
  done
done
