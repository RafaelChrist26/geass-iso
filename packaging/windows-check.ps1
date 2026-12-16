<#
Geass-ISO: skrip uji Windows. Hanya baca.

Yang dilakukan:
  - membaca daftar disk dengan perintah PowerShell yang sama dengan aplikasi
  - menguji wimlib (capture --snapshot, --config, update) pada folder kecil buatan skrip
  - menguji oscdimg dan Mount-DiskImage pada ISO kecil buatan skrip
  - membaca versi Windows dari registri
  - bila Geass-ISO.exe ada, menjalankan: --version, disks, detect, build --dry-run

Yang TIDAK dilakukan: menulis ke disk mana pun, mengubah partisi, atau merekam disk sungguhan.
Berkas sementara dibuat di %TEMP%\geassiso-check-* dan dihapus di akhir.

Cara pakai (PowerShell sebagai administrator):
  Set-ExecutionPolicy -Scope Process Bypass
  .\windows-check.ps1
  .\windows-check.ps1 -GeassExe C:\jalur\Geass-ISO.exe -ToolsDir C:\jalur\tools

Hasil: geass-iso-windows-report.txt di folder skrip. Kirim berkas itu.
Nomor seri disk, nama pengguna, dan nama komputer disamarkan di laporan.
#>
param(
    [string]$GeassExe = "",
    [string]$ToolsDir = ""
)

$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$report = Join-Path $here 'geass-iso-windows-report.txt'
Set-Content -Path $report -Value '' -Encoding UTF8

$script:pass = 0; $script:fail = 0; $script:skip = 0
$script:serials = @()

function Mask([string]$t) {
    if ($null -eq $t) { return '' }
    foreach ($s in $script:serials) { if ($s -and $s.Length -ge 6) { $t = $t.Replace($s, '<serial>') } }
    if ($env:USERNAME) { $t = $t -replace ('(?<=[\\/])' + [regex]::Escape($env:USERNAME) + '(?=[\\/])'), '<user>' }
    if ($env:COMPUTERNAME) { $t = $t -replace [regex]::Escape($env:COMPUTERNAME), '<host>' }
    return $t
}
function Log([string]$t) {
    $m = Mask $t
    Write-Host $m
    Add-Content -Path $report -Value $m -Encoding UTF8
}
function Result([string]$name, [string]$status, [string]$detail) {
    switch ($status) { 'PASS' { $script:pass++ } 'FAIL' { $script:fail++ } default { $script:skip++ } }
    Log ("[{0}] {1}" -f $status, $name)
    if ($detail) { foreach ($l in ($detail -split "`r?`n")) { if ($l.Trim()) { Log ("       " + $l) } } }
}
function Head([string]$t) { Log ''; Log ('=== ' + $t + ' ==='); }
function Run-Native([string]$exe, [string[]]$argv, [string]$stdin) {
    # Mengembalikan @{Code=; Out=}. Tangkap stdout+stderr.
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $exe
    $psi.Arguments = ($argv | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join ' '
    $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true
    $psi.RedirectStandardInput = ($null -ne $stdin)
    $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
    $p = [System.Diagnostics.Process]::Start($psi)
    if ($null -ne $stdin) { $p.StandardInput.Write($stdin); $p.StandardInput.Close() }
    $so = $p.StandardOutput.ReadToEndAsync(); $se = $p.StandardError.ReadToEndAsync()
    $p.WaitForExit()
    return @{ Code = $p.ExitCode; Out = ($so.Result + $se.Result) }
}
function Find-Tool([string[]]$names, [string[]]$extra) {
    $dirs = @()
    if ($ToolsDir) { $dirs += $ToolsDir }
    $dirs += (Join-Path $here 'tools'), (Join-Path (Split-Path -Parent $here) 'tools')
    foreach ($n in $names) {
        foreach ($d in $dirs) { $p = Join-Path $d $n; if (Test-Path $p) { return $p } }
        $c = Get-Command $n -ErrorAction SilentlyContinue
        if ($c) { return $c.Source }
        # Cari di semua subfolder di bawah folder skrip (hasil ekstrak zip sering bersarang).
        $f = Get-ChildItem -Path $here -Recurse -Depth 4 -Filter $n -File -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($f) { return $f.FullName }
    }
    foreach ($p in $extra) { if ($p -and (Test-Path $p)) { return $p } }
    return $null
}

Log 'Geass-ISO windows-check 2'
Log ('Waktu: ' + (Get-Date -Format 's'))

# ---------------------------------------------------------------- 1. lingkungan
Head '1. Lingkungan'
$os = Get-CimInstance Win32_OperatingSystem
Log ("Windows: {0} build {1}" -f $os.Caption, $os.BuildNumber)
Log ("PowerShell: {0}" -f $PSVersionTable.PSVersion)
Log ("Arsitektur: {0}" -f $env:PROCESSOR_ARCHITECTURE)
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) { Result 'Berjalan sebagai administrator' 'PASS' '' }
else { Result 'Berjalan sebagai administrator' 'FAIL' 'Buka PowerShell dengan Run as administrator. Uji VSS dan daftar disk memerlukannya.' }

