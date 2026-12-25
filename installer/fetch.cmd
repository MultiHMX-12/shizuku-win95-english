@echo off
rem fetch.cmd URL FILE: the bundled curl (rt\curl.exe; Windows' certificate store and Mozilla's,
rem rt\cacert.pem, as a Wine prefix's store may be empty) downloads
rem URL to FILE (FILE.part while it runs, FILE.err if it fails); the installer follows
rem FILE.part's size for its progress bar
"%~dp0rt\curl.exe" --ca-native --cacert "%~dp0rt\cacert.pem" -fsSL --retry 3 --speed-time 60 --speed-limit 1 -o "%~2.part" "%~1" && move /y "%~2.part" "%~2" >nul && exit /b 0
echo failed> "%~2.err"
