@echo off
setlocal enabledelayedexpansion
mode con cols=80 lines=25
set "T=X:\geassiso\tmp"
if not exist "%T%" mkdir "%T%"
set "POOL=YWVUTRQPONM"
set "RECOVERY_GUID=de94bba4-06d1-4d40-a16a-bfd50179d6ac"

rem ---- cari media yang berisi plan.txt
set "MEDIA="
for %%d in (C D E F G H I J K L M N O P Q R S T U V W Y Z) do if exist %%d:\geassiso\plan.txt if not defined MEDIA set "MEDIA=%%d:"
if not defined MEDIA (
  set "MSG=plan.txt tidak ditemukan pada media pemulihan."
  goto :fail
)

rem ---- baca plan.txt
set N=0
for /f "usebackq tokens=1-7 delims=|" %%a in ("%MEDIA%\geassiso\plan.txt") do (
  if "%%a"=="IMG" (
    set "IMGNAME=%%b"
    set "IMGDATE=%%c"
    set "SRCMODEL=%%d"
    set "SRCSIZE=%%e"
  )
  if "%%a"=="PART" (
    set /a N+=1
    set "PK_!N!=%%c"
    set "PL_!N!=%%d"
    set "PS_!N!=%%e"
    set "PF_!N!=%%f"
    set "PW_!N!=%%g"
  )
)
set /a NEXTRA=N+1

rem ---- disk media (jangan dihapus)
set "MEDIADISK=-"
set "ML=%MEDIA:~0,1%"
(echo select volume %ML% & echo detail volume) >"%T%\v.txt"
diskpart /s "%T%\v.txt" >"%T%\v.out" 2>nul
for /f "usebackq tokens=1,2,3" %%x in ("%T%\v.out") do if "%%x"=="*" if "%%y"=="Disk" set "MEDIADISK=%%z"

:s1
call :hdr "01 / Info image"
echo  Image     !IMGNAME!
echo  Dibuat    !IMGDATE!
echo  Sumber    !SRCMODEL!   !SRCSIZE!
echo.
echo  No.  Partisi                 Ukuran       Sistem berkas
for /l %%i in (1,1,!N!) do (
  call :size !PS_%%i!
  call :pad "!PL_%%i!" 22
  echo   %%i   !PADDED!  !SIZETXT!   !PF_%%i!
)
echo.
echo  EFI dan MSR dibuat ulang dari metadata tata letak.
call :ftr "Enter Lanjut"
pause >nul

:s2
call :hdr "02 / Pilih disk target"
echo  PERINGATAN: Data pada disk target akan terhapus.
echo  Periksa model dan kapasitas sebelum memilih. Disk media tidak boleh dipilih.
echo.
(echo list disk) >"%T%\d1.txt"
diskpart /s "%T%\d1.txt" >"%T%\d1.out" 2>nul
set DN=0
for /f "usebackq tokens=1,2,3,4,5" %%a in ("%T%\d1.out") do (
  set "ISD=0"
  if "%%a"=="Disk" if not "%%b"=="###" set "ISD=1"
  if "!ISD!"=="1" (
    set /a DN+=1
    set "DID_!DN!=%%b"
    set "DSZ_!DN!=%%d %%e"
    (echo select disk %%b & echo detail disk) >"%T%\d2.txt"
    diskpart /s "%T%\d2.txt" >"%T%\d2.out" 2>nul
    set "PREV=" & set "MODEL=-"
    for /f "usebackq delims=" %%l in ("%T%\d2.out") do (
      set "L=%%l"
      if "!L:~0,8!"=="Disk ID:" set "MODEL=!PREV!"
      set "PREV=%%l"
    )
    set "DMD_!DN!=!MODEL!"
  )
)
echo    No.   Model                           Ukuran
for /l %%i in (1,1,!DN!) do (
  call :pad "!DMD_%%i!" 30
  set "TAG="
  if "!DID_%%i!"=="!MEDIADISK!" set "TAG=  [media pemulihan]"
  echo     !DID_%%i!    !PADDED!  !DSZ_%%i!!TAG!
)
echo.
set "TD="
set /p TD= Nomor disk target, B untuk kembali ^>
if /i "!TD!"=="B" goto :s1
if "!TD!"=="!MEDIADISK!" goto :s2
set "TMODEL="
for /l %%i in (1,1,!DN!) do if "!DID_%%i!"=="!TD!" (
  set "TMODEL=!DMD_%%i!"
  set "TSIZE=!DSZ_%%i!"
)
if not defined TMODEL goto :s2

