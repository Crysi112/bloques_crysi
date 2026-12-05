@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvarsall.bat" x64
cd C:\Users\CRYSI\OneDrive\CODIGOS\bloques_crysi\src\bloques_crysi\core
cl /LD block_core.c /Febloques_core.dll
pause