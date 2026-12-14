# BTB Smart School
BTB Smart School untuk SMA Swasta Bintang Timur 1 Balige. Fondasi lokal, **Admin Platform**, **Materi (tahap 2)**, **Tugas (tahap 3)**, **Perpustakaan (tahap 4)**, **Kurikulum/LMS (tahap 5)** dan **BK (tahap 8, didahulukan)** berfungsi dan diuji teknis lokal. Pembaruan visual memakai komponen bersama pada portal, pengelolaan dan seluruh keluarga halaman modul. Ujian belum tersedia. Akses wali untuk BK sudah tersedia melalui relasi aktif terverifikasi; Portal Wali umum masih tahap 9. Bukti dan batas pengujian berada di `docs/PROJECT_STATE.md`; ini belum penerimaan sekolah atau kesiapan produksi. Kurikulum/LMS tahap 5 tersedia sesuai penugasan/mandat; AI tetap paling akhir sesudah inti diterima.

Aturan visual terbaru menghapus aksen garis atas/sisi kartu dan informasi serta bingkai/garis biru pada navigasi aktif, termasuk saat hover. Permukaan memakai border abu-abu netral tipis (`border #E2E8F0`) dan bayangan lembut; navigasi aktif memakai teks/latar sky tanpa bingkai. Fokus keyboard tetap biru 3 px, validasi/status tetap jelas. Berlaku juga untuk halaman berikutnya; lihat dokumen desain dan `scripts/visual_audit.cjs --decorations` untuk audit lintas modul/keadaan tanpa menulis data bisnis.
## Menjalankan lokal melalui PowerShell

Prasyarat: Git dan Docker Desktop dengan engine Linux aktif. Dokumentasi resmi Docker mensyaratkan WSL 2.1.5+ untuk backend WSL2, Windows yang didukung, serta virtualisasi aktif. Pada mesin pengujian tersedia Docker Desktop 4.98.0, Engine 29.9.2, Compose 5.6.1 dan WSL 2.6.3. Tidak perlu memasang Python atau Node pada host untuk menjalankan aplikasi.

```powershell
Set-Location D:\btb-smart-sch
docker version
# Jalankan hanya jika .env belum ada; skrip menolak menimpa konfigurasi.
.\scripts\setup_local.ps1
docker compose config --quiet
docker compose build
docker compose up -d --wait db
docker compose run --rm web python manage.py migrate --noinput
docker compose run --rm web python manage.py setup_roles
docker compose run --rm web python manage.py createsuperuser
docker compose up -d --wait web
```

`createsuperuser` meminta identitas dan sandi secara interaktif. Gunakan akun ini untuk penyiapan/pemulihan teknis. Untuk akun kerja harian, buat akun dari pengelolaan, lalu berikan peran **Operator akun** dan status staf melalui superuser. Operator harian hanya dapat membuat/mengubah akun biasa dengan peran Guru/Siswa dan data induk; tidak dapat mengubah akun istimewa, mengatur permission bebas, atau menghapus data. Penetapan kewenangan nyata sekolah tetap perlu konfirmasi.