rem ---- pilihan awal
set RECREATE=1
for /l %%i in (1,1,!N!) do set "SEL_%%i=1"

:s3
call :hdr "03 / Pilih partisi yang dipulihkan"
echo  Disk !TD!   !TMODEL!   !TSIZE!
echo.
echo    No.  Pilih   Partisi                 Ukuran
for /l %%i in (1,1,!N!) do (
  call :size !PS_%%i!
  call :pad "!PL_%%i!" 22
  set "MARK=[x]"
  set "NOTE="
  if "!SEL_%%i!"=="0" set "MARK=[ ]"
  if "!PK_%%i!"=="efi" set "NOTE=Otomatis"
  if "!PK_%%i!"=="msr" set "NOTE=Otomatis"
  if "!PK_%%i!"=="recovery" set "NOTE=Otomatis"
  echo     %%i    !MARK!    !PADDED!  !SIZETXT!  !NOTE!
)
echo.
set "RTXT=Ya"
if "!RECREATE!"=="0" set "RTXT=Tidak"
echo     !NEXTRA!    [!RTXT!]   Buat ulang tabel partisi   Ya atau Tidak
echo.
echo  PERINGATAN: Ya menghapus seluruh partisi pada Disk !TD!.
echo  Tidak mempertahankan GPT dan memerlukan partisi target bernomor sama.
call :ftr "Nomor Ubah   Enter Lanjut   B Kembali"
set "CH="
set /p CH= Pilihan ^>
if not defined CH goto :s4
if /i "!CH!"=="B" goto :s2
if "!CH!"=="!NEXTRA!" (
  if "!RECREATE!"=="1" (set RECREATE=0) else (set RECREATE=1)
  goto :s3
)
for /l %%i in (1,1,!N!) do if "!CH!"=="%%i" if "!PK_%%i!"=="data" (
  if "!SEL_%%i!"=="1" (set "SEL_%%i=0") else (set "SEL_%%i=1")
)
goto :s3

:s4
call :hdr "04 / Konfirmasi penghapusan"
echo  Disk !TD!   !TMODEL!   !TSIZE!
echo  PERINGATAN: Data pada Disk !TD! akan hilang.
if "!RECREATE!"=="1" (
  echo  Hapus    seluruh partisi dan GPT lama pada Disk !TD!.
) else (
  echo  Hapus    isi partisi yang dipilih pada Disk !TD!. GPT dipertahankan.
)
set "WRITELIST="
for /l %%i in (1,1,!N!) do (
  if "!SEL_%%i!"=="1" set "WRITELIST=!WRITELIST! !PL_%%i!,"
)
echo  Tulis    !WRITELIST!
echo  Jika input salah, kembali ke pemilihan partisi tanpa menulis data.
echo.
set "ANS="
set /p ANS= Ketik nama disk target persis ^>
if /i not "!ANS!"=="!TMODEL!" goto :s3
set "OK="
set /p OK= Ketik YA untuk memulai ^>
if /i not "!OK!"=="YA" goto :s3

