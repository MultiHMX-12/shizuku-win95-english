; Shizuku (Windows 95) English patch installer (make.sh builds it: makensis -DOUT=... -DRT=...).
; It carries no game data and none of the PC-98 English patch's text: install.py (run from
; the kit unpacked into the game folder) makes the English files from the player's own
; Shizuku (Windows 95) and their PC-98 English patch's hard disk image (.hdi); the soundtracks
; from their CD image, that .hdi's PC-98 music and their Shizuku Renewal (or its soundtrack
; album); the voices from their Renewal.
; Silent: Shizuku_W95_EN.exe /S /HDI=<English patch .hdi> [/CD=<drive (D:), .mds or .cue>]
;         [/RENEWAL=<Shizuku Renewal folder>] [/OST=<soundtrack album folder>] /D=<game folder>
Unicode true
SetCompressor /SOLID lzma
RequestExecutionLevel admin
!include MUI2.nsh
!include LogicLib.nsh
!include FileFunc.nsh
!include TextFunc.nsh
!include nsDialogs.nsh

!ifndef OUT
  !error "-DOUT=payload folder (payload.py)"
!endif
!ifndef RT
  !error "-DRT=the bundled tools' folder (make.sh)"
!endif
!ifndef OUTFILE
  !define OUTFILE "Shizuku_W95_EN.exe"
!endif
!define K "$INSTDIR\_en_setup"
!define PYCHECK "import sys,struct,unicorn;sys.exit(not(sys.version_info>=(3,10) and struct.calcsize('P')==8))"
!define PYNEED "with unicorn, 15 MB"
!define FFNEED "the soundtracks and the voices"
!define UNEXE "Uninstall Shizuku English.exe"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Shizuku_W95_EN"

Name "Shizuku (Windows 95) English Patch"
OutFile "${OUTFILE}"
InstallDir "C:\LEAF\SIZUKU\"           ; inst.exe's default; .onInit: FindGameDir
ShowInstDetails show

Var HDI
Var CD
Var RENEWAL
Var OST
Var BOX1
Var BOX2
Var BOX3
Var BOX4

!include "..\common.nsh"

!define MUI_ICON "${NSISDIR}\Contrib\Graphics\Icons\modern-install.ico"
!define MUI_UNICON "${NSISDIR}\Contrib\Graphics\Icons\modern-uninstall.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Shizuku (Windows 95) English Patch"
!define MUI_WELCOMEPAGE_TEXT "This translates Shizuku (Leaf, 1996), Windows 95 version, into English.$\r$\n$\r$\nYou need:$\r$\n  - Shizuku (Windows 95) installed$\r$\n  - the PC-98 English patch's hard disk image (.hdi): the English text and the PC-98 music come from it$\r$\n$\r$\nOptional:$\r$\n  - your Shizuku CD in a drive, or an image of it (.mds/.mdf or .cue/.bin): the CD soundtrack$\r$\n  - Shizuku Renewal installed: its soundtrack and its voices$\r$\n    (or, for the soundtrack only, the Renewal soundtrack album's MP3s)$\r$\n$\r$\nThe original game files are kept: the uninstaller puts them back."
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE Tools
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${OUT}\LICENSES.txt"
!define MUI_PAGE_HEADER_TEXT "Shizuku (Windows 95)"
!define MUI_PAGE_HEADER_SUBTEXT "Where is the game installed?"
!define MUI_DIRECTORYPAGE_TEXT_TOP "Pick the folder Shizuku (Windows 95) is installed in, the one with SIZUKU.EXE and MAX_DATA.PAK."
!define MUI_DIRECTORYPAGE_TEXT_DESTINATION "Game folder"
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE LeaveGame
!insertmacro MUI_PAGE_DIRECTORY
Page custom FilesPage FilesLeave
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TEXT "Start the game with the $\"Shizuku (English)$\" shortcut (it starts the CD music server first). The soundtrack and the voices are picked in the game's settings."
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; the folder the game was installed in: SizukuDir= in $WINDIR\sizuku.ini (written by the disc's
; inst.exe and by the game; its section name is Shift-JIS, so the lines are read as they are),
; else inst.exe's default <Windows drive>:\LEAF\SIZUKU. Kept when /D= was given.
Function FindGameDir
  ${If} $INSTDIR != "C:\LEAF\SIZUKU"
  ${AndIf} $INSTDIR != "C:\LEAF\SIZUKU\"
    Return
  ${EndIf}
  StrCpy $0 $WINDIR 2
  StrCpy $INSTDIR "$0\LEAF\SIZUKU"
  ClearErrors
  FileOpen $2 "$WINDIR\sizuku.ini" r
  IfErrors done
