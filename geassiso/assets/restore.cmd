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
    set "PN_!N!=%%b"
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
set "MEDIAOPT=0"
(echo list volume) >"%T%\lv.txt"
diskpart /s "%T%\lv.txt" >"%T%\lv.out" 2>nul
for /f "usebackq delims=" %%l in ("%T%\lv.out") do (
  set "LN=%%l"
  if /i "!LN:~2,6!"=="Volume" if /i "!LN:~15,1!"=="%ML%" (
    set "LX=!LN:CD-ROM=#!"
    if not "!LX!"=="!LN!" set "MEDIAOPT=1"
  )
)
rem Pengait: bila disk media tidak diketahui dan media bukan CD/DVD/ISO, tolak sebelum menghapus apa pun.
set "MEDIAOK=1"
if "!MEDIADISK!"=="-" if "!MEDIAOPT!"=="0" set "MEDIAOK=0"
rem Uji otomatis: bila ada volume berisi GEASSPROBE.TXT (disk uji milik QEMU), tulis penanda siap di sana. Tidak berlaku pada komputer biasa.
for %%d in (C D E F G H I J K L M N O P Q R S T U V W Y Z) do if exist %%d:\GEASSPROBE.TXT (
  >%%d:\READY.TXT echo GEASSISO-READY !IMGNAME!
  fsutil volume dismount %%d: >nul 2>&1
)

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
    call :tomb %%d %%e
    set "DMB_!DN!=!MB!"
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
  set "TMB=!DMB_%%i!"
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
echo  Tidak: GPT dipertahankan, nomor dan jenis partisi target diperiksa.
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

:pre
call :hdr "04 / Pemeriksaan sebelum menulis"
echo  Belum ada data yang diubah.
echo.
if "!MEDIAOK!"=="0" (
  set "MSG=Disk media pemulihan tidak dapat dipastikan. Tidak ada data yang diubah."
  goto :fail
)
rem -- 1. WIM ada dan terbaca
set "BADWIM="
for /l %%i in (1,1,!N!) do (
  set "NEED=0"
  if "!PK_%%i!"=="recovery" set "NEED=1"
  if "!PK_%%i!"=="data" if "!SEL_%%i!"=="1" set "NEED=1"
  if "!PW_%%i!"=="-" set "NEED=0"
  if "!NEED!"=="1" (
    echo  Memeriksa !PW_%%i! ...
    if not exist "%MEDIA%\geassiso\!PW_%%i!" (
      set "BADWIM=!PW_%%i! tidak ditemukan"
    ) else (
      dism /Get-WimInfo /WimFile:"%MEDIA%\geassiso\!PW_%%i!" /Index:1 >nul 2>&1
      if errorlevel 1 set "BADWIM=!PW_%%i! rusak atau tidak terbaca"
    )
  )
)
if defined BADWIM (
  set "MSG=!BADWIM!. Tidak ada data yang diubah."
  goto :fail
)
rem -- 2. disk target cukup besar / partisi target cocok
if "!RECREATE!"=="1" (
  set /a NEEDMB=8
  for /l %%i in (1,1,!N!) do set /a NEEDMB+=!PS_%%i!
  if !NEEDMB! GTR !TMB! (
    set "MSG=Disk target terlalu kecil: butuh !NEEDMB! MB, tersedia !TMB! MB. Tidak ada data yang diubah."
    goto :fail
  )
) else (
  (echo select disk !TD! & echo list partition) >"%T%\lp.txt"
  diskpart /s "%T%\lp.txt" >"%T%\lp.out" 2>nul
  for /f "usebackq tokens=1,2,3,4,5" %%a in ("%T%\lp.out") do if "%%a"=="Partition" if not "%%b"=="###" (
    set "TT_%%b=%%c"
    call :tomb %%d %%e
    set "TS_%%b=!MB!"
  )
  for /l %%i in (1,1,!N!) do (
    set "CHK=0"
    if "!PK_%%i!"=="efi" set "CHK=1"
    if "!PK_%%i!"=="recovery" set "CHK=1"
    if "!PK_%%i!"=="data" if "!SEL_%%i!"=="1" set "CHK=1"
    if "!CHK!"=="1" (
      set "WANT=Primary"
      if "!PK_%%i!"=="efi" set "WANT=System"
      if "!PK_%%i!"=="recovery" set "WANT=Recovery"
      set "PNN=!PN_%%i!"
      if not defined TT_!PNN! (
        set "MSG=Disk target tidak punya partisi !PNN! (!PL_%%i!). Tidak ada data yang diubah."
        goto :fail
      )
      call set "GOT=%%TT_!PNN!%%"
      call set "GOTMB=%%TS_!PNN!%%"
      if /i not "!GOT!"=="!WANT!" (
        set "MSG=Partisi !PNN! di target berjenis !GOT!, seharusnya !WANT! (!PL_%%i!). Tidak ada data yang diubah."
        goto :fail
      )
      set /a MINMB=!PS_%%i!*9/10
      if !GOTMB! LSS !MINMB! (
        set "MSG=Partisi !PNN! di target hanya !GOTMB! MB, butuh sekitar !PS_%%i! MB. Tidak ada data yang diubah."
        goto :fail
      )
    )
  )
)
rem -- 3. huruf drive cukup
set "DRIVES="
for /f "tokens=1,*" %%a in ('fsutil fsinfo drives 2^>nul') do set "DRIVES=%%b"
set LI=0
set /a NEEDLET=1
for /l %%i in (1,1,!N!) do (
  if "!PK_%%i!"=="data" set /a NEEDLET+=1
  if "!PK_%%i!"=="recovery" set /a NEEDLET+=1
)
set FREELET=0
for /l %%k in (0,1,10) do (
  set "CL=!POOL:~%%k,1!"
  call :isused "!CL!"
  if /i not "!CL!"=="%ML%" if "!USED!"=="0" set /a FREELET+=1
)
if !FREELET! LSS !NEEDLET! (
  set "MSG=Huruf drive kosong tidak cukup. Tidak ada data yang diubah."
  goto :fail
)
echo  Semua pemeriksaan lulus.