$tmp = Join-Path $env:TEMP ('geassiso-check-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $tmp | Out-Null
$mounted = $null

try {
    # ------------------------------------------------------------ 2. daftar disk
    Head '2. Daftar disk (perintah yang sama dengan aplikasi)'
    $psList = @'
$ErrorActionPreference='Stop'
$r = foreach ($d in Get-Disk) {
  $parts = foreach ($p in (Get-Partition -DiskNumber $d.Number -ErrorAction SilentlyContinue)) {
    $v = $null
    try { $v = $p | Get-Volume -ErrorAction Stop } catch {}
    [pscustomobject]@{
      Number=[int]$p.PartitionNumber; GptType=[string]$p.GptType; Size=[int64]$p.Size; Offset=[int64]$p.Offset
      Letter=[string]$p.DriveLetter; FS=[string]$v.FileSystem; Label=[string]$v.FileSystemLabel
      Remaining=$(if ($v) { [int64]$v.SizeRemaining } else { -1 }); VolumeId=[string]$v.UniqueId; Guid=[string]$p.Guid
    }
  }
  [pscustomobject]@{ Number=[int]$d.Number; Model=[string]$d.FriendlyName; Serial=([string]$d.SerialNumber).Trim()
    Size=[int64]$d.Size; Style=[string]$d.PartitionStyle; Partitions=@($parts) }
}
ConvertTo-Json -InputObject @($r) -Depth 5 -Compress
'@
    $diskJson = $null
    try {
        $raw = powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command $psList 2>&1 | Out-String
        $diskJson = $raw.Trim() | ConvertFrom-Json
        $list = @($diskJson)
        foreach ($d in $list) { if ($d.Serial) { $script:serials += $d.Serial } }
        $lines = @()
        foreach ($d in $list) {
            $lines += ("Disk {0}: {1}, {2:N1} GB, {3}, {4} partisi" -f $d.Number, $d.Model, ($d.Size / 1GB), $d.Style, @($d.Partitions).Count)
            foreach ($p in @($d.Partitions)) {
                $lines += ("    #{0} tipe={1} huruf='{2}' fs={3} ukuran={4:N2} GB sisa={5} volid={6}" -f $p.Number, $p.GptType, $p.Letter, $p.FS, ($p.Size / 1GB), $p.Remaining, $(if ($p.VolumeId) { 'ada' } else { 'kosong' }))
            }
        }
        Result 'Get-Disk/Get-Partition/Get-Volume menghasilkan JSON' 'PASS' ($lines -join "`n")
        Log '--- JSON mentah (disamarkan) ---'
        Log $raw.Trim()
    } catch {
        Result 'Get-Disk/Get-Partition/Get-Volume menghasilkan JSON' 'FAIL' ($_ | Out-String)
    }

    # ------------------------------------------------------------ 3. alat
    Head '3. Alat eksternal'
    $wim = Find-Tool @('wimlib-imagex.exe') @()
    $adk = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10\Assessment and Deployment Kit'
    $osc = Find-Tool @('oscdimg.exe') @((Join-Path $adk 'Deployment Tools\amd64\Oscdimg\oscdimg.exe'))
    $qemu = Find-Tool @('qemu-system-x86_64.exe') @((Join-Path $env:ProgramFiles 'qemu\qemu-system-x86_64.exe'))
    $efi = Join-Path $adk 'Windows Preinstallation Environment\amd64\Media\EFI\Microsoft\boot\efisys_noprompt.bin'
    if ($wim) { Result 'wimlib-imagex.exe' 'PASS' $wim } else { Result 'wimlib-imagex.exe' 'FAIL' 'Taruh di folder tools di samping skrip, atau pakai -ToolsDir.' }
    if ($osc) { Result 'oscdimg.exe' 'PASS' $osc } else { Result 'oscdimg.exe' 'FAIL' 'Pasang Windows ADK, komponen Deployment Tools.' }
    if ($qemu) { Result 'qemu-system-x86_64.exe (opsional)' 'PASS' $qemu } else { Result 'qemu-system-x86_64.exe (opsional)' 'SKIP' 'Tidak ada. Uji boot akan dilewati.' }
    if (Test-Path $efi) { Result 'efisys_noprompt.bin dari ADK WinPE' 'PASS' $efi } else { Result 'efisys_noprompt.bin dari ADK WinPE' 'SKIP' 'Tidak ada. Uji oscdimg dengan boot dilewati.' }

    # ------------------------------------------------------------ 4. wimlib
    Head '4. wimlib: capture --snapshot, --config, update'
    if (-not $wim) { Result 'Uji wimlib' 'SKIP' 'wimlib-imagex.exe tidak ditemukan.' }
    else {
        $v = Run-Native $wim @('--version') $null
        Result 'wimlib-imagex --version' $(if ($v.Code -eq 0) { 'PASS' } else { 'FAIL' }) $v.Out.Trim()

        $src = Join-Path $tmp 'src'
        New-Item -ItemType Directory -Path (Join-Path $src 'sub') -Force | Out-Null
        Set-Content (Join-Path $src 'a.txt') 'halo' -Encoding ASCII
        Set-Content (Join-Path $src 'sub\b.txt') 'dunia' -Encoding ASCII
        Set-Content (Join-Path $src 'hiberfil.sys') 'harus dikecualikan' -Encoding ASCII
        $conf = Join-Path $tmp 'excl.conf'
        Set-Content $conf "[ExclusionList]`r`nhiberfil.sys`r`npagefile.sys`r`nswapfile.sys`r`n`"System Volume Information`"`r`n`$Recycle.Bin`r`n`$WinREAgent`r`n" -Encoding ASCII
        $wimfile = Join-Path $tmp 't.wim'

        $c = Run-Native $wim @('capture', $src, $wimfile, 'ujian', '--compress=LZX', "--config=$conf", '--snapshot') $null
        $tail = ($c.Out -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -Last 4) -join "`n"
        Result 'capture --snapshot --config' $(if ($c.Code -eq 0 -and (Test-Path $wimfile)) { 'PASS' } else { 'FAIL' }) ("kode={0}`n{1}" -f $c.Code, $tail)
        if ($c.Code -ne 0) {
            $c2 = Run-Native $wim @('capture', $src, (Join-Path $tmp 't2.wim'), 'ujian', '--compress=LZX', "--config=$conf") $null
            Result 'capture tanpa --snapshot (pembanding)' $(if ($c2.Code -eq 0) { 'PASS' } else { 'FAIL' }) ("kode={0}" -f $c2.Code)
        }
        if (Test-Path $wimfile) {
            $d1 = (Run-Native $wim @('dir', $wimfile, '1') $null).Out
            $okExcl = ($d1 -match 'a\.txt') -and ($d1 -match 'b\.txt') -and ($d1 -notmatch 'hiberfil')
            Result 'config mengecualikan hiberfil.sys' $(if ($okExcl) { 'PASS' } else { 'FAIL' }) $d1.Trim()

            $extra = Join-Path $tmp 'tambahan.txt'
            Set-Content $extra 'x' -Encoding ASCII
            $cmds = 'add "{0}" /Windows/System32/winpeshl.ini' -f ($extra -replace '\\', '/')
            $u = Run-Native $wim @('update', $wimfile, '1') ($cmds + "`n")
            $d2 = (Run-Native $wim @('dir', $wimfile, '1') $null).Out
            Result 'update dengan path bergaris miring' $(if ($u.Code -eq 0 -and $d2 -match 'winpeshl\.ini') { 'PASS' } else { 'FAIL' }) ("kode={0}`n{1}" -f $u.Code, ($u.Out.Trim()))
        }
    }

    # ------------------------------------------------------------ 5. oscdimg + 6. Mount-DiskImage
    Head '5. oscdimg dan Mount-DiskImage'
    $tree = Join-Path $tmp 'tree'
    New-Item -ItemType Directory -Path (Join-Path $tree 'efi\microsoft\boot') -Force | Out-Null
    Set-Content (Join-Path $tree 'bootmgr.efi') 'contoh' -Encoding ASCII
    Set-Content (Join-Path $tree 'sources.txt') 'isi uji' -Encoding ASCII
    $iso = Join-Path $tmp 'uji.iso'
    if (-not $osc) { Result 'oscdimg UDF' 'SKIP' 'oscdimg.exe tidak ada.' }
    else {
        $o = Run-Native $osc @('-m', '-u2', '-udfver102', '-lGEASSTEST', $tree, $iso) $null
        $oscOk = ($o.Code -eq 0 -and (Test-Path $iso))
        Result 'oscdimg -m -u2 -udfver102' $(if ($oscOk) { 'PASS' } else { 'FAIL' }) ("kode={0}`n{1}" -f $o.Code, (($o.Out -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -Last 3) -join "`n"))
        if ((Test-Path $efi) -and $oscOk) {
            Copy-Item $efi (Join-Path $tree 'efi\microsoft\boot\efisys_noprompt.bin')
            $iso2 = Join-Path $tmp 'uji-boot.iso'
            $bd = '-bootdata:1#pEF,e,b' + (Join-Path $tree 'efi\microsoft\boot\efisys_noprompt.bin')
            $o2 = Run-Native $osc @('-m', '-u2', '-udfver102', '-lGEASSTEST', $bd, $tree, $iso2) $null
            Result 'oscdimg dengan -bootdata (UEFI)' $(if ($o2.Code -eq 0 -and (Test-Path $iso2)) { 'PASS' } else { 'FAIL' }) ("kode={0}`n{1}" -f $o2.Code, (($o2.Out -split "`r?`n" | Where-Object { $_.Trim() } | Select-Object -Last 3) -join "`n"))
        }
        if ($oscOk) {
            try {
                $mounted = Mount-DiskImage -ImagePath $iso -PassThru -ErrorAction Stop
                $letter = ($mounted | Get-Volume).DriveLetter
                $readOk = $letter -and (Test-Path ("{0}:\bootmgr.efi" -f $letter))
                Result 'Mount-DiskImage dan baca berkas' $(if ($readOk) { 'PASS' } else { 'FAIL' }) ("huruf drive: '{0}'" -f $letter)
            } catch {
                Result 'Mount-DiskImage dan baca berkas' 'FAIL' ($_ | Out-String)
            } finally {
                if ($mounted) { Dismount-DiskImage -ImagePath $iso | Out-Null; $mounted = $null }
            }
        }
    }

    # ------------------------------------------------------------ 7. registri
    Head '6. Versi Windows dari registri'
    try {
        $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
        $txt = "ProductName=$($cv.ProductName)`nEditionID=$($cv.EditionID)`nDisplayVersion=$($cv.DisplayVersion)`nCurrentBuild=$($cv.CurrentBuild)`nUBR=$($cv.UBR)"
        Result 'Registri CurrentVersion' 'PASS' $txt
    } catch { Result 'Registri CurrentVersion' 'FAIL' ($_ | Out-String) }

    # ------------------------------------------------------------ 8. Geass-ISO.exe
    Head '7. Geass-ISO.exe'
    if (-not $GeassExe) {
        foreach ($c in @((Join-Path $here 'Geass-ISO.exe'), (Join-Path (Split-Path -Parent $here) 'dist\Geass-ISO.exe'))) { if (Test-Path $c) { $GeassExe = $c; break } }
    }
    if (-not $GeassExe -or -not (Test-Path $GeassExe)) { Result 'Geass-ISO.exe' 'SKIP' 'Tidak ditemukan. Pakai -GeassExe jalur\Geass-ISO.exe untuk menguji aplikasi.' }
    else {
        $r = Run-Native $GeassExe @('--version') $null
        Result 'Geass-ISO.exe --version' $(if ($r.Code -eq 0) { 'PASS' } else { 'FAIL' }) $r.Out.Trim()
        $r = Run-Native $GeassExe @('disks') $null
        Result 'Geass-ISO.exe disks' $(if ($r.Code -eq 0 -and $r.Out.Trim()) { 'PASS' } else { 'FAIL' }) ("kode={0}`n{1}" -f $r.Code, $r.Out.Trim())
        foreach ($d in @($diskJson)) {
            if ("$($d.Style)".ToUpper() -ne 'GPT') { continue }
            $dev = '\\.\PhysicalDrive' + $d.Number
            $r = Run-Native $GeassExe @('detect', '--disk', $dev) $null
            Result "Geass-ISO.exe detect --disk $dev" $(if ($r.Code -eq 0) { 'PASS' } else { 'FAIL' }) ("kode={0}`n{1}" -f $r.Code, $r.Out.Trim())
            $nt = @(@($d.Partitions) | Where-Object { $_.FS -eq 'NTFS' -and $_.Letter } | ForEach-Object { $_.Number })
            if ($nt.Count -gt 0) {
                $r = Run-Native $GeassExe @('build', '--disk', $dev, '--parts', ($nt -join ','), '--template', $tmp, '--out', (Join-Path $tmp 'x.iso'), '--dry-run') $null
                Result "Geass-ISO.exe build --dry-run ($dev)" $(if ($r.Code -eq 0) { 'PASS' } else { 'FAIL' }) ("kode={0}`n{1}" -f $r.Code, $r.Out.Trim())
            }
        }
    }
}
finally {
    if ($mounted) { try { Dismount-DiskImage -ImagePath $iso | Out-Null } catch {} }
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}

Head 'Ringkasan'
Log ("PASS={0}  FAIL={1}  SKIP={2}" -f $script:pass, $script:fail, $script:skip)
Log ''
Log ('Laporan: ' + $report)
Write-Host 'Kirim berkas laporan di atas ke Claude.'