loop:
  FileRead $2 $3
  IfErrors close
  StrCpy $4 $3 10
  StrCmp $4 "SizukuDir=" 0 loop
  StrCpy $3 $3 "" 10
  ${TrimNewLines} $3 $3
  !insertmacro NOSLASH $3
  ${If} ${FileExists} "$3\MAX_DATA.PAK"
    StrCpy $INSTDIR $3
  ${EndIf}
close:
  FileClose $2
done:
FunctionEnd

Function .onInit
  Call FindGameDir
  ${GetParameters} $1
  !insertmacro GETOPT $1 "/HDI=" $HDI
  !insertmacro GETOPT $1 "/CD=" $CD
  !insertmacro GETOPT $1 "/RENEWAL=" $RENEWAL
  !insertmacro GETOPT $1 "/OST=" $OST
  ${If} ${Silent}
    ${IfNot} ${FileExists} "$HDI"
    ${OrIfNot} ${FileExists} "$INSTDIR\MAX_DATA.PAK"
      Abort
    ${EndIf}
  ${EndIf}
FunctionEnd

Function LeaveGame
  ${IfNot} ${FileExists} "$INSTDIR\SIZUKU.EXE"
  ${OrIfNot} ${FileExists} "$INSTDIR\MAX_DATA.PAK"
    MessageBox MB_ICONEXCLAMATION "This folder has no SIZUKU.EXE and MAX_DATA.PAK: pick the folder Shizuku (Windows 95) is installed in."
    Abort
  ${EndIf}
FunctionEnd

!macro ROW Y LABEL VAR BOX FN
  ${NSD_CreateLabel} 0 ${Y}u 100% 10u "${LABEL}"
  Pop $0
  IntOp $1 ${Y} + 11
  ${NSD_CreateText} 0 $1u 80% 12u ${VAR}
  Pop ${BOX}
  IntOp $1 $1 - 1
  ${NSD_CreateBrowseButton} 82% $1u 18% 14u "Browse..."
  Pop $0
  ${NSD_OnClick} $0 ${FN}
!macroend

Function FilesPage
  !insertmacro MUI_HEADER_TEXT "Your files" "The English patch, and what the soundtracks and voices are made from"
  nsDialogs::Create 1018
  Pop $0
  Call FindCdDrive
  !insertmacro ROW 0 "The PC-98 English patch's hard disk image (.hdi), required:" $HDI $BOX1 BrowseHdi
  !insertmacro ROW 30 "Your Shizuku CD (its drive, e.g. D:, or a .mds/.cue image), optional, for the CD soundtrack:" $CD $BOX2 BrowseCd
  !insertmacro ROW 60 "Shizuku Renewal's folder, optional, for its soundtrack and voices:" $RENEWAL $BOX3 BrowseRen
  !insertmacro ROW 90 "Or the Renewal soundtrack album's folder (MP3s), optional:" $OST $BOX4 BrowseOst
  nsDialogs::Show
FunctionEnd

Function BrowseHdi
  ${NSD_GetText} $BOX1 $0
  nsDialogs::SelectFileDialog open $0 "Hard disk images (*.hdi)|*.hdi|All files|*.*"
  Pop $0
  StrCmp $0 "" +2
    ${NSD_SetText} $BOX1 $0
FunctionEnd
Function BrowseCd
  ${NSD_GetText} $BOX2 $0
  nsDialogs::SelectFileDialog open $0 "CD images (*.mds;*.cue)|*.mds;*.cue|All files|*.*"
  Pop $0
  StrCmp $0 "" +2
    ${NSD_SetText} $BOX2 $0
FunctionEnd
Function BrowseRen
  nsDialogs::SelectFolderDialog "Shizuku Renewal's folder (voice.PAK, bgm.PAK)" ""
  Pop $0
  StrCmp $0 error +2
    ${NSD_SetText} $BOX3 $0
FunctionEnd
Function BrowseOst
  nsDialogs::SelectFolderDialog "The Renewal soundtrack album's folder" ""
  Pop $0
  StrCmp $0 error +2
    ${NSD_SetText} $BOX4 $0
FunctionEnd

