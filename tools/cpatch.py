"""cpatch.py - compile the C code patches in tl-tools/patches/ to raw x86 code at a fixed address.

    code, syms = cpatch.build(['vwf.c'], 0x44A010, defsyms={'width_table': 0x44A400})

Each patch is a C file (the logic) plus, where the game jumps into it with values in registers or
in its own stack frame, a GNU assembler file of the same name (.S, Intel syntax) with the glue:
save the registers, call the C function, jump back. patches/game.h names the game's variables,
functions and imports (for both).

The files are compiled with the system GCC for 32-bit x86 (-m32, freestanding, no PIC), linked
with ld at the address the code will have in the EXE (one output section: code, constants, data,
zeroed variables) and turned into a flat binary. `syms` maps every global symbol to its address.
`defsyms` gives addresses to symbols the C code declares `extern` (tables Python places next to
the code).
"""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "patches")
CFLAGS = ['-m32', '-masm=intel', '-O2', '-std=gnu11', '-ffreestanding', '-fno-builtin', '-fno-pic', '-fno-pie',
          '-fno-stack-protector', '-fcf-protection=none', '-fno-asynchronous-unwind-tables',
          '-fno-jump-tables', '-fno-optimize-sibling-calls', '-mno-sse', '-mno-mmx', '-mpreferred-stack-boundary=2',
          '-Wall', '-Wno-unused-function']


def build(sources, base, defsyms=None, defines=None, align=16, srcdir=None):
    """-> (bytes, {symbol: address}); sources are file names in patches/ (C or GNU assembler .S)
    (srcdir: another patches folder, e.g. renewal/patches)"""
    src = srcdir or SRC
    with tempfile.TemporaryDirectory() as tmp:
        objs = []
        for s in sources:
            o = os.path.join(tmp, os.path.basename(s) + '.o')
            cmd = ['gcc', *CFLAGS, '-I', src, *[f'-D{k}={v}' for k, v in (defines or {}).items()],
                   '-c', os.path.join(src, s), '-o', o]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode:
                sys.exit(f'{s}: compile failed\n{r.stderr}')
            objs.append(o)
        ld_script = os.path.join(tmp, 'patch.ld')
        open(ld_script, 'w').write(f"""
SECTIONS {{
    . = {base:#x};
    .patch : {{
        __patch_start = .;
        *(.text.entry) *(.text*) *(.rodata*) *(.data*) *(.bss*) *(COMMON)
        . = ALIGN({align});
    }}
    /DISCARD/ : {{ *(.comment) *(.note*) *(.eh_frame*) *(.debug*) }}
}}
""")
        elf = os.path.join(tmp, 'patch.elf')
        cmd = ['ld', '-m', 'elf_i386', '-N', '--no-warn-rwx-segments', '-e', '0', '-T', ld_script, '-o', elf,
               *[f'--defsym={k}={v:#x}' for k, v in (defsyms or {}).items()], *objs]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'{", ".join(sources)}: link failed\n{r.stderr}')
        out = os.path.join(tmp, 'patch.bin')
        subprocess.run(['objcopy', '-O', 'binary', '-j', '.patch', elf, out], check=True)
        code = open(out, 'rb').read()
        syms = {}
        for ln in subprocess.run(['nm', elf], capture_output=True, text=True, check=True).stdout.splitlines():
            parts = ln.split()
            if len(parts) == 3 and parts[1] in 'TtDdBbRr':
                syms[parts[2]] = int(parts[0], 16)
        start = syms.pop('__patch_start', base)
        if start != base:
            sys.exit(f'{", ".join(sources)}: code starts at {start:#x}, not {base:#x} (align the base)')
        return code, syms


def build_sites(source, defines=None, srcdir=None):
    """In-place edits of the game's own code: `source` (a .S in patches/) holds one section per
    site, named .at_<hex address>, with the instructions that replace the game's there. Each
    section is linked at its address -> {address: bytes}."""
    import re
    with tempfile.TemporaryDirectory() as tmp:
        o = os.path.join(tmp, 'sites.o')
        src = srcdir or SRC
        cmd = ['gcc', *CFLAGS, '-I', src, *[f'-D{k}={v}' for k, v in (defines or {}).items()],
               '-c', os.path.join(src, source), '-o', o]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'{source}: assemble failed\n{r.stderr}')
        heads = subprocess.run(['objdump', '-h', o], capture_output=True, text=True, check=True).stdout
        sites = sorted({int(m.group(1), 16) for m in re.finditer(r'\s\.at_([0-9a-fA-F]+)\s', heads)})
        ld_script = os.path.join(tmp, 'sites.ld')
        open(ld_script, 'w').write('SECTIONS {\n' + ''.join(
            f'    .at_{a:x} {a:#x} : {{ *(.at_{a:x}) }}\n' for a in sites) +
            '    /DISCARD/ : { *(.text) *(.data) *(.bss) *(.comment) *(.note*) }\n}\n')
        elf = os.path.join(tmp, 'sites.elf')
        r = subprocess.run(['ld', '-m', 'elf_i386', '-N', '--no-warn-rwx-segments', '-e', '0', '-T', ld_script,
                            '-o', elf, o], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'{source}: link failed\n{r.stderr}')
        out = {}
        for a in sites:
            b = os.path.join(tmp, f'{a:x}.bin')
            subprocess.run(['objcopy', '-O', 'binary', '-j', f'.at_{a:x}', elf, b], check=True)
            out[a] = open(b, 'rb').read()
        return out


def apply_sites(d, source, original, off, where, defines=None, srcdir=None):
    """Write build_sites(source) into the EXE image d. original = {address: the game's bytes there}
    (checked first; a site already holding the new bytes is left alone); off(address) -> file
    offset. Every site must replace exactly its original bytes. -> number of sites written"""
    new = build_sites(source, defines, srcdir)
    if set(new) != set(original):
        sys.exit(f'{source}: sites {sorted(map(hex, set(new) ^ set(original)))} not in both the .S and the checks')
    n = 0
    for a, code in new.items():
        old = original[a]
        if len(code) != len(old):
            sys.exit(f'{source}: {a:#x} assembles to {len(code)} bytes, the game has {len(old)} there')
        o = off(a)
        if d[o:o + len(old)] == code:
            continue
        if d[o:o + len(old)] != old:
            sys.exit(f'{where}: unexpected bytes at {a:#x} ({bytes(d[o:o + len(old)]).hex()}), not patched')
        d[o:o + len(old)] = code
        n += 1
    return n