Buka [halaman masuk lokal](http://127.0.0.1:8000/masuk/), [portal](http://127.0.0.1:8000/portal/) dan [pengelolaan](http://127.0.0.1:8000/kelola/). Pemeriksaan koneksi database berada di [readiness](http://127.0.0.1:8000/health/ready/). Migrasi dijalankan eksplisit sebelum membuka web; readiness hanya memeriksa koneksi database.

Kode aplikasi disalin ke image. Setelah mengubah kode, jalankan `docker compose build`, terapkan migrasi yang baru, lalu `docker compose up -d --wait web`. Database tidak memiliki port host. Volume `postgres_data` dan `private_media` bertahan setelah restart atau `docker compose down`; jangan memakai `down -v` untuk pemulihan rutin. Lampiran hanya diunduh melalui pemeriksaan izin; tidak ada rute media publik.

## Memperbarui instalasi lokal yang sudah ada

```powershell
docker compose build
docker compose run --rm web python manage.py migrate --noinput
docker compose run --rm web python manage.py setup_roles
docker compose up -d --wait web
```

Image aplikasi sekarang `btb-smart-sch-web:stage5`. Migrasi hanya menambahkan tabel modul yang belum diterapkan, termasuk BK; akun, akademik, materi, tugas, nilai, pinjaman, berkas, bukti dan riwayat lama tetap dipakai. Surat BK memakai ReportLab 5.1.0 beserta dua transitif terkunci; tujuh pin lama dipertahankan. Konfigurasi baru memiliki default pengembangan sehingga `.env` lama tetap dapat digunakan. Jangan menjalankan ulang setup lokal di atas `.env` yang sudah ada. Untuk BK, muat sumber yang ditinjau melalui langkah di bawah; sumber tidak masuk image.

## Admin Platform

Masuk melalui portal, lalu pilih **Kelola akun dan data** untuk membuka `/kelola/`. Ini memakai Django admin yang sama dengan operator. Ringkasan menghitung akun aktif, keanggotaan aktif dan penugasan aktif dari database saat halaman dibuka.

- **Operator akun:** mengelola akun biasa Guru/Siswa dan seluruh data induk akademik minimal.
- **Admin Platform:** kewenangan data induk yang sama; dapat membuat/memperbarui/mengaktifkan/menonaktifkan akun biasa serta menetapkan Guru, Siswa, Operator dan Pustakawan. Status staf untuk Operator ditentukan server, bukan dari POST pengguna. Pustakawan cukup memakai peran tersebut, tanpa status staf/superuser; pengelolaannya melalui modul Perpustakaan.
- Admin Platform tidak dapat mengubah dirinya sendiri, akun Admin Platform lain, superuser, akun berizin langsung atau akun dengan peran di luar cakupannya. Flag superuser dan permission bebas tidak dapat diberikan. Akses konseling, jawaban dan perubahan nilai tidak otomatis diberikan oleh peran administratif.
- Pemberian Admin Platform/peran sensitif hanya melalui superuser teknis pada perubahan akun beralasan di pengelolaan; status staf diperlukan untuk akses pengelolaan. Jangan menjadikan superuser akun harian. Perubahan mencatat aktor, waktu, alasan, peran/status/izin sebelum dan sesudah, tanpa nilai sandi. Perubahan permission Group juga beralasan dan tercatat pada riwayat Group.
- Pengelola aktif terakhir **untuk masing-masing peran Operator dan Admin Platform yang sudah digunakan** tidak dapat dinonaktifkan, kehilangan status staf atau kehilangan perannya melalui pengelolaan. Siapkan pengganti terlebih dahulu. Transaksi mengunci peran pengelola agar dua perubahan bersamaan tetap menyisakan satu akun. Penghapusan akun/Group melalui admin dinonaktifkan; nama peran bawaan terkunci. Perlindungan ini untuk jalur aplikasi, bukan larangan bagi DBA melakukan SQL manual.

Data induk meliputi tahun ajaran, semester, kelas, mapel, profil siswa, keanggotaan kelas dan penugasan guru. Identitas relasi historis tetap terkunci; akhiri keanggotaan/penugasan lama dengan status nonaktif lalu buat relasi baru. Kewenangan ini adalah batas implementasi yang diminta pemilik, bukan pengesahan mandat akun nyata sekolah.

Akun `demo.admin` telah dibuat aktif pada lokal, dengan peran Admin Platform, status staf dan **tanpa superuser/izin langsung**. Untuk memastikan hanya akun tersebut pada lingkungan demo lain:

```powershell
docker compose run --rm web python manage.py seed_demo --account demo.admin
```

Perintah meminta sandi hanya untuk akun baru, tidak mereset sandi/status/peran akun lama dan tidak memuat ulang data akademik. Jika akun demo yang sudah ada nonaktif atau perannya berbeda, periksa melalui petugas teknis; seed tidak memperbaiki haknya secara diam-diam.

Pada mesin lokal sesi ini, lihat sandi sintetis yang tersimpan dengan PowerShell berikut. Nilainya tidak ditulis dalam README/source/Git:

```powershell
Set-Location D:\btb-smart-sch
(Get-Content -LiteralPath '.env.demo' -Raw).Trim() -replace '^DEMO_PASSWORD=', ''
# Jika ingin menetapkan sandi baru, masukkan dua kali saat diminta:
docker compose exec web python manage.py changepassword demo.admin
```

Setelah sandi akun diubah sendiri, sandi lama pada berkas tidak lagi berlaku untuk akun itu. Masuk di [halaman login](http://127.0.0.1:8000/masuk/) sebagai `demo.admin`, lalu buka [pengelolaan](http://127.0.0.1:8000/kelola/).

## BK, tata tertib dan buku pribadi — tahap 8 didahulukan

Buka [BK](http://127.0.0.1:8000/bk/) setelah login. Modul memakai identitas bersama, mandat per kelas/siswa dan berkas privat. Guru BK, siswa dan Orang Tua memperoleh tampilan sesuai izin. Admin Platform/superuser tidak otomatis membaca kasus/konseling. Tata tertib dan 66 klasifikasi mengikuti PDF sumber; tidak ada poin fiktif untuk kelompok A, reset poin atau sanksi otomatis.

### Dua akun demo BK

| Akun aktif | Akses demo |
|---|---|
| `demo.orangtua` | Langsung terhubung ke `demo.siswa.a`: skor yang disetujui dan kotak masuk/PDF yang ditujukan kepadanya |
| `demo.bk` | Verifikasi laporan, pembinaan/koreksi, persetujuan tampilan skor, relasi Orang Tua, peninjauan manual, penyiapan/pengesahan/penarikan surat sesuai mandat sintetis |

`demo.orangtua` adalah akun lama `demo.ibu` yang diganti nama, tetap **ID 18 dan sandi yang sama**. Relasi A / ID 1 dan penerima surat lama dipertahankan. Relasi B dan relasi pengganti diakhiri dengan audit. `demo.wali`, `demo.wali.lain` dan `demo.bk.penyetuju` dinonaktifkan; surat, identitas pelaku dan jejaknya tidak dihapus atau dipindahkan. Jika dua nama akun Orang Tua sama-sama tersedia dan memiliki riwayat, penyesuaian berhenti untuk pemeriksaan kepemilikan, tanpa penggabungan otomatis.

Sandi mengikuti `.env.demo` yang hanya tersedia secara lokal (diabaikan Git). Untuk menetapkan sandi baru secara interaktif di PowerShell:

```powershell
docker compose exec web python manage.py changepassword demo.orangtua
docker compose exec web python manage.py changepassword demo.bk
```

Jangan memakai seed untuk mereset sandi. Kredensial tidak ditulis dalam source/README/Git.

### Mencoba Orang Tua dan Guru BK

1. Masuk sebagai `demo.orangtua` → **Portal → BK**. **Skor anak** langsung menampilkan Siswa Sintetis A, DEMO Kelas A dan skor yang disetujui; **Kotak masuk BK** ada pada halaman yang sama. Tidak ada pemilih anak, menu Anak terhubung atau alur wali pengganti. Buka Catatan yang disetujui bila perlu melihat rinciannya. Tanpa relasi sah tampil pesan “Hubungi petugas BK untuk menghubungkan akun Anda dengan siswa.”
2. Buka surat → **Tandai sudah dibaca** → **Unduh surat PDF**. Status baca dicatat sekali, bukan tanda tangan/persetujuan hukum. Setiap ringkasan/objek/unduhan memeriksa akun tujuan dan episode relasi aktif. Pencabutan relasi segera menutup akses; data internal/konseling tetap tertutup.
3. Masuk sebagai `demo.bk`. **Relasi Orang Tua → Verifikasi relasi baru** menetapkan hubungan langsung. Setiap akun Orang Tua dan setiap siswa paling banyak satu relasi aktif terverifikasi. Batas berlaku pada formulir, service, ModelForm dan constraint PostgreSQL, termasuk permintaan bersamaan. Riwayat yang diakhiri tidak diaktifkan ulang; verifikasi baru membuat episode baru.
4. **Buat laporan → Ajukan → Verifikasi kejadian**, atau periksa laporan guru dalam cakupan mandat. Draf/ditolak belum menambah skor. Catat pembinaan/tindak lanjut; **Setujui ringkasan Orang Tua** untuk menyetujui catatan/skor yang boleh ditampilkan. Verifikasi tidak memublikasikan otomatis. Publikasi siswa diproses terpisah. Mengganti/menarik ringkasan atau mengoreksi/membatalkan dasar menarik surat terkait; isi lama tetap dalam audit petugas.
5. **Surat BK**: periksa draf, isi dasar panggilan, nomor pencatatan CONTOH, tanggal, agenda, jadwal WIB, tempat, nama dan jabatan penandatangan. **Sahkan dan kirim otomatis** membuat PDF privat dan satu kiriman kotak masuk. Akun `demo.bk` menjalankan seluruh alur ini; tidak perlu akun penyetuju lain.
6. Tanpa penerima sah, status **Tertunda**. Jika surat belum pernah dialamatkan, verifikasi relasi yang benar otomatis melanjutkan pembuatan/pengiriman setelah transaksi relasi berhasil. Tidak ada langkah kirim pertama terpisah. Gagal PDF/penyimpanan dapat dipulihkan melalui **Coba proses ulang**, dengan nomor tetap. Surat yang sudah dialamatkan tidak dialihkan diam-diam ke episode/akun baru: tarik dan terbitkan ulang dengan jejak versi/pengesahan baru.

Setelah pengujian, skor sintetis A **95**, sembilan publikasi Orang Tua, surat tahap 50–75 versi 2 lama masih dapat dibaca, dan satu undangan pembinaan CONTOH baru disahkan oleh `demo.bk` serta dibaca oleh `demo.orangtua`. Kenaikan 90→95 masuk peninjauan; undangan baru dipilih manual untuk uji, bukan sanksi/rentang kebijakan buatan. Draf pernyataan 40 dan panggilan 90 terdahulu tetap tersimpan; dasar yang sudah berubah perlu ditinjau ulang. Buku siswa tetap memakai publikasi siswa lama yang terpisah.

### Ketentuan sumber dan keputusan sementara

Draf pernyataan pertama pada tepat 40; satu tahap panggilan 50–75 (50→75 tidak membuat panggilan kedua); tahap 90 terpisah. Tepat 100, di atas 100, loncatan/gap, kelompok A/judi/rokok/tumpang tindih memerlukan **Peninjauan tindak lanjut**. Di atas 100 dengan bukti sudah menjalani skorsing menampilkan rujukan untuk keputusan petugas. Tidak ada skorsing/pengeluaran/perubahan nilai/akun otomatis atau penghitungan ganda dari ketentuan khusus. Batas 49→50 diuji sebagai input fungsi; katalog sekolah tidak ditambah aturan 1 poin.

Semua surat **CONTOH**, pratinjau draf **DRAF–CONTOH**: A4 dengan kop teks, nomor/tanggal/perihal/penerima/siswa/kelas/dasar/agenda/jadwal/tempat/pejabat. Tidak memakai logo, cap atau tanda tangan yang belum disahkan. Template/nomor resmi, pejabat/mandat nyata, metode verifikasi keluarga, retensi/akses historis serta kebijakan ambigu masih perlu sekolah. Pengesahan di aplikasi menguji alur, bukan tanda tangan resmi. Tidak ada email/WhatsApp.

Mandat `guardians`, `letters`, `sign_letter`, `publish`, `decide` dan `private` tetap terpisah pada fondasi. Pemilik mengizinkan semuanya yang diperlukan untuk `demo.bk` dalam cakupan sintetis; bukan otomatis bagi semua pemegang peran Guru BK dan bukan pengesahan kewenangan sekolah nyata. Akun pengelola umum tidak mendapat mandat/izin model keluarga otomatis.

Konflik relasi ganda selain demo ditutup aksesnya, ditandai untuk pemeriksaan dan diaudit sebagai deteksi sistem, tanpa memilih pasangan atau menghapus riwayat. Verifikasi baru hanya dilakukan setelah petugas memeriksa kepemilikan. Kolom utama/pengganti lama disimpan hanya sebagai metadata historis, tidak menentukan akses atau tujuan surat.

### Memuat sumber dan demo secara idempoten

Gunakan berkas asli yang sudah tersedia, tanpa menyalin/memindahkannya. Perintah menolak perbedaan isi/versi lama dan tidak menimpa riwayat:

```powershell
docker compose run --rm -v "${PWD}/docs/sources/tata_tertib.pdf:/sources/tata_tertib.pdf:ro" -v "${PWD}/docs/03_BK_DAN_TATA_TERTIB.md:/sources/catalog.md:ro" web python manage.py seed_regulations --pdf /sources/tata_tertib.pdf --catalog /sources/catalog.md
docker compose run --rm -v "${PWD}/docs/sources/tata_tertib.pdf:/sources/tata_tertib.pdf:ro" -v "${PWD}/docs/sources/tata_tertib_ekstraksi.md:/sources/text.md:ro" web python manage.py prepare_regulation_topics --pdf /sources/tata_tertib.pdf --text /sources/text.md
```

Indeks 25 topik menyediakan pencarian judul/cuplikan/anchor dan satu topik per halaman, paragraf/daftar bertingkat serta rujukan halaman. Pasal lintas halaman digabung. Penomoran B.7 mulai 4 dan redaksi sumber yang ambigu dipertahankan. Versi/13 bagian mentah/66 klasifikasi lama tetap ada; PDF dan ekstraksi diabaikan Git, di luar image dan tanpa URL publik.

Sesudah akun/kelas fondasi sintetis tersedia:

```powershell
docker compose run --rm web python manage.py seed_demo --account demo.bk
docker compose run --rm web python manage.py seed_demo --account demo.orangtua
docker compose run --rm web python manage.py setup_bk_demo
docker compose run --rm web python manage.py setup_bk_family_demo
```

`seed_demo` mengganti nama akun lama hanya jika kepemilikan jelas, mempertahankan sandi dan tidak membuat ulang akun demo yang dihentikan. `setup_bk_family_demo` memanggil penyesuaian yang diaudit (`reconcile_bk_demo`), memeriksa A saja dan menghormati pencabutan lama. Instalasi dengan data sebelumnya menjalankan build → migrate → setup demo yang diizinkan → up web. Migrasi mempertahankan episode A yang dikenali pada demo, mengakhiri B/pengganti yang diizinkan pemilik, lalu menandai konflik lain sebelum constraint dipasang; tidak memilih identitas antara dua akun Orang Tua yang sama-sama memiliki riwayat.

Lampiran BK tetap privat: `BK_MAX_UPLOAD_BYTES=10485760`, `BK_ALLOWED_TYPES=pdf,txt`, satu bukti per revisi. Ini batas pengembangan sementara, bukan kebijakan resmi/antivirus. Bukti internal tidak ikut dalam publikasi Orang Tua/siswa; crash host dan retensi operasional belum diuji/disahkan.

## Kurikulum/LMS — tahap 5

Buka [Kurikulum/LMS](http://127.0.0.1:8000/lms/) dari portal. Ruang memakai **penugasan mengajar yang sudah ada**, dengan tahun ajaran, semester, kelas, mapel dan guru terlihat. Beberapa guru pada konteks akademik yang sama memiliki ruang terpisah sesuai penugasannya; tidak menggabungkan kewenangan mengajar secara otomatis.

| Akun demo | Cara mencoba |
|---|---|
| `demo.guru` | Ruang DEMO Kelas A / DEMO-MAPEL: rencana, topik, urutan dan rekap kelas |
| `demo.siswa.a` | Rencana terbit A, tautan sumber dan rekap pribadi |
| `demo.kurikulum` | Peninjauan A/B pada dua mandat sintetis eksplisit; filter cakupan dan rekap numerik, tanpa jawaban/ubah nilai/BK |
| `demo.guru.b`, `demo.siswa.b` | Ruang B atau penolakan lintas penugasan/kelas; B belum mempunyai rencana terbit |

Sandi akun baru memakai mekanisme lokal `.env.demo`, tidak dicatat di source/README/Git. Bila perlu tetapkan interaktif PowerShell: `docker compose exec web python manage.py changepassword demo.kurikulum`. Akun lama tidak direset.

1. Guru: **Ruang mengajar → Buat rencana/Kelola rencana**. Isi judul/alasan; rencana mulai sebagai draf. **Tambah topik** dengan judul, tujuan, aktivitas dan minggu opsional. Buka **Lihat detail** pada topik draf untuk mengatur posisi; **Naikkan/Turunkan** memakai konfirmasi dan menyimpan audit. Minggu dapat berbeda dari posisi manual.
2. Tautkan Materi/Tugas asli pada penugasan yang sama. Kelas/mapel/semester/guru lain ditolak pada formulir dan server. Pilihan boleh berupa draf ketika merencanakan, tetapi semua sumber yang ditautkan harus terbit sebelum **Terbitkan rencana**. Tidak ada batas jumlah minggu atau kalender sekolah yang diasumsikan.
3. Siswa: **Ruang belajar saya → Buka pembelajaran**, hanya rencana terbit kelas aktifnya. Kelas/periode tunggal menjadi konteks, bukan filter. Detail topik dibuka lewat satu kontrol; bagian Tugas menunjukkan status kiriman terkini dan **Rekap saya** membuka laporan pribadi. Tautan membuka modul asal yang memeriksa izin/status lagi. Materi draf/arsip ditampilkan belum tersedia tanpa tautan; LMS tidak menyediakan salinan atau jalur unduhan lain. Tugas arsip mengikuti hak baca/riwayat yang memang tersedia pada modul Tugas.
4. **Rekap** mengambil pengumpulan dan penilaian yang berlaku dari Tugas. Guru melihat siswa kelasnya; siswa hanya dirinya. Kurikulum melihat cakupan rencana dan rekap sesuai mandat, tanpa tautan jawaban atau komentar pribadi siswa.
5. Kurikulum: tabel cakupan dengan filter utama periode/kelas, mapel/tahun/cakupan pada **Filter lainnya**, serta **Cari yang belum terbit**. Ruang tanpa rencana atau draf ditampilkan secara nyata. Peninjauan tidak memberi hak mengubah rencana, nilai, jawaban atau catatan BK.
6. Rencana terbit dikembalikan ke draf sebelum diubah; langkah ini menutup rencana dari siswa sampai diterbitkan lagi. Riwayat guru menyimpan aktor, waktu, alasan, urutan dan referensi, tanpa menyalin nilai. Formulir usang/klik ganda tidak menimpa perubahan lain; gagal audit membatalkan seluruh perubahan.

Akun multiperan memilih **Mengajar/Peninjauan Kurikulum/Pembelajaran saya** sesuai perannya; setiap jalur tetap memiliki scope server tersendiri. Riwayat kini ringkas per revisi dengan **Lihat detail**; judul referensi memakai data yang boleh dibaca, ID/snapshot lama tetap. Aset lokal CSS/JS memiliki versi isi untuk mencegah penggunaan CSS lama sesudah rebuild; gunakan `docker compose up -d --build web` saat source berubah.

**Definisi progres:** sekali per Tugas terbit atau diarsipkan yang ditautkan pada rencana saat ini. Satu Tugas di beberapa topik tetap satu hitungan. Pengumpulan memerlukan versi jawaban/bukti server yang sesuai `current_version`, bukan draf atau sekadar membuka materi. **Belum mengumpulkan**, **Terkumpul**, dan **Sudah dinilai** dibedakan; komentar tanpa nilai tetap Terkumpul dengan umpan balik tersedia. Setelah revisi dikirim, nilai versi lama tidak dipakai untuk versi baru. Koreksi nilai terakhir pada versi terkini tampil langsung. Tidak menyimpan nilai/progres kedua.

Rekap kelas memakai keanggotaan serta akun siswa aktif, 25 pasangan siswa–Tugas per halaman; rekap pribadi 25 Tugas per halaman. Riwayat siswa yang sudah keluar kelas tetap berada pada modul Tugas sesuai izin aslinya, tidak dihapus. Daftar ruang/topik masing-masing 12 per halaman, riwayat 15 revisi per halaman. Bila tidak ada Tugas relevan, tampil keadaan kosong, bukan persentase atau 0/0. Hasil ujian **belum tersedia**; bobot, nilai akhir, rapor resmi dan format laporan sekolah belum ditetapkan.

Data demo hasil browser: satu rencana terbit A, dua topik dengan urutan yang pernah diubah, dua Tugas unik (Tugas lama dan Tugas LMS baru). Siswa A mempunyai **2 dari 2 Tugas terkumpul**. Tugas baru diuji nilai80→koreksi85→revisi versi2 belum dinilai→nilai90/100, tanpa menggandakan progres. Nilai maksimum100 adalah pilihan guru untuk contoh sintetis ini, bukan skala resmi sekolah. Materi LMS baru diarsipkan sebagai contoh penolakan akses; Materi lama tetap terbit dan tidak diubah. Untuk menerbitkan ulang rencana setelah mengedit, lepaskan referensi arsip atau terbitkan kembali sumber melalui modul asal sesuai prosedurnya.

Mandat peninjauan nyata dikelola pada Django admin yang sama oleh superuser teknis dengan alasan/audit, terbatas pada penugasan tertentu. Admin Platform/Operator tidak otomatis dapat memberi mandat ini. Pencabutan mandat/peran/penugasan/keanggotaan diperiksa pada permintaan berikutnya. Penyiapan demo setelah akun/kelas fondasi tersedia:

```powershell
docker compose run --rm web python manage.py seed_demo --account demo.kurikulum
docker compose run --rm web python manage.py setup_learning_demo
```

Keduanya idempoten; sandi, mandat yang dinonaktifkan dan data akademik lama tidak diaktifkan ulang/ditimpa. Dua mandat demo hanya A/B DEMO-MAPEL pada Semester contoh. Kewenangan nyata, kalender/minggu, definisi progres operasional, cakupan historis dan format laporan tetap perlu pengesahan sekolah. Tidak mengerjakan Ujian atau AI pada tahap ini.

## Menggunakan Perpustakaan

Buka [Perpustakaan](http://127.0.0.1:8000/perpustakaan/) dari portal. Akun sintetis petugas **`demo.pustakawan`** telah tersedia aktif, tanpa status staf/superuser. Guru/siswa dapat mencari, memfilter dan membaca katalog serta melihat pinjaman sendiri. Peran Pustakawan diperlukan pada setiap pengelolaan, impor dan transaksi; Admin Platform/Operator tidak mendapat akses otomatis ke sirkulasi atau riwayat peminjam.

1. Pustakawan memilih **Tambah judul**, mengisi kode katalog, judul, penulis dan metadata opsional. Kode katalog adalah identitas judul; ISBN tidak unik dan bukan barcode eksemplar. Tambahkan eksemplar dengan barcode unik, kondisi dan rak. Kode katalog/barcode dinormalisasi menjadi kapital, panjang 1–64 karakter: huruf Latin/angka/titik/garis bawah/tanda hubung, diawali huruf/angka. Keduanya terkunci setelah pembuatan untuk menjaga identitas historis.
2. **Peminjaman baru:** pilih peminjam aktif berperan Guru/Siswa/Pustakawan, pindai/ketik barcode, isi alasan, lalu **Periksa ketersediaan**. Pratinjau belum menyimpan transaksi. **Konfirmasi pinjaman** memeriksa ulang kondisi, arsip, pinjaman aktif dan kuota, lalu menerbitkan ID bukti/waktu server/jatuh tempo. Retry dengan identitas permintaan sama mengembalikan bukti yang sama.
3. Dari **Pinjaman dan riwayat**, buka bukti lalu **Catat pengembalian**. Pilih kondisi aktual dan alasan. Pengembalian memiliki bukti/waktu server sendiri; permintaan berulang memakai bukti yang sama tanpa menimpa kondisi pertama atau menambah stok. Ketersediaan dihitung dari kondisi baik, judul aktif dan tidak adanya pinjaman aktif; tidak ada penghitung stok yang ditambah manual.
4. Guru/siswa menggunakan **Pinjaman saya**. Daftar/detail hanya memuat transaksi sendiri; mengganti URL/ID tidak membuka pinjaman orang lain. Judul/barcode pada bukti disalin saat peminjaman. Pengarsipan judul menutup katalog pembaca/peminjaman baru, tetapi bukti dan pengembalian tetap tersedia. Buku rusak/hilang/tidak diedarkan tidak dapat dipinjam. Kondisi eksemplar yang masih dipinjam dicatat melalui pengembalian.
5. **Koleksi digital:** pustakawan dapat mengunggah untuk pemeriksaan dengan status belum diizinkan. Publikasi mengharuskan berkas, status izin tercatat, pemegang hak, rujukan bukti izin dan pilihan pembaca Guru/Siswa. Status unggahan sendiri bukan izin publikasi. Pembaca hanya melihat/mengunduh koleksi terbit yang diizinkan bagi perannya pada judul aktif. Pustakawan dapat mengunduh berkas belum terbit untuk pemeriksaan. Matikan publikasi saat izin dicabut; setiap unduhan kembali memeriksa izin server. Berkas selalu privat, diunduh sebagai attachment, tanpa direktori media publik.

Perubahan judul/eksemplar/izin/berkas dan sirkulasi mencatat petugas, alasan, waktu dan snapshot audit. Tidak ada penghapusan riwayat. Koreksi metadata memakai nomor revisi untuk menolak formulir lama. Berkas digital lama dipertahankan pada metadata/riwayat privat; UI unduhan menyediakan berkas koleksi saat ini. Retensi/penghapusan berkas lama perlu kebijakan terpisah.

### Impor CSV

Pilih **Impor CSV → Unduh template CSV**. Template hanya berisi header; unggah UTF-8 (BOM diterima), pemisah koma, dengan kolom berikut:

| Kolom | Isi |
|---|---|
| `catalog_code`, `title`, `author` | Wajib: identitas judul, judul dan penulis |
| `isbn`, `publisher`, `publication_year`, `category` | Opsional: ISBN, penerbit, tahun berupa bilangan bulat, kategori |
| `barcode`, `condition`, `shelf` | Barcode unik wajib; kondisi wajib `good`, `damaged`, `lost` atau `retired`; rak opsional |

Semua kolom harus ada meskipun nilai opsional kosong. Setiap baris mewakili satu eksemplar. Beberapa eksemplar dengan kode katalog sama harus mempunyai metadata judul yang sama. Kode katalog/barcode menjadi kapital; spasi tepi nilai dibuang. ISBN yang sama boleh dipakai pada beberapa kode katalog.

Impor bersifat **seluruhnya atau batal**. Pratinjau menunjukkan hasil setiap baris dan belum membuat judul/eksemplar. Semua galat harus diperbaiki sebelum konfirmasi. Barcode berulang dalam satu CSV ditolak; barcode/kode katalog tersimpan dengan data berbeda atau judul arsip menimbulkan konflik, tanpa penimpaan. Baris yang identik dengan data tersimpan dilewati. Impor ulang dan konfirmasi berulang tidak menggandakan eksemplar. Jika kondisi/rak sudah berubah sejak impor lama, perbedaan tersebut menjadi konflik yang perlu ditinjau.

Pratinjau tersimpan privat untuk petugas pengunggah, berlaku 30 menit. Konfirmasi memeriksa ulang database dan menerapkan satu transaksi; konflik baru atau kegagalan pada baris mana pun membatalkan seluruh penerapan. Penulisan katalog manual dan impor memakai lock transaksi PostgreSQL yang sama. Ringkasan hasil menghitung judul/eksemplar baru dan baris yang dilewati dari transaksi tersimpan. CSV asli tidak dipublikasikan.

### Pengaturan Perpustakaan sementara

**Belum merupakan kebijakan resmi sekolah.** Nilai terlihat pada antarmuka dan dapat diubah melalui `.env`, lalu buat ulang web dengan `docker compose up -d --force-recreate --wait web`.

| Konfigurasi | Default pengembangan |
|---|---|
| `LIBRARY_LOAN_DAYS` | `7`, dihitung dari waktu penerimaan server; harus positif |
| `LIBRARY_LOAN_QUOTA` | `3` pinjaman aktif per peminjam; harus positif |
| `LIBRARY_MAX_UPLOAD_BYTES` | `10485760` (10 MiB), satu berkas digital per perubahan |
| `LIBRARY_ALLOWED_TYPES` | `pdf,txt`, dapat dibatasi ke tipe yang didukung |
| `LIBRARY_CSV_MAX_BYTES` | `1048576` (1 MiB) |
| `LIBRARY_CSV_MAX_ROWS` | `500` baris data |

Keterlambatan hanya ditandai berdasarkan waktu server; tidak ada denda, pembayaran, penalti atau pemblokiran otomatis karena terlambat. Durasi/kuota disalin ke pinjaman saat dibuat sehingga perubahan konfigurasi tidak mengubah jatuh tempo transaksi lama. Constraint satu pinjaman aktif per eksemplar serta row lock eksemplar/peminjam mencegah duplikasi dan pelampauan kuota melalui permintaan bersamaan. Barcode diuji lewat ketikan keyboard dan Enter; **scanner fisik belum diuji**.

Validasi berkas digital memakai validator PDF/TXT dan penyimpanan privat yang sudah ada: PDF utuh tanpa enkripsi/TXT UTF-8, pemeriksaan ukuran/nama/isi serta batas streaming. Ini bukan antivirus. Kegagalan storage/database yang tertangani membatalkan metadata dan membersihkan berkas baru; penghentian proses/host mendadak belum diuji. Kebijakan resmi peminjaman, penanganan kehilangan, retensi dan izin tiap koleksi harus ditetapkan sebelum penggunaan data nyata.

Untuk memastikan hanya akun pustakawan pada lingkungan demo lain, gunakan mekanisme yang sama tanpa memuat ulang data akademik atau mereset akun lama:

```powershell
docker compose run --rm web python manage.py seed_demo --account demo.pustakawan
```

Di mesin sesi ini, sandi sintetis tersedia pada `.env.demo`; cara melihatnya di bagian Admin Platform berlaku pula untuk `demo.pustakawan`. Jika ingin menggantinya secara interaktif: `docker compose exec web python manage.py changepassword demo.pustakawan`. Tidak ada sandi dalam source/README/Git. Seed tidak membuat katalog/pinjaman otomatis; data berlabel DEMO berasal dari pengujian browser dan dipertahankan untuk peninjauan.

## Menggunakan Tugas

1. Guru (`demo.guru` untuk kelas A atau `demo.guru.b` untuk kelas B) membuka **Tugas → Tambah tugas**. Pilih penugasan kelas/mapel/semester, isi judul, instruksi, tenggat WIB, bentuk jawaban, nilai maksimum untuk tugas ini, alasan dan lampiran opsional. Simpan draf lalu **Terbitkan tugas**.
2. Siswa (`demo.siswa.a`/`demo.siswa.b` untuk kelas A/B) membuka tugas kelasnya. Isi teks dan/atau lampiran yang diizinkan. **Simpan draf jawaban** belum menghasilkan bukti dan tidak membuka draf kepada guru. **Kumpulkan jawaban** menghasilkan versi, ID bukti unik dan waktu penerimaan server.
3. Bila konfirmasi kirim terputus, buka kembali detail tugas dan periksa riwayat bukti. Retry dengan identitas kiriman yang sama mengembalikan bukti yang sama; formulir lama dari tab lain ditolak 409. Jangan menganggap jawaban terkumpul sebelum bukti terlihat. Unggahan gagal mempertahankan teks pada respons formulir; pilih ulang berkas.
4. Guru membuka **Rekap pengumpulan → Buka jawaban → Nilai / beri umpan balik**. Umpan balik langsung terlihat oleh siswa pemilik. Nilai angka opsional, dalam rentang 0 sampai maksimum tugas yang diisi guru. Koreksi membutuhkan alasan dan menambah catatan; tidak menimpa penilaian sebelumnya.
5. Guru dapat membuka satu revisi berikutnya dengan tenggat revisi tersendiri. Siswa memilih **Revisi jawaban**, memperbarui jawaban lalu mengumpulkan. Versi lama, lampiran, bukti dan nilai tetap tersimpan. Versi revisi memerlukan penilaian tersendiri; tidak menyalin nilai secara otomatis.
6. Tugas terbit dapat kembali ke draf hanya jika belum menerima jawaban. Setelah ada pengumpulan, isi/pengaturan terkunci; guru dapat mengarsipkan tanpa menghapus riwayat. Arsip masih dapat dibaca siswa kelas terkait, beserta bukti/umpan balik miliknya, tetapi menutup pengumpulan baru/revisi. Penugasan/keanggotaan yang dicabut menutup akses biasa pada permintaan berikutnya.

Daftar memiliki filter kelas, mapel dan semester. Guru hanya mengelola penugasan sendiri; siswa hanya membuka jawaban serta umpan balik sendiri, termasuk unduhan versi lama. Admin Platform/Operator/superuser tanpa peran dan penugasan akademik tidak mendapat akses isi tugas otomatis. Rekap mencakup seluruh siswa yang pernah mengumpulkan dan daftar keanggotaan aktif yang belum mengumpulkan; draf tidak dihitung.

**Pengaturan pengembangan sementara, bukan kebijakan resmi sekolah:** kiriman pertama ditolak pada/sesudah tenggat kecuali guru mencentang penerimaan terlambat; kiriman terlambat hanya ditandai tanpa penalti. Revisi selalu memerlukan izin/tenggat khusus dari umpan balik terbaru versi terkini, dan ditutup tepat pada tenggat revisi. Nilai maksimum wajib diisi guru tanpa skala resmi/default atau formula nilai akhir. Jumlah revisi tidak dibatasi otomatis; setiap revisi memerlukan izin baru. Konfirmasi aturan resmi dan retensi sebelum data nyata.

Lampiran tugas/jawaban memakai storage privat dan validator yang sama dengan Materi, dengan konfigurasi terpisah `TASK_MAX_UPLOAD_BYTES=10485760` (10 MiB) dan `TASK_ALLOWED_TYPES=pdf,txt`. Satu berkas per versi, PDF utuh tanpa enkripsi/TXT UTF-8. Batas ini terlihat pada formulir dan dapat diubah melalui `.env` lalu buat ulang web. Database memberi constraint identitas kiriman, bukti, versi dan pasangan siswa/tugas; transaksi serta row lock mencegah duplikasi pada permintaan bersamaan. Berkas baru dibersihkan pada kegagalan tertangani; penghentian host/proses mendadak dan pembersihan retensi belum diuji/ditetapkan.

## Menggunakan Materi

1. Masuk sebagai guru dengan penugasan aktif, buka **Materi** dari portal, lalu pilih **Tambah materi**. Tentukan kelas, mata pelajaran dan semester sesuai satu penugasan, isi judul, ringkasan, nomor minggu belajar dan lampiran opsional.
2. Simpan draf, periksa detail/lampiran, lalu **Terbitkan materi** dan isi alasan. Draf tidak dapat dibuka siswa.
3. Siswa dengan keanggotaan aktif pada kelas terkait dapat mencari/filter berdasarkan judul/ringkasan, kelas, mapel, semester dan minggu, membaca detail serta mengunduh lampiran versi terbit saat ini.
4. Untuk mengubah materi terbit, **Kembalikan ke draf** terlebih dahulu. Akses siswa ditutup sementara. Sunting, isi alasan perubahan, simpan dan terbitkan ulang. Kelas/mapel/semester terkunci setelah pembuatan; buat materi baru untuk tujuan penugasan berbeda.
5. **Arsipkan materi** menutup akses siswa tanpa menghapus isi/lampiran. Guru dapat melihat riwayat dan memulihkan ke draf. Tiap penyimpanan/status mencatat snapshot isi, minggu, status, lampiran, aktor, waktu dan alasan. Lampiran lama tetap privat dan dapat diambil guru pengelola; siswa hanya dapat mengambil versi terbit terbaru.

Guru hanya dapat mengelola materi pada penugasannya sendiri. Peran operator, wali, maupun superuser tanpa peran akademik tidak otomatis membuka isi Materi. Pencabutan peran/penugasan/keanggotaan aktif diperiksa pada permintaan berikutnya, termasuk unduhan. Penugasan yang dinonaktifkan menutup materi terkait dari akses biasa. Tidak ada sanksi, nilai, AI atau isi modul lain dalam alur ini.

### Batas lampiran pengembangan sementara

**Bukan kebijakan resmi sekolah.** Nilai ini terlihat pada formulir dan dapat diubah melalui `.env`, kemudian buat ulang container web (`docker compose up -d --force-recreate --wait web`).

| Konfigurasi | Default sementara |
|---|---|
| `MATERIAL_MAX_UPLOAD_BYTES` | `10485760` (10 MiB), satu berkas per perubahan |
| `MATERIAL_ALLOWED_TYPES` | `pdf,txt`; dapat dibatasi ke salah satu tipe yang didukung |

PDF harus dapat diparse, memiliki halaman dan tidak terenkripsi; TXT harus berupa UTF-8 yang dapat dibaca. Tipe ditentukan dari isi/format, bukan hanya header MIME browser atau ekstensi. Nama dinormalisasi dan divalidasi, termasuk nama terlarang/karakter kontrol; path simpan memakai UUID acak, bukan nama pengguna. Menambah tipe selain PDF/TXT memerlukan validator dan pengujian baru. Pemeriksaan format ini bukan pemindaian antivirus.

Unduhan memakai `Content-Disposition: attachment`, `nosniff`, CSP sandbox dan larangan cache privat. Berkas tidak dipratinjau sebagai HTML aktif. Saat validasi atau kegagalan penyimpanan yang tertangani, masukan formulir ditampilkan kembali; pengguna harus memilih ulang lampiran. Unggahan multipart terpotong/terlalu besar tidak disimpan diam-diam sebagai materi tanpa berkas. Formulir lama yang berbenturan dengan perubahan lain ditolak dengan 409 agar tidak menimpa revisi baru.

Transaksi database mencakup materi, metadata lampiran dan riwayat; kegagalan tertangani membersihkan berkas baru dan mempertahankan berkas lama. Filesystem dan database bukan satu transaksi atomik: penghentian proses secara mendadak belum diuji dan dapat menyisakan berkas privat tanpa referensi. Retensi/pembersihan riwayat belum ditentukan sekolah; tidak ada penghapusan massal otomatis.

## Data sintetis opsional

Untuk lingkungan baru yang khusus demo, gunakan `.\scripts\setup_local.ps1 -EnableDemo` sebagai pengganti setup biasa. Untuk `.env` yang sudah ada, ubah `ENABLE_DEMO_DATA=true` secara eksplisit lalu buat ulang container web setelah seed. Jangan mengaktifkan demo pada lingkungan berisi data nyata.

```powershell
docker compose run --rm web python manage.py seed_demo
docker compose up -d --wait web
```

Perintah meminta sandi lokal untuk akun yang belum ada (minimal 12 karakter, diperiksa validator Django). Pengulangan tidak menggandakan data atau mereset sandi/peran akun yang sudah ada. Benturan dengan akun bukan sintetis membatalkan transaksi. Tidak ada password tetap. `seed_demo` tidak membuat relasi; perintah BK khusus di bawah menyiapkan relasi sintetis atas instruksi pemilik.

| Akun sintetis | Kegunaan |
|---|---|
| `demo.admin` | Admin Platform terbatas; bukan superuser |
| `demo.bk` | Guru BK sintetis; relasi/verifikasi/pembinaan/publikasi/pengesahan surat A sesuai mandat |
| `demo.orangtua` | Orang Tua langsung Siswa A; skor disetujui dan surat untuk dirinya |
| `demo.pustakawan` | Katalog, eksemplar, impor, sirkulasi dan izin digital; tanpa akses admin umum |
| `demo.operator` | Pengelolaan akun biasa dan data induk |
| `demo.guru` | Portal guru, ditugaskan pada kelas contoh A |
| `demo.guru.b` | Guru sintetis kelas B untuk memeriksa penolakan lintas penugasan |
| `demo.siswa.a`, `demo.siswa.b` | Siswa pada dua kelas contoh berbeda |
| `demo.semua` | Meninjau ketujuh kartu layanan dengan beberapa peran |
| `demo.tanpa.peran` | Status kosong yang jujur |
| `demo.nonaktif` | Pengujian penolakan login |

Sesi pengembangan ini memakai sandi acak lokal yang tersimpan di `.env.demo` (diabaikan Git). Berkas ini bukan bagian distribusi. Akun `demo.browser.*`/`demo.admin.browser.*`, periode berlabel DEMO, materi dan tugas berjudul DEMO dapat muncul dari pengujian browser. Seed menyiapkan akun/penugasan, tanpa membuat isi materi/tugas otomatis. Banner portal dan penamaan contoh menandai data sintetis. Gunakan `seed_demo --account NAMA_AKUN` bila hanya perlu memastikan satu akun demo; akun lama tidak direset.

## Konfigurasi dan batas keamanan lokal

`.env.example` adalah daftar konfigurasi yang benar-benar dipakai. `setup_local.ps1` menghasilkan secret aplikasi dan password database acak tanpa mencetak nilainya. Secret aplikasi, host dan koneksi database wajib diisi; nilai tidak valid menggagalkan startup dengan nama konfigurasi yang perlu diperbaiki.

- Login memakai sesi database Django, CSRF, hash/validator sandi framework, dan django-axes. Default teknis: 5 kegagalan per username, masa tunggu 15 menit; akun lain di jaringan/IP bersama tetap dapat masuk. Nilainya diatur melalui `AXES_FAILURE_LIMIT` dan `AXES_COOLOFF_MINUTES`, bukan aturan tata tertib.
- Pemulihan pembatas login oleh operator teknis: `docker compose run --rm web python manage.py axes_reset_username NAMA_PENGGUNA`. Pemeriksaan identitas pemilik akun dilakukan petugas; jangan membuka registrasi mandiri atau mengirim sandi melalui kanal yang belum disetujui.
- Operator hanya mendapat perubahan yang diizinkan server. Perubahan admin membutuhkan alasan dan mencatat aktor, waktu, objek serta tindakan dalam riwayat. Sandi tidak dicatat sebagai nilai audit. Gunakan nonaktif untuk akun/penugasan; penghapusan data melalui admin dinonaktifkan.
- Keanggotaan kelas, penugasan, dan hubungan profil siswa menjaga relasi historis. Duplikat serta dua semester portal saat ini ditolak oleh constraint database. Semester/kelas berbeda tahun ditolak validasi server.
- Cookie sesi HttpOnly dan SameSite=Lax. Secure cookie dan pengalihan HTTPS dimatikan hanya untuk HTTP loopback lokal. Akses LAN membutuhkan host/origin serta perlindungan transport yang ditetapkan secara eksplisit.
- Web saat ini menggunakan server pengembangan Django (`runserver --insecure` untuk aset statis dengan DEBUG=false). Ini bukan konfigurasi server produksi. Migrasi hosting, HTTPS, backup/restore operasional dan server HTTP produksi tetap tahap berikutnya.

## Dependensi dan pengujian

Runtime terpasang dan diuji: Python 3.14.10, Django 5.2.19 LTS, PostgreSQL 17.11, Psycopg 3.3.8, django-axes 9.0.0 dan pypdf 7.0.0. `requirements.lock` memuat sepuluh paket langsung/transitif dengan hash untuk Linux amd64/CPython 3.14. pypdf memeriksa struktur PDF; ReportLab 5.1.0 dengan Pillow 13.0.0 dan charset-normalizer 3.5.2 membuat surat BK. Tujuh pin sebelum surat dipertahankan. Kedua image dasar tetap dipin dengan digest. Kompatibilitas dokumentasi dilanjutkan dengan resolusi, instalasi dan pengujian aktual.

```powershell
docker compose exec web python -m pip check
docker compose exec web python manage.py check
docker compose exec web python manage.py makemigrations --check --dry-run
docker compose run --rm web python manage.py test --noinput
```

Audit bersama pada penutupan tahap5 mencakup141 halaman (1.692 screenshot normal/hover/aktif/fokus). Revisi UX berikutnya memeriksa66 tampilan pada360/768/1440 px untuk sepuluh akun, serta HTML/aset/computed styles siswa pada6 tampilan; tanpa galat yang terdeteksi. Data seluruh tujuh aplikasi, peran dan14 berkas privat tetap sama setelah db/web dibuat ulang. Ini uji lokal Chrome headless, bukan pengujian perangkat fisik, browser lain atau kapasitas sekolah.

Suite Django memakai database PostgreSQL uji terpisah yang dibuat/dihapus test runner. Hasil akhir 9 November 2026: **202 uji lulus**, 43,025 detik (termasuk 21 LMS): 26 fondasi + 30 Materi + 9 Admin Platform + 23 Tugas + 30 Perpustakaan + 29 BK + 4 edisi baca + 20 Orang Tua/surat + 10 relasi langsung/migrasi/akun + 21 LMS. Mencakup alur sukses/penolakan, CSRF, mandat dan kepemilikan, versi/publikasi, setiap unduhan, formulir usang, unggahan rusak/terputus/berlebih, kegagalan storage/audit/database, rollback serta transaksi serentak dengan koneksi PostgreSQL berbeda. Bukti rinci per unit berada di PROJECT_STATE.

Uji runtime terisolasi membutuhkan Python host 3.12+ dan Docker: `python scripts/verify_runtime.py`. Skrip membuat proyek Compose `btb-stage1-<id>` pada port 18001; jangan gunakan port itu untuk layanan lain saat pengujian. Skrip memeriksa startup dengan database kosong, persistensi database/berkas/sesi, penghentian database nyata, respons 503 dan pemulihan. Container uji dihentikan setelahnya; volume sintetis dipertahankan. Proyek utama tidak dihentikan.

Uji browser berada di `scripts/browser_smoke.cjs`. Pada sesi ini dipakai Playwright 1.62.1 dari runtime bawaan dan Chrome 156.0.8078.80 dengan profil terpisah. Jika alat tersebut belum ada, alat uji dapat dipasang terpisah dari runtime aplikasi:

```powershell
npm install --prefix tmp/browser-tools --save-exact playwright@1.62.1
$env:PLAYWRIGHT_MODULE_PATH = (Join-Path $PWD 'tmp/browser-tools/node_modules/playwright')
$env:BROWSER_EXECUTABLE = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$env:DEMO_PASSWORD = Read-Host 'Sandi akun sintetis lokal' -MaskInput
node scripts/browser_smoke.cjs
Remove-Item Env:\DEMO_PASSWORD
```

Gunakan path browser yang terpasang. Alternatifnya, pasang browser bawaan Playwright sesuai panduannya lalu kosongkan `BROWSER_EXECUTABLE`. Skrip memerlukan akun seed demo dan membuat data akademik/akun baru berlabel sintetis. Opsi `--visual-only` hanya memeriksa login/portal tanpa membuat data baru. JSON hasil dan screenshot disimpan di `tmp/acceptance/`, diabaikan Git.

Uji alur Materi memakai environment browser dan sandi sintetis yang sama: `node scripts/materials_browser_smoke.cjs`. Skrip membuat materi DEMO, mencoba unggahan gagal, menerbitkan, memeriksa unduhan siswa, penolakan kelas/guru lain, arsip, koreksi, serta berkas lama/baru. Hasil berada di `tmp/acceptance/materials/`. Setelah satu run berhasil, opsi `--inspect-existing` hanya memeriksa ulang materi yang tercatat tanpa membuat materi baru; dipakai setelah container dibuat ulang untuk membuktikan file/riwayat tetap dapat diambil.

Uji Admin Platform dan Tugas: `node scripts/assignments_browser_smoke.cjs`, dengan pengaturan Playwright/Chrome di atas. Skrip login admin, membuat akun uji baru, memperbarui peran/status, memeriksa audit dan daftar data induk; dilanjutkan guru→publikasi→draf siswa→bukti→umpan balik/koreksi nilai→revisi→penilaian revisi dan unduhan. Data uji berlabel sintetis dipertahankan. Setelah run berhasil, `--inspect-existing` memeriksa ulang ID bukti, dua versi jawaban, tiga catatan penilaian/koreksi dan berkas tanpa membuat tugas baru. Hasil/screenshot di `tmp/acceptance/stage3/`.

Uji BK: `node scripts/counseling_browser_smoke.cjs` memakai akun/mandat/sumber yang disiapkan di atas dan kredensial lokal yang sama. Skrip membuat laporan/bukti sintetis, menguji unggahan gagal, verifikasi/pembinaan, konseling, keputusan, persetujuan siswa, penarikan/koreksi/publikasi ulang dan penolakan lintas siswa/kelas/petugas/admin. Hasil run berhasil: 17 halaman/keadaan pada tiga viewport, 22 penolakan akses sesuai harapan, unduhan cocok byte-per-byte, fokus 3 px dan lima sampel kontras >=4,5:1. `--inspect-existing` hanya memeriksa kembali kasus/publikasi/audit/privat/form serta hash bukti yang tercatat. Artefak di `tmp/acceptance/bk/`; data sintetis dipertahankan.

Uji browser: `node scripts/library_browser_smoke.cjs`, memakai pengaturan Playwright/Chrome dan sandi lokal di atas. Skrip membuat judul/eksemplar DEMO, menguji izin/unduhan digital, template/impor ulang/konflik, ketikan barcode+Enter, pinjam/kembali/bukti berulang dan penolakan akses. Hasil serta screenshot di `tmp/acceptance/library/`. Sesudah run berhasil, `--inspect-existing` memeriksa katalog, ID bukti pinjam/kembali, hasil impor dan byte berkas digital tanpa membuat transaksi baru. Setelah container dibuat ulang, pemeriksaan ini serta inspeksi Materi/Tugas di atas lulus; data akademik, Materi/Tugas, riwayat dan hash berkas lama tetap sama. Login demo.admin juga berhasil pada regresi browser.

Audit UI bersama: `node scripts/visual_audit.cjs` membaca data/hasil run modul sebelumnya, tidak membuat akun/transaksi atau mengubah sandi. Termasuk query Docker baca-saja untuk ID sintetis dan render template galat. Hasil: **72 halaman/keadaan × 360/768/1440 = 216 screenshot**, mencakup login, portal peran, pengelolaan akun/data induk, seluruh keluarga halaman Materi/Tugas/Perpustakaan dan keadaan 403/404/409. Tiga keadaan 429/500/503 memakai render template asli melalui fixture browser terisolasi; bukan bukti mematikan layanan utama. Sebanyak 44 halaman mempunyai pasangan sebelum/sesudah dengan viewport sama di `tmp/acceptance/visual-bk/`. Screenshot representatif ditinjau, termasuk detail/formulir dan perbaikan overflow sandi admin.

Keyboard/fokus/label, reduced motion dan CSS zoom 200% diperiksa; run berhasil tidak memiliki overflow halaman, galat JavaScript atau resource gagal. Setelah kedua container dibuat ulang, hash seluruh model enam modul/peran/11 berkas privat cocok; `last_login` dikecualikan karena login browser. Seed ulang setelah ada kasus juga tidak mengubah data. Delapan berkas lama dan data fondasi/Materi/Tugas/Perpustakaan dipertahankan; tiga bukti BK baru terpisah. Belum mencakup scanner/telepon/tablet fisik, browser lain, zoom native, seluruh pembaca layar, putus jaringan fisik, crash host, beban sekolah, restore operasional, produksi atau sertifikasi aksesibilitas. CI tersedia di `.github/workflows/foundation.yml`; belum dijalankan di GitHub karena tidak ada push.

Penguncian ulang dependensi (hanya setelah memeriksa rilis/kompatibilitas) memakai `scripts/lock_dependencies.py` dalam image Python yang sama, kemudian build dan jalankan uji. Perubahan lock tidak otomatis memperbarui seluruh stack.

## Dokumen dan kesinambungan

Baca `AGENTS.md` dan `docs/PROJECT_STATE.md` sebelum sesi berikutnya. Pembaruan UI dan tahap 8 BK yang didahulukan memiliki bukti teknis terpisah; tahap 5 Kurikulum/LMS tersedia dan teruji lokal; tahap 6 Ujian menunggu instruksi sesi berikutnya. AI tetap paling akhir setelah inti diterima; tidak ada fitur, dependensi, konfigurasi atau integrasi AI yang ditambahkan. Jangan memublikasikan PDF, ekstraksi sumber, lampiran, backup, data nyata atau rahasia. `docs/sources/` diabaikan Git; turunan kebijakan pada dokumen BK tetap membutuhkan tinjauan izin sebelum publikasi.

Revisi BK relasi langsung: suite 180 pengujian PostgreSQL lulus; alur dua akun demo, batas database/konkurensi, migrasi konflik, pengiriman tertunda dan riwayat diuji. Rincian bukti dan batasan di docs/PROJECT_STATE.md.

Audit visual revisi: 124 halaman/keadaan pada 360/768/1440 px, 1488 screenshot dan 1860 pemeriksaan normal/hover/aktif/fokus, tanpa overflow/aksen terlarang/galat JS/resource. Tiga keadaan galat memakai fixture template; sisanya HTTP nyata. Label portal akhir diperiksa lagi tersendiri. PDF A4 ditinjau visual; semua hash model/peran/14 berkas cocok sesudah kedua container dibuat ulang. Batas pengujian perangkat, browser lain dan zoom native tetap dicatat di PROJECT_STATE.