Function FilesLeave
  ${NSD_GetText} $BOX1 $HDI
  ${NSD_GetText} $BOX2 $CD
  ${NSD_GetText} $BOX3 $RENEWAL
  ${NSD_GetText} $BOX4 $OST
  ${IfNot} ${FileExists} "$HDI"
    MessageBox MB_ICONEXCLAMATION "Pick the PC-98 English patch's hard disk image (.hdi)."
    Abort
  ${EndIf}
  !insertmacro CHECKCD
  ${If} $RENEWAL != ""
  ${AndIfNot} ${FileExists} "$RENEWAL\voice.PAK"
    MessageBox MB_ICONEXCLAMATION "$RENEWAL has no voice.PAK: pick the folder Shizuku Renewal is installed in."
    Abort
  ${EndIf}
FunctionEnd

Section "English patch"
  SetOutPath "${K}"
  File /r "${OUT}\kit\*.*"
  File "${OUT}\fetch.cmd"
  SetOutPath "${K}\rt"
  File /r "${RT}\*.*"
  SetOutPath "$INSTDIR"
  ${If} ${Silent}
    Call Tools                       ; the pages (and the Welcome page's check) are skipped
  ${EndIf}
  Call Downloads
  !insertmacro NOSLASH $CD
  !insertmacro NOSLASH $RENEWAL
  !insertmacro NOSLASH $OST
  !insertmacro RUN '"core" "$HDI"'
  ${If} $0 == 2
    MessageBox MB_ICONEXCLAMATION "The English text is in, but your English patch differs from the version this patch was made with: some lines may read differently." /SD IDOK
  ${ElseIf} $0 != 0
    RMDir /r "${K}"
    MessageBox MB_ICONSTOP "The patch could not be applied (see the details and english_patch.log in the game folder)." /SD IDOK
    Abort
  ${EndIf}
  ${If} $HAVEFF == 1
    ${If} $CD != ""
      !insertmacro RUN '"cd" "$CD"'
      StrCmp $0 0 +2
        DetailPrint "The CD soundtrack could not be made (see english_patch.log)."
    ${EndIf}
    StrCpy $1 "-"
    StrCmp $RENEWAL "" +2
      StrCpy $1 $RENEWAL
    StrCpy $2 "-"
    StrCmp $OST "" +2
      StrCpy $2 $OST
    !insertmacro RUN '"music" "$HDI" "$1" "$2"'
    StrCmp $0 0 +2
      DetailPrint "The soundtracks could not be made (see english_patch.log)."
    ${If} $RENEWAL != ""
      !insertmacro RUN '"voices" "$RENEWAL"'
      StrCmp $0 0 +2
        DetailPrint "The voices could not be made (see english_patch.log)."
    ${EndIf}
  ${Else}
    DetailPrint "Skipped: the soundtracks and the voices (no ffmpeg)."
  ${EndIf}
SectionEnd

Section "-post"
  SetOutPath "$INSTDIR"
  StrCpy $0 0
  rm:
    RMDir /r "${K}"
    IfFileExists "${K}\*.*" 0 +4
      IntOp $0 $0 + 1
      Sleep 500
      IntCmp $0 20 0 rm 0
  File "/oname=$INSTDIR\LICENSES.txt" "${OUT}\LICENSES.txt"
  CreateShortcut "$DESKTOP\Shizuku (English).lnk" "$INSTDIR\Shizuku (English).cmd" "" "$INSTDIR\SIZUKU.EXE" 0 SW_SHOWMINIMIZED
  CreateDirectory "$SMPROGRAMS\Shizuku (English)"
  CreateShortcut "$SMPROGRAMS\Shizuku (English)\Shizuku (English).lnk" "$INSTDIR\Shizuku (English).cmd" "" "$INSTDIR\SIZUKU.EXE" 0 SW_SHOWMINIMIZED
  CreateShortcut "$SMPROGRAMS\Shizuku (English)\Uninstall.lnk" "$INSTDIR\${UNEXE}"
  WriteUninstaller "$INSTDIR\${UNEXE}"
  WriteRegStr HKLM "${UNKEY}" "DisplayName" "Shizuku (Windows 95) English Patch"
  WriteRegStr HKLM "${UNKEY}" "UninstallString" '"$INSTDIR\${UNEXE}"'
  WriteRegStr HKLM "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegDWORD HKLM "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  !include "${OUT}\uninst.nsh"
  Delete "$INSTDIR\LICENSES.txt"
  Delete "$DESKTOP\Shizuku (English).lnk"
  RMDir /r "$SMPROGRAMS\Shizuku (English)"
  Delete "$INSTDIR\${UNEXE}"
  DeleteRegKey HKLM "${UNKEY}"
SectionEnd