:s5
call :hdr "05 / Pemulihan berlangsung"
echo  Disk !TD!   !TMODEL!   !TSIZE!
echo  Jangan matikan komputer atau lepaskan media pemulihan.
echo.
set LI=0
set "EFILET="
for /l %%i in (1,1,!N!) do (
  if "!RECREATE!"=="1" (set "TPN_%%i=%%i") else (set "TPN_%%i=!PN_%%i!")
)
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
      call :nextlet
      >>"%DP%" echo create partition efi size=!PS_%%i!
      >>"%DP%" echo format quick fs=fat32 label="EFI"
      >>"%DP%" echo assign letter=!LET!
      set "EFILET=!LET!"
    )
    if "!K!"=="msr" >>"%DP%" echo create partition msr size=!PS_%%i!
    if "!K!"=="data" call :mkdata %%i
    if "!K!"=="recovery" call :mkdata %%i
  ) else (
    if "!K!"=="efi" (
      call :nextlet
      >>"%DP%" echo select partition !TPN_%%i!
      >>"%DP%" echo assign letter=!LET! noerr
      set "EFILET=!LET!"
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
rem ---- tandai partisi Recovery
(echo select disk !TD!) >"%T%\rec.txt"
set "HASREC=0"
for /l %%i in (1,1,!N!) do if "!PK_%%i!"=="recovery" (
  >>"%T%\rec.txt" echo select partition !TPN_%%i!
  >>"%T%\rec.txt" echo set id=!RECOVERY_GUID!
  >>"%T%\rec.txt" echo gpt attributes=0x8000000000000001
  >>"%T%\rec.txt" echo remove noerr
  set "HASREC=1"
)
if "!HASREC!"=="1" diskpart /s "%T%\rec.txt" >nul 2>&1

if defined WINLET if defined EFILET (
  echo  Membuat berkas boot UEFI ...
  bcdboot !WINLET!:\Windows /s !EFILET!: /f UEFI
  if errorlevel 1 (
    set "MSG=bcdboot gagal membuat berkas boot."
    goto :fail
  )
)
:done
call :hdr "06 / Selesai"
echo  Disk !TD!   !TMODEL!   !TSIZE!
echo  !IMGNAME! berhasil dipulihkan.
if defined WINLET (echo  Berkas boot UEFI dibuat.) else (echo  Tidak ada partisi Windows yang dipulihkan. Berkas boot tidak dibuat.)
echo  Lepaskan media pemulihan sebelum boot berikutnya.
call :ftr "Tekan tombol untuk reboot"
pause >nul
wpeutil reboot
exit 0

:fail
call :hdr "06 / Gagal"
echo  !MSG!
echo  Periksa SHA-256 ISO dan gunakan media yang terverifikasi.
echo  Tanpa kalimat "Tidak ada data yang diubah", disk mungkin belum bisa boot.
call :ftr "Tekan tombol untuk reboot"
pause >nul
wpeutil reboot
exit 1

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
>>"%DP%" echo select partition !TPN_%1!
>>"%DP%" echo format quick fs=ntfs label="!LBL!"
>>"%DP%" echo assign letter=!LET! noerr
set "PLET_%1=!LET!"
exit /b

:nextlet
set "LET=!POOL:~%LI%,1!"
set /a LI+=1
if "!LET!"=="" (
  set "MSG=Huruf drive kosong habis."
  goto :fail
)
if /i "!LET!"=="%ML%" goto :nextlet
call :isused "!LET!"
if "!USED!"=="1" goto :nextlet
exit /b

:isused
rem %1 = huruf. USED=1 bila huruf itu sudah dipakai volume lain (daftar dari fsutil).
set "USED=0"
for %%D in (!DRIVES!) do if /i "%%D"=="%~1:\" set "USED=1"
exit /b

:tomb
rem %1 angka, %2 satuan (B KB MB GB TB) -> MB di variabel MB
set "MB=0"
if /i "%2"=="KB" set /a MB=%1/1024
if /i "%2"=="MB" set /a MB=%1
if /i "%2"=="GB" set /a MB=%1*1024
if /i "%2"=="TB" set /a MB=%1*1048576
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
