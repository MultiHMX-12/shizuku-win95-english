; common.nsh - shared by w95.nsi and renewal.nsi (included after MUI2/LogicLib/FileFunc/TextFunc)
; ${K} = the kit folder (install.py, rt\ = the bundled and downloaded tools)

; the downloads: pinned versions (URL, size, SHA-256)
!define PY_URL  "https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip"
!define PY_SIZE 11094114
!define PY_SHA  "8d3f33be9eb810f23c102f08475af2854e50484b8e4e06275e937be61ce3d2fb"
!define PIL_URL  "https://files.pythonhosted.org/packages/ff/cd/73a79ecdc822076002eb24b5e1e4a530b0bb5310fcb6d239abbec877110b/pillow-13.0.0-cp312-cp312-win_amd64.whl"
!define PIL_SIZE 7272166
!define PIL_SHA  "ff3fe9eb621fbb9db4c4be33ab946f6bac5f98ab50ca8d3260503653656c961b"
!define FF_URL  "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.7z"
!define FF_SIZE 36671021
!define FF_SHA  "835b9a733445ba7a56a37a26cf7bde84e2f3ce7da2a8ec984276bb2abb1b922c"
!define FF_DIR  "ffmpeg-9.1-essentials_build\bin"
!include "${UCNSH}"                     ; UC_* (unicorn) and NP_* (numpy) wheels: URL, size, SHA-256 (make.sh)

; a folder for install.py's command line without its trailing \ ("D:\" would end the
; argument as D:" : a \ before a quote escapes it); install.py makes "D:" "D:\" again
!macro NOSLASH VAR
  StrCpy $0 ${VAR} "" -1
  StrCmp $0 "\" 0 +2
    StrCpy ${VAR} ${VAR} -1
!macroend

; install.py with the kit's Python, started without waiting: WaitInstall follows its
; progress file ($0 = its exit code)
!macro RUN ARGS
  SetOutPath "$INSTDIR"                ; install.py works in the game folder
  Delete "${K}\progress.txt"
  Exec '$PYW "${K}\install.py" ${ARGS}'
  Call WaitInstall
!macroend

; GETOPT PARAMS NAME VAR: VAR = the value of option NAME ("/HDI=") in PARAMS, written
; /HDI=value, /HDI="a b" or "/HDI=a b" (as Wine passes it); VAR unchanged when absent
!macro GETOPT PARAMS NAME VAR
  Push `${PARAMS}`
  Push `${NAME}`
  Call GetOpt
  Pop $R9
  IfErrors +2
    StrCpy ${VAR} $R9
!macroend

!macro FETCH WHAT URL FILE SIZE SHA
  Push "${SHA}"
  Push ${SIZE}
  Push "${FILE}"
  Push "${URL}"
  Push "${WHAT}"
  Call Fetch
!macroend

Var PYW         ; how to start install.py's Python without a console
Var HAVEFF      ; 1: ffmpeg + ffprobe on the PC (or downloaded), 0: not
Var DLOK        ; 1: download what's missing

; what this PC has ($PYW, $HAVEFF); asked once: download the rest?
Function Tools
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "${RT}\curl.exe"
  File "${RT}\cacert.pem"
  StrCpy $PYW ""
  nsExec::Exec `py -3 -c "${PYCHECK}"`
  Pop $0
  ${If} $0 == 0
    StrCpy $PYW "pyw -3"
  ${Else}
    nsExec::Exec `python -c "${PYCHECK}"`
    Pop $0
    StrCmp $0 0 0 +2
      StrCpy $PYW "pythonw"
  ${EndIf}
  nsExec::Exec '"$SYSDIR\cmd.exe" /c "where ffmpeg && where ffprobe"'
  Pop $0
  StrCpy $HAVEFF 0
  StrCmp $0 0 0 +2
    StrCpy $HAVEFF 1
  StrCpy $DLOK 0
  StrCpy $R9 ""
  ${If} $PYW == ""
    StrCpy $R9 "$R9$\r$\n  Python 3.12 (${PYNEED}): everything"
  ${EndIf}
  ${If} $HAVEFF == 0
    StrCpy $R9 "$R9$\r$\n  ffmpeg 9.1 (37 MB): ${FFNEED}"
  ${EndIf}
  StrCmp $R9 "" done
  MessageBox MB_YESNO|MB_ICONQUESTION "These weren't found on this PC:$\r$\n$R9$\r$\n$\r$\nDownload them temporarily from their official sites? They go into the installer's own folder, are used only to make the patch, and are deleted when the install ends." /SD IDYES IDNO no
    StrCpy $DLOK 1
    Goto done
  no:
    ${If} $PYW == ""
      MessageBox MB_ICONSTOP "The patch can't be made without Python (3.10 or later, 64-bit, ${PYNEED})." /SD IDOK
      Abort
    ${EndIf}
  done:
FunctionEnd

; the downloads (after the kit is unpacked)
Function Downloads
  StrCmp $DLOK 1 0 done
  CreateDirectory "${K}\dl"
  ${If} $PYW == ""
    !insertmacro FETCH "Python" "${PY_URL}" py.zip ${PY_SIZE} ${PY_SHA}
    !insertmacro FETCH "unicorn" "${UC_URL}" uc.whl ${UC_SIZE} ${UC_SHA}
!ifdef NEED_PIL
    !insertmacro FETCH "numpy" "${NP_URL}" np.whl ${NP_SIZE} ${NP_SHA}
    !insertmacro FETCH "Pillow" "${PIL_URL}" pil.whl ${PIL_SIZE} ${PIL_SHA}
!endif
    DetailPrint "Unpacking Python"
    nsExec::Exec '"${K}\rt\7za.exe" x -y "-o${K}\rt\python" "${K}\dl\py.zip"'
    nsExec::Exec '"${K}\rt\7za.exe" x -y "-o${K}\rt\python\Lib\site-packages" "${K}\dl\uc.whl"'
!ifdef NEED_PIL
    nsExec::Exec '"${K}\rt\7za.exe" x -y "-o${K}\rt\python\Lib\site-packages" "${K}\dl\np.whl"'
    nsExec::Exec '"${K}\rt\7za.exe" x -y "-o${K}\rt\python\Lib\site-packages" "${K}\dl\pil.whl"'
!endif
    FileOpen $0 "${K}\rt\python\python312._pth" a
    FileSeek $0 0 END
    FileWrite $0 "Lib\site-packages$\r$\n"
    FileClose $0
    StrCpy $PYW '"${K}\rt\python\pythonw.exe"'
  ${EndIf}
  ${If} $HAVEFF == 0
    !insertmacro FETCH "ffmpeg" "${FF_URL}" ff.7z ${FF_SIZE} ${FF_SHA}
    DetailPrint "Unpacking ffmpeg"
    nsExec::Exec '"${K}\rt\7za.exe" e -y "-o${K}\rt" "${K}\dl\ff.7z" "${FF_DIR}\ffmpeg.exe" "${FF_DIR}\ffprobe.exe"'
    IfFileExists "${K}\rt\ffmpeg.exe" 0 +2
      StrCpy $HAVEFF 1
  ${EndIf}
  RMDir /r "${K}\dl"
  done:
FunctionEnd