:s5
call :hdr "05 / Pemulihan berlangsung"
echo  Disk !TD!   !TMODEL!   !TSIZE!
echo  Jangan matikan komputer atau lepaskan media pemulihan.
echo.
set LI=0
set "EFILET="
set "DP=%T%\apply.txt"
(echo select disk !TD!) >"%DP%"
if "!RECREATE!"=="1" (
  >>"%DP%" echo clean
  >>"%DP%" echo convert gpt
)
for /l %%i in (1,1,!N!) do (
  set "K=!PK_%%i!"
  set "PLET_%%i="
  if "!RECREATE!"=="1" (
    if "!K!"=="efi" (
      >>"%DP%" echo create partition efi size=!PS_%%i!
      >>"%DP%" echo format quick fs=fat32 label="EFI"
      >>"%DP%" echo assign letter=S
      set "EFILET=S"
    )
    if "!K!"=="msr" >>"%DP%" echo create partition msr size=!PS_%%i!
    if "!K!"=="data" call :mkdata %%i
    if "!K!"=="recovery" call :mkdata %%i
  ) else (
    if "!K!"=="efi" (
      >>"%DP%" echo select partition %%i
      >>"%DP%" echo assign letter=S noerr
      set "EFILET=S"
    )
    if "!K!"=="data" if "!SEL_%%i!"=="1" call :fmtdata %%i
    if "!K!"=="recovery" call :fmtdata %%i
  )
)
echo  Menyiapkan GPT dan partisi ...
diskpart /s "%DP%" >"%T%\apply.out" 2>&1
if errorlevel 1 (
  set "MSG=diskpart gagal menyiapkan Disk !TD!. Lihat X:\geassiso\tmp\apply.out"
  goto :fail
)
echo        Selesai
set "WINLET="
for /l %%i in (1,1,!N!) do (
  if defined PLET_%%i if not "!PW_%%i!"=="-" (
    set "DOIT=0"
    if "!PK_%%i!"=="recovery" set "DOIT=1"
    if "!PK_%%i!"=="data" if "!SEL_%%i!"=="1" set "DOIT=1"
    if "!DOIT!"=="1" (
      echo  Menulis !PL_%%i! ...
      dism /Apply-Image /ImageFile:"%MEDIA%\geassiso\!PW_%%i!" /Index:1 /ApplyDir:!PLET_%%i!:\
      if errorlevel 1 (
        set "MSG=dism gagal menulis !PL_%%i! dari !PW_%%i!."
        goto :fail
      )
      if exist !PLET_%%i!:\Windows\System32\config\SYSTEM set "WINLET=!PLET_%%i!"
    )
  )
)
if defined WINLET if defined EFILET (
  echo  Membuat berkas boot UEFI ...
  bcdboot !WINLET!:\Windows /s !EFILET!: /f UEFI
  if errorlevel 1 (
    set "MSG=bcdboot gagal membuat berkas boot."
    goto :fail
  )
)
rem ---- tandai partisi Recovery
(echo select disk !TD!) >"%T%\rec.txt"
set "HASREC=0"
for /l %%i in (1,1,!N!) do if "!PK_%%i!"=="recovery" (
  >>"%T%\rec.txt" echo select partition %%i
  >>"%T%\rec.txt" echo set id=!RECOVERY_GUID!
  >>"%T%\rec.txt" echo gpt attributes=0x8000000000000001
  >>"%T%\rec.txt" echo remove noerr
  set "HASREC=1"
)
if "!HASREC!"=="1" diskpart /s "%T%\rec.txt" >nul 2>&1

:done
call :hdr "06 / Selesai"
echo  Disk !TD!   !TMODEL!   !TSIZE!
echo  !IMGNAME! berhasil dipulihkan.
if defined WINLET (echo  Berkas boot UEFI dibuat.) else (echo  Tidak ada partisi Windows yang dipulihkan. Berkas boot tidak dibuat.)
echo  Lepaskan media pemulihan sebelum boot berikutnya.
call :ftr "Tekan tombol untuk reboot"
pause >nul
wpeutil reboot
exit /b 0

:fail
call :hdr "06 / Gagal"
echo  !MSG!
echo  Disk belum tentu siap untuk boot.
echo  Periksa SHA-256 ISO dan gunakan media yang terverifikasi.
call :ftr "Tekan tombol untuk reboot"
pause >nul
wpeutil reboot
exit /b 1

:mkdata
set "LBL=!PL_%1!"
call :nextlet
>>"%DP%" echo create partition primary size=!PS_%1!
>>"%DP%" echo format quick fs=ntfs label="!LBL!"
>>"%DP%" echo assign letter=!LET!
set "PLET_%1=!LET!"
exit /b

:fmtdata
set "LBL=!PL_%1!"
call :nextlet
>>"%DP%" echo select partition %1
>>"%DP%" echo format quick fs=ntfs label="!LBL!"
>>"%DP%" echo assign letter=!LET! noerr
set "PLET_%1=!LET!"
exit /b

:nextlet
set "LET=!POOL:~%LI%,1!"
set /a LI+=1
if /i "!LET!"=="%ML%" goto :nextlet
exit /b

:size
rem %1 = MB
set /a SG=%1/1024
set /a SR=(%1 %% 1024)*10/1024
if %1 GEQ 1024 (set "SIZETXT=!SG!,!SR! GB") else (set "SIZETXT=%1 MB")
call :pad "!SIZETXT!" 10
set "SIZETXT=!PADDED!"
exit /b

:pad
rem %1 = teks, %2 = lebar
set "PADDED=%~1                                        "
set "PADDED=!PADDED:~0,%2!"
exit /b

:hdr
cls
echo  Geass-ISO   /   Pemulihan UEFI                                      Windows PE
echo ================================================================================
echo.
echo  %~1
echo --------------------------------------------------------------------------------
exit /b

:ftr
echo.
echo --------------------------------------------------------------------------------
echo  %~1
exit /b
