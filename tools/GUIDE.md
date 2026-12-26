# Translating Shizuku with these tools

This guide is the same in both repositories. `shizuku-win95-english` builds the Windows 95
game (1996), and `shizuku-renewal-english` builds Shizuku Renewal (DVD, 2004). The Renewal
repository has every tool the Windows 95 one has, plus `tools/renewal/`.

There are two ways to start:

- **A. From the existing English** of the PC-98 English patch: its text is put in front of
  you as a draft, and you revise it.
- **B. From a Japanese copy only**: you write every line yourself.

Both end in the same files and the same builds. Only the first step differs.

## What you need

| | Windows 95 build | Renewal build |
|---|---|---|
| The game, installed and untouched | Shizuku (Windows 95): `w95_game` | Shizuku Renewal: `renewal_game`, plus an untouched copy of its `雫.exe`: `renewal_exe` |
| Fonts | To Heart (Windows) font folder: `toheart_font`, for the Latin glyphs | Marcellus-Regular.ttf in `renewal/fonts/`, for the menus and credits |
| Optional | the CD image (`w95_cd`) and `_inmm.dll` (`inmm`): CD music; Shizuku Renewal (`renewal_game`): the Renewal soundtrack and **the voices** | the Windows 95 game (`w95_game`): **its script feeds the Renewal's**, see below; the Windows 95 CD image (`w95_cd`): the W95 soundtrack in the Options menu |
| PC-98 extras, optional | any PC-98 Shizuku hard disk image, Japanese or English (`pc98_hdi`): the PC-98 soundtrack | the same image: the PC-98 soundtrack and graphics in the Options menu |

Copy `paths.example.ini` to `paths.ini` and fill it in. The keys above are its lines.
`eng_hdi` is the PC-98 English patch's image: set it for way A, and leave it empty for way B.

## One game or both?

Neither game needs the other. But if you mean to translate both, work with both installed:
it saves a lot of work.

- **The Windows 95 script feeds the Renewal.** `tools/renewal/rnscript.py` finds the Japanese
  of every Renewal line in the Windows 95 rows (`map/scnNNN.tsv`) and takes that row's English.
  The Renewal splits the text finer, one piece per voice clip, and the English is cut to fit
  automatically. So you translate the story once, in the Windows 95 files, and both games get
  it. All that is left for the Renewal is about 20 lines of its own, plus its new bonus
  scenario (SCN801).
- **The Windows 95 voices come from the Renewal.** `tools/szvoice.py` uses that same matching
  to place the Renewal's voice clips in the Windows 95 script. Without the Renewal installed,
  the Windows 95 build has no voices (and no Renewal soundtrack).

Working on one game only:

- **Windows 95 only:** everything below works without the Renewal. You just get no voices.
- **Renewal only:** `rnscript.py --dump --all` lists every Renewal line in
  `map/renewal_script.tsv`, and you translate them all there; no Windows 95 game is needed.
  The catch: that file only feeds the Renewal. If you later want the Windows 95 game too, its
  script has to be translated in its own files.

## Step 1: get the text out

### Windows 95 script (both repositories)

```
python3 tools/szmap.py             # way A: Japanese + the PC-98 English as a draft
python3 tools/szmap.py --blank     # way B: Japanese only, EN empty (also when eng_hdi is empty)
```

This writes `map/scnNNN.tsv`, one file per scene. Running it again **overwrites** them: to
keep your work, point `map =` in `paths.ini` at another folder first.

Columns: `id ref flag JP EN`.

- **id, ref:** the row and where its Japanese sits in the script. Don't edit them.
- **flag:** how sure the draft is (way A).
  - `ok`: the draft matched the Japanese one to one.
  - `align`: the draft had to be re-cut to fit: check where its lines start and end.
  - `jpchg`: the Windows 95 Japanese differs from the PC-98 Japanese the draft was written for.
  - `new`: no draft (way B gives `new` everywhere).
- **JP:** the Windows 95 Japanese. `\n` is the game's line break, `\p` a wait for a key in
  mid-line, and `\r` joins Japanese pieces that share one English row.
- **EN:** your English. An empty EN keeps the Japanese in the build, so you can build and
  play a half-done translation.

