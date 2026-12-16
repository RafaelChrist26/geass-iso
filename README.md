# Geass-ISO

Geass-ISO merekam partisi Windows dari sebuah disk menjadi satu ISO UEFI yang bisa dipakai untuk memulihkan komputer. Disk sumber hanya dibaca, tidak pernah ditulis.

Saat ISO dipakai, komputer boot ke Windows PE dan membuka menu pemulihan berbahasa Indonesia. Operator memilih disk target dan partisi mana yang dipulihkan (C:, D:, E:, dan seterusnya), lalu mengetik nama disk dan `YA` sebelum ada data yang ditulis.

## Status

| Sistem | Antarmuka | Perekaman ISO |
|---|---|---|
| Linux | ya | ya |
| Windows | ya | ya (belum diuji di Windows) |
| macOS | ya | belum |

Backend Windows sudah ditulis tetapi belum pernah dijalankan di komputer Windows. Anggap eksperimental. macOS hanya membuka antarmuka dan menolak merekam.

Yang belum tersedia di semua sistem: pemisahan ISO otomatis, penyisipan driver NVMe/RAID ke WinPE, dan penulisan ke USB (gunakan Rufus atau Ventoy).

## Pengaman

- ISO ditulis ke `nama.iso.partial` lalu diganti nama setelah lengkap. ISO lama tidak pernah dihapus oleh build yang gagal, dan ISO yang sudah ada tidak ditimpa tanpa `--overwrite`.
- Folder kerja dibuat unik di dalam `--work`. Isi `--work` yang sudah ada tidak disentuh.
- Setiap WIM diverifikasi (`wimlib-imagex verify`) sebelum masuk ISO. SHA-256 ISO ditulis ke `nama.iso.sha256`.
- Build ditolak bila tidak ada partisi data, atau bila partisi sumber sedang terpasang (Linux).
- Menu restore memeriksa semuanya sebelum menghapus apa pun: media pemulihan teridentifikasi, WIM ada dan terbaca, disk target cukup besar, huruf drive cukup. Pada mode "Tidak" (pertahankan GPT) nomor, jenis, dan ukuran partisi target dicocokkan dengan nomor asli di image.
- Uji boot lulus hanya bila skrip restore menulis `READY.TXT` ke disk uji QEMU. Bukan lagi heuristik warna layar.

## Batasan

- Disk sumber harus GPT dan UEFI. Partisi data harus NTFS.
- Image tidak melalui sysprep. Pakai pada komputer yang sama atau sejenis.
- Program yang terikat mesin, misalnya lisensi berbasis perangkat keras, tidak dijamin berjalan di komputer lain.
- Restore menimpa partisi yang dipilih. Data di partisi itu hilang.
- Media Windows (ISO resmi atau folder media) harus bertipe x64 dan berbuild sama atau lebih baru dari Windows di disk sumber. Isi Windows dan program tetap berasal dari disk Anda. Media hanya memberi Windows PE dan berkas boot.

## Kebutuhan di Linux

Alat yang dipanggil aplikasi: `wimlib-imagex`, `mkisofs` (genisoimage), `ntfscat` dan `ntfsls` (ntfs-3g), `lsblk`, `7z` (hanya jika media berupa ISO), serta `qemu-system-x86_64` dengan OVMF untuk uji boot.

Debian atau Ubuntu:

    sudo apt install wimtools genisoimage ntfs-3g p7zip-full qemu-system-x86 ovmf

Arch:

    sudo pacman -S wimlib cdrtools ntfs-3g p7zip qemu-desktop edk2-ovmf

Uji boot dilewati otomatis bila QEMU atau OVMF tidak ada, dan hasilnya ditandai "Dilewati".

## Kebutuhan di Windows

- Jalankan sebagai administrator. Aplikasi meminta UAC dan membuka ulang dirinya.
- `wimlib-imagex.exe` di folder `tools` di samping aplikasi, atau di PATH. Build rilis membawanya.
- `oscdimg.exe` dari Windows ADK (komponen Deployment Tools). Tanpanya ISO tidak bisa dibuat, karena alat itu tidak boleh didistribusikan ulang.
- QEMU untuk Windows bersifat opsional untuk uji boot. Tanpa akselerasi, uji boot lambat.
- Volume sumber direkam dari snapshot VSS (`--snapshot`), jadi C: yang sedang berjalan boleh dipakai. Simpan ISO di drive lain, bukan di volume sumber.
- Untuk ISO Windows resmi sebagai media, aplikasi memasangnya dengan `Mount-DiskImage`.

## Uji di Windows

`packaging/windows-check.ps1` menguji backend Windows tanpa menulis ke disk. Jalankan dari PowerShell administrator dan kirim `geass-iso-windows-report.txt`. Skrip menyamarkan nomor seri disk, nama pengguna, dan nama komputer.

## Menjalankan

Dari kode sumber (Python 3.9 atau lebih baru):

    python3 -m pip install -r requirements.txt
    python3 -m geassiso

Dari berkas eksekusi hasil build:

    ./Geass-ISO

Membaca partisi memerlukan hak akses root. Dari antarmuka, aplikasi meminta izin lewat `pkexec` dan tidak pernah meminta kata sandi. Antarmuka sendiri tidak berjalan sebagai root.

## Baris perintah

    geass-iso disks
    geass-iso detect --disk /dev/sdb
    geass-iso build --disk /dev/sdb --parts 3,4 --template /jalur/Win10.iso --out Hasil.iso --name LAB-07 --sha256

`--parts` berisi nomor partisi data. EFI, MSR, dan Recovery ikut otomatis. `detect` membaca versi Windows dari registri partisi.

## Build

PyInstaller tidak bisa lintas sistem, jadi jalankan di sistem tujuan:

    python3 -m pip install -e ".[dev]"
    sh packaging/build.sh

Hasil ada di `dist/`. Workflow GitHub Actions di `.github/workflows/` membangun ketiga sistem saat tag `v*` didorong.

## Uji

    python3 -m pytest

Uji otomatis mencakup pembaca disk, pemilihan partisi, rencana pemulihan, pembaca registri, pengaman build, dan GUI di tiga tema. Alur perekaman penuh dan uji boot QEMU memerlukan media Windows dan dijalankan manual.