Function Fetch
  Pop $R0   ; what
  Pop $R1   ; URL
  Pop $R2   ; file
  Pop $R3   ; size
  Pop $R4   ; SHA-256
  StrCpy $R2 "${K}\dl\$R2"
  FindWindow $R5 "#32770" "" $HWNDPARENT
  GetDlgItem $R5 $R5 1004
  IntOp $R6 $R3 / 1024
  ExecShell "open" "${K}\fetch.cmd" '"$R1" "$R2"' SW_HIDE
  StrCpy $R7 0
  loop:
    Sleep 250
    IfFileExists "$R2" got
    IfFileExists "$R2.err" bad
    ${IfNot} ${FileExists} "$R2.part"
      IntOp $R7 $R7 + 1
      IntCmp $R7 240 bad loop bad     ; curl never started (60 s)
    ${EndIf}
    StrCpy $R7 0
    ; its size, asked of the file itself (curl has it open for writing, and the folder
    ; listing isn't updated until it closes): FILE_READ_ATTRIBUTES, sharing everything
    System::Call 'kernel32::CreateFileW(w "$R2.part", i 0x80, i 7, p 0, i 3, i 0, p 0) p.r4'
    StrCpy $1 0
    ${If} $4 != -1
      System::Call 'kernel32::GetFileSizeEx(p r4, *l .r5)'
      System::Call 'kernel32::CloseHandle(p r4)'
      System::Int64Op $5 / 1024
      Pop $1
    ${EndIf}
    IntOp $2 $1 * 30000
    IntOp $2 $2 / $R6
    SendMessage $R5 ${PBM_SETPOS} $2 0
    IntOp $1 $1 / 1024
    IntOp $3 $R6 / 1024
    SetDetailsPrint textonly
    DetailPrint "Downloading $R0: $1 / $3 MB"
    SetDetailsPrint both
    Goto loop
  got:
    nsExec::Exec '"${K}\rt\sha256.exe" "$R2" $R4'
    Pop $0
    StrCmp $0 0 0 bad
    DetailPrint "Downloaded $R0"
    Return
  bad:
    Delete "$R2"
    DetailPrint "Could not download $R0 ($R1)"
    ${If} $PYW == ""
      RMDir /r "${K}"
      MessageBox MB_ICONSTOP "$R0 could not be downloaded (from $R1), and the patch can't be made without it. Check the internet connection and try again." /SD IDOK
      Abort
    ${EndIf}
    MessageBox MB_ICONEXCLAMATION "$R0 could not be downloaded (from $R1): the parts that need it are skipped, the rest is installed." /SD IDOK
FunctionEnd

; install.py's progress.txt (UTF-16LE): the bar's position (0-30000), the status line,
; then "END <exit code>"; $0 = the exit code
Function WaitInstall
  FindWindow $R0 "#32770" "" $HWNDPARENT
  GetDlgItem $R1 $R0 1004
  StrCpy $R5 0
  loop:
    Sleep 250
    IfFileExists "$INSTDIR\_en_setup\progress.txt" 0 nofile
    ClearErrors
    FileOpen $R2 "$INSTDIR\_en_setup\progress.txt" r
    IfErrors loop
    FileReadUTF16LE $R2 $R3
    FileReadUTF16LE $R2 $R4
    FileReadUTF16LE $R2 $R6
    FileClose $R2
    ${TrimNewLines} $R3 $R3
    ${TrimNewLines} $R4 $R4
    ${TrimNewLines} $R6 $R6
    StrCmp $R3 "" loop
    SendMessage $R1 ${PBM_SETPOS} $R3 0
    SetDetailsPrint textonly
    DetailPrint $R4
    SetDetailsPrint both
    StrCpy $R7 $R6 4
    StrCmp $R7 "END " 0 loop
    StrCpy $0 $R6 "" 4
    DetailPrint $R4
    Return
  nofile:
    IntOp $R5 $R5 + 1
    IntCmp $R5 240 0 loop 0
    StrCpy $0 1
    DetailPrint "The installer's helper (Python) did not start."
FunctionEnd

Function GetOpt
  Exch $R1                              ; the option's name
  Exch
  Exch $R0                              ; the parameters
  Push $R2                              ; position
  Push $R3                              ; character
  Push $R4                              ; the token, its quotes taken out
  Push $R5                              ; the name's length
  Push $R6                              ; 1: inside quotes
  StrLen $R5 $R1
  StrCpy $R2 0
  next:
    StrCpy $R3 $R0 1 $R2
    StrCmp $R3 "" absent
    StrCmp $R3 " " 0 token
      IntOp $R2 $R2 + 1
      Goto next
  token:
    StrCpy $R4 ""
    StrCpy $R6 0
  char:
    StrCpy $R3 $R0 1 $R2
    StrCmp $R3 "" ended
    StrCmp $R3 '"' 0 notquote
      IntOp $R6 1 - $R6
      IntOp $R2 $R2 + 1
      Goto char
  notquote:
    StrCmp $R6 1 keep
    StrCmp $R3 " " ended
  keep:
    StrCpy $R4 "$R4$R3"
    IntOp $R2 $R2 + 1
    Goto char
  ended:
    StrCpy $R3 $R4 $R5
    StrCmp $R3 $R1 0 next               ; (not case-sensitive)
    StrCpy $R4 $R4 "" $R5
    ClearErrors
    Goto done
  absent:
    StrCpy $R4 ""
    SetErrors
  done:
  StrCpy $R0 $R4
  Pop $R6
  Pop $R5
  Pop $R4
  Pop $R3
  Pop $R2
  Exch $R0
  Exch
  Pop $R1
FunctionEnd

; the CD box: prefilled once with the first CD drive holding a disc (install.py checks it is
; the Shizuku CD from its track lengths); a drive is "D:", an image a .mds/.cue path
Var CDSEEN
Function FindCdDrive
  StrCmp $CDSEEN 1 done
  StrCpy $CDSEEN 1
  StrCmp $CD "" 0 done
  ${GetDrives} "CDROM" FindCdCb
done:
FunctionEnd
Function FindCdCb
  ${If} ${FileExists} "$9*.*"
    StrCpy $CD $9 2
    Push StopGetDrives
  ${Else}
    Push $0
  ${EndIf}
FunctionEnd

!macro CHECKCD
  ${If} $CD != ""
    !insertmacro NOSLASH $CD
    StrLen $1 $CD
    StrCpy $0 $CD 1 1
    ${If} $1 == 2
    ${AndIf} $0 == ":"
      ${IfNot} ${FileExists} "$CD\*.*"
        MessageBox MB_ICONEXCLAMATION "There is no disc in drive $CD."
        Abort
      ${EndIf}
    ${ElseIfNot} ${FileExists} "$CD"
      MessageBox MB_ICONEXCLAMATION "$CD doesn't exist."
      Abort
    ${EndIf}
  ${EndIf}
!macroend