### Windows 95 EXE strings (both repositories)

`python3 tools/szexetext.py` writes `map/exe.tsv`: menus, message boxes, the settings dialog
and the staff roll, with EN empty. Running it again keeps any EN you wrote.

### Renewal (Renewal repository)

| File | How to get it | What it holds |
|---|---|---|
| `map/renewal_exe.tsv` | `python3 tools/renewal/rnexetext.py` (keeps your EN) | the EXE's menus, dialogs, messages |
| `map/renewal_script.tsv`, `map/renewal_omake.tsv` | `python3 tools/renewal/rnscript.py --dump` (or `--dump --all`, see above) | the lines the Windows 95 script doesn't have, and SCN801 |
| `map/renewal_title.tsv`, `renewal_menu.tsv`, `renewal_credits.tsv` | copy them from `examples/map/` | the words painted into the title screen, the system menus and the ending credits |

- **Renewal-only lines:** `--dump` keeps rows that already have English, so it is safe to run
  again. A row in `renewal_script.tsv` also overrides whatever English the matching gave that
  line, which is how you fix a line the Renewal rewrote.
- **Image tables:** no tool can read these words out of the images, so `examples/map/` has the
  three tables complete, with EN empty. Fill every row: an empty EN draws nothing over the
  erased Japanese. In the credits, EN `=` keeps the original pixels (the Leaf logo).

The Renewal's Japanese scripts are taken from its `sdt.pak` into `renewal/sdt/` the first
time a tool needs them.

## Step 2: write the English

**Windows 95** (`map/scnNNN.tsv`):

- **Line breaks and paging:** the text is wrapped and paged by pixel width, so you never
  break lines yourself. `\n` forces a break.
- **Waits:** `@` makes the game wait for a key in mid-line, like the Japanese `\p`. Put one
  where the Japanese has one, because the voices start at those points.
- **Italics:** `<i>...</i>` is real italic (the delusion passages).
- **Characters:** keep to ASCII.

**Renewal** (`map/renewal_*.tsv`, and whatever it takes from the Windows 95 rows):

- **Characters:** its font is Shift-JIS only, so no accented letters (write "shou", not "shō").
- **Italics:** none; `<i>` is dropped.
- **Waits:** `@` becomes the Renewal's wait for a key, and `\n` a forced break.
- **Escaping:** `< > | ^ ~` are escaped for you.
- **Pages:** lines and pages are fitted automatically. A text too long for one page gets a new
  page.

## Step 3: build and play

```
python3 tools/build.py                       # Windows 95 -> W95/build/ (has a Debug menu)
python3 tools/build.py --release             # without the Debug menu
python3 tools/renewal/rnbuild.py             # Renewal -> renewal/build/
python3 tools/renewal/rnbuild.py --omake     # also SCN801, from renewal_omake.tsv
```

- **Windows 95:** run `W95/build/launch.sh`, or copy the folder over a test install. The
  Debug menu jumps to any scene.
- **Renewal:** copy everything in `renewal/build/` into the game folder; the loose files are
  read before the game's own paks.

After you change the Windows 95 rows:

- **Voices:** delete `tools/data/voices.json` (or set `SHIZUKU_VOICES_FRESH=1`), so the voice
  table is worked out again for the new text.
- **Renewal saves:** a save made inside a scene whose text changed may resume on the wrong
  line. `python3 tools/renewal/rnsaves.py SAVE_DIR NEW_SDT_DIR OLD_SDT_DIR` moves the saves
  from the old build's scripts to the new ones.

## Step 4: share it

`installer/make.sh` builds the installer. Its header lists the tools it bundles.

The installers in these repositories are a proof of concept built around the PC-98 English
patch, and they always ask the player for its `.hdi`:

- **Way A (`eng_hdi` set):** the payload keeps only what differs from the PC-98 English patch's text. The
  rest is rebuilt from the player's own copy, so the installer carries none of the PC-98
  patch's English.
- **Way B (`eng_hdi` empty):** the payload carries all of your text. The `.hdi` page and the
  wording of `installer/w95/w95.nsi` and `installer/renewal/renewal.nsi` still assume the
  English patch, so adapt them for your release.
