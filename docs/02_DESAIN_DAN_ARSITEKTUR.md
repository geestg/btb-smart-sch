# Desain bersama dan arsitektur

## 1. Aturan visual wajib
Arah bersih, profesional, sky blue + white + black. Komposisi 60–30–10 merupakan panduan permukaan: 60% putih/putih kebiruan untuk membaca, 30% sky lembut untuk navigasi/panel pendukung, 10% biru kuat dan elemen gelap untuk penekanan. Hitam terutama untuk teks dan ikon. Jangan memaksakan rasio pada setiap kartu.

| Token | Nilai | Penggunaan |
|---|---|---|
| canvas | `#F7FBFF` | Latar aplikasi |
| surface | `#FFFFFF` | Bidang baca dan formulir |
| sky_soft | `#E0F2FE` | Navigasi/panel pendukung |
| sky | `#7DD3FC` | Aksen ringan; bukan teks kecil pada putih |
| primary | `#0369A1` | Aksi utama |
| primary_hover | `#075985` | Hover aksi utama |
| text | `#111827` | Teks dan ikon utama |
| text_muted | `#475569` | Keterangan pendukung |
| border | `#E2E8F0` | Border netral tipis untuk permukaan/kontrol; menggantikan tint biru sesuai koreksi pemilik |
| focus | `#0284C7` | Fokus keyboard |

Simpan sebagai CSS custom properties pada satu berkas token; komponen mengacu token, bukan menyalin hex. Warna semantik sukses/peringatan/galat boleh ditambah secara terbatas dan dicatat, disertai teks/ikon; warna saja tidak boleh menjadi satu-satunya penanda.

**Koreksi visual wajib untuk seluruh halaman sekarang dan berikutnya:** kartu memakai bidang bersih, border netral tipis dan bayangan netral lembut. Dilarang memakai garis biru pada tepi atas/sudut kartu, garis vertikal di sisi teks/banner/ringkasan/deskripsi, atau bingkai/garis dekoratif pada navigasi/tab aktif. Larangan juga berlaku bila pola dibuat dengan pseudo-element, gradient berbentuk garis, outline dekoratif, inset box-shadow, serta variasi hover/active. Jangan menyiasatinya dengan warna aksen lain untuk pola dekoratif yang sama. Edit aturan asal; jangan menumpuk override atau `!important` untuk menutup pola lama.

Navigasi aktif cukup memakai warna teks, ketebalan huruf atau latar sky lembut **tanpa bingkai/garis**. Blok informasi memakai hierarki teks, spacing dan latar; tidak memakai garis vertikal. Gradasi sky lembut yang mengisi area luas tetap boleh, bukan sebagai garis/pita tepi. Sepuluh peran token tetap dipakai; perubahan nilai border ke abu-abu netral merupakan koreksi terbaru pemilik, sembilan warna wajib lainnya tetap sama. Bayangan permukaan memakai RGB netral, tanpa inset dekoratif.

**Pengecualian fungsional yang wajib dipertahankan:** `:focus-visible` biru 3 px, indikator skip link saat fokus, batas kontrol yang dapat dikenali, serta penanda status/validasi penting. Fokus keyboard tidak boleh dihapus demi tampilan bersih. Galat tetap memiliki teks pemulihan, warna semantik dan latar yang terbaca; tidak bergantung pada garis sisi. Ikon layanan, tautan dan tombol primer tetap boleh berwarna biru.

Liquid glass hanya header, navigasi atau panel ringkasan terpilih: putih 75–90%, blur 10–16 px jika didukung, fallback solid. Jangan menumpuk efek kaca atau menerapkannya pada soal, isi materi, tabel padat dan catatan BK. Jika keterbacaan turun, gunakan permukaan solid.

Morphing tab/tombol/panel 160–240 ms; hormati `prefers-reduced-motion`; kontrol tidak bergeser saat dipakai. Tidak ada animasi dekoratif berulang selama ujian. Perubahan layout jangan menggeser tombol kirim ketika siswa mengklik.

Font sans-serif konsisten, utamakan system font agar tidak bergantung CDN. Spacing kelipatan 4/8 px; radius kartu 16–20 px; satu aksi utama per area. Bila Flutter kelak diperlukan, ThemeData memakai padanan token yang sama dan pola native mobile, bukan layout desktop yang diperkecil.

## 2. Komposisi halaman
Penyempurnaan visual bersama menggunakan token yang sama: isi 16 px, kontrol/metadata utama 15 px, label sekunder minimal 14 px pada skala normal. Hero dipadatkan; ringkasan portal mengambil data nyata sesuai peran, dengan penugasan aktif. Header/navigasi dan panel akun boleh memakai glass putih 88%/blur 12 px, tidak bersarang; isi, tabel dan formulir tetap solid. Gradasi sky lembut, bayangan kartu dan ikon SVG lokal dicatat di tokens.css/komponen bersama tanpa library baru. Kartu layanan aktif/future dibedakan kepadatannya; perubahan hover tidak menggeser kontrol. Pengelolaan tetap Django admin yang diberi tema sama, formulir fluid dan ringkasan administrasi nyata. Lebar halaman baca/formulir dibatasi sesuai aktivitas; tabel tetap bergeser di wadahnya.

- Header: identitas sekolah, judul layanan, kembali ke portal, notifikasi dan akun. Logo hanya dari aset resmi; jangan membuat logo pengganti yang seolah resmi.
- Portal: kartu tujuh layanan sesuai izin, nama dan fungsi singkat, status ketersediaan. Ringkasan mengambil data nyata atau kosong yang jujur.
- Desktop: navigasi konsisten dan area baca lapang; tabel boleh scroll horizontal di wadahnya.
- Mobile: navigasi ringkas, kontrol sentuh layak, formulir satu kolom, kartu ringkasan. Jangan memaksa seluruh halaman scroll horizontal.
- Ujian: tampilan tenang, soal pada permukaan solid, nomor soal, status simpan, timer, navigasi dan pengumpulan yang jelas. Fitur chat AI tidak tersedia.
- BK: identitas, status verifikasi, riwayat dan publikasi mudah dibedakan; tidak ada papan peringkat pelanggaran atau visual mempermalukan siswa.

Komponen bersama minimum: button, input/select/textarea, label dan error, card, table, pagination, badge status, dialog konfirmasi, empty state, alert dan navigation. Jangan membuat perpustakaan komponen besar sebelum ada pemakaiannya.

| Pemakaian nyata | Sumber komponen |
|---|---|
| Warna, glass, bayangan, radius, durasi | `app/static/css/tokens.css`; border netral sesuai koreksi terbaru, warna identitas/fokus tetap |
| Header aktif, tautan portal, pesan dan bidang baca/formulir | `app/templates/base.html`, `app/static/css/app.css`; nama visual BK diringkas di navigasi, label aksesibilitas tetap lengkap |
| Ikon tujuh layanan | `app/templates/components/service_icon.html`, SVG inline lokal, bukan logo resmi |
| Pengelolaan | `app/templates/admin/base_site.html`, `admin/school_index.html`, `app/static/css/admin.css`; Django admin yang sama, satu tema terang |
| Form sibuk, validasi, tabel/paginasi | `app/static/js/forms.js`, kelas CSS bersama dan pagination Materi; server tetap idempoten/otoritatif |
| BK | Bidang solid untuk sumber, laporan, audit, konseling dan ringkasan; status verifikasi/publikasi terpisah, tanpa pemeringkatan siswa |

Tombol dapat berubah radius 10→14 px saat hover (200 ms); batas ukurannya tetap. Ikon kartu boleh berotasi ringan; tidak ada gerak berulang, efek kursor atau partikel. Header bukan overlay yang menutupi form. Django admin memakai form fluid dan grid ringkasan; pembatas lebar minimum bawaan yang menimbulkan overflow pada pembesaran dinonaktifkan melalui CSS bersama.

Komponen baca BK: indeks ringkas 25 topik; satu topik dalam bidang solid maksimum 920px, teks 16px/line-height1,85, daftar HTML bernomor/bertingkat dan anchor per ketentuan. Cuplikan pencarian ringkas; rujukan halaman/versi terlihat. Kotak masuk, formulir relasi/surat dan audit memakai reading-panel/form/pesan bersama, tanpa stylesheet modul/garis aksen baru. Status publikasi, pengiriman dan dibaca ditulis jelas, tidak diwakili warna saja. PDF memakai A4 terpisah dari CSS aplikasi, font terkemas lokal dan penanda CONTOH tanpa aset sekolah yang belum disahkan.

BK Orang Tua: dua bagian utama Skor anak dan Kotak masuk BK, ditentukan langsung dari akun yang masuk. Nama/kelas/skor nyata terlihat, rincian catatan memakai details/summary native agar halaman kecil tetap ringkas; tidak ada pemilih anak, pengganti atau kartu penjelasan mandat petugas. Halaman belum terhubung memberi pesan untuk menghubungi BK. Komponen/fokus bersama dipertahankan, tanpa CSS framework/aksen garis baru.

LMS memakai daftar topik berurutan, heading tujuan/aktivitas, tautan modul asal dan tabel rekap. Form/filter/status/paginasi memakai komponen bersama, tanpa stylesheet/framework baru. Tabel rekap hanya bergeser di wadah yang dapat difokuskan; header navigasi LMS aktif memakai latar sky tanpa bingkai dekoratif. Empty state tidak menampilkan persentase 0/0; sumber yang ditarik ditandai belum tersedia dan tidak diberi tautan siswa.


Pola LMS berdasarkan peran: siswa memakai kartu mapel ringkas (satu ruang maksimal640px), konteks kelas/periode dan filter hanya bila pilihannya lebih dari satu. Guru memakai kartu dengan status serta aksi sesuai penugasan; Kurikulum memakai tabel cakupan dan filter periode/kelas. Topik dan riwayat memakai details/summary native, grid yang membungkus judul panjang, satu label buka/tutup, dan kelompok sumber solid. Posisi urutan hanya pada kontrol pengaturan guru; minggu adalah konteks baca. Akun multiperan memilih ruang kerja yang scope-nya diperiksa server dan dibawa navigasi/paginasi.

Aset CSS/JS aplikasi ditautkan lewat versioned_static (SHA-256 isi16 digit), dihitung sekali per proses image lokal. Template base/admin/500/503 memakai tag yang sama tanpa query database. Sesudah perubahan source, build/up Docker tetap diperlukan; versi URL mengikuti isi baru agar stylesheet lama tidak digunakan pada HTML baru. Tidak menambah override atau menyembunyikan indikator fokus untuk mengatasi gejala aset lama. Beranda BK umum mengutamakan aturan/katalog, buku diri untuk siswa, tindakan sesuai mandat untuk petugas, dan skor/kotak masuk langsung untuk Orang Tua.

## 3. Penerimaan UI
Periksa ukuran 360, 768 dan 1440 px sebagai sampel, keyboard tanpa mouse, fokus, label form, kontras teks, zoom 200%, dan reduced motion. Sasaran desain aksesibilitas setara WCAG AA, tetapi jangan mengklaim sertifikasi tanpa audit. Dialog mengelola fokus dan kembali ke pemicu setelah ditutup. Tombol sibuk mencegah kiriman berulang tanpa menghilangkan konteks. Pesan kesalahan tidak hanya berupa kode server.

Periksa screenshot normal, hover, aktif/current dan fokus keyboard pada login, portal setiap peran, admin serta daftar/detail/form/riwayat/konfirmasi/galat setiap modul; jangan hanya portal. Audit sumber meliputi token, stylesheet bersama/admin, template, style inline, pseudo-element, gradient, outline dan bayangan inset. `scripts/visual_audit.cjs --decorations` memeriksa computed style dan fokus nyata pada data sintetis yang sudah ada, tanpa menulis data bisnis. Pemeriksaan otomatis tetap disertai peninjauan screenshot representatif; bayangan netral bawaan input bukan aksen biru dekoratif.

## 4. Arsitektur awal yang dipilih
**KEPUTUSAN TEKNIS AWAL, bukan ketetapan proposal:** Django modular monolith + PostgreSQL + template server + CSS dan JavaScript seperlunya. HTMX opsional bila memberi manfaat konkret. Pilihan ini mengurangi komponen operasi dan memanfaatkan autentikasi, ORM, migrasi dan transaksi dalam satu framework. Tidak perlu REST API untuk setiap halaman internal; API dibuat ketika klien peserta atau interaksi khusus memerlukannya.

Satu aplikasi, satu origin, satu database; modul dipisah pada batas bisnis. Portal tidak perlu SSO eksternal karena identitas sudah bersama. Jangan menambahkan Keycloak, Redis, Celery, Kafka, Elasticsearch atau database vektor terpisah pada tahap fondasi. Proses background ditambahkan ketika ada pekerjaan terukur yang memerlukannya; keputusan AI/indexing dibuat pada tahap AI.

Struktur sasaran, dibuat bertahap:
```text
AGENTS.md
README.md
compose.yaml
.env.example
app/
  config/
  modules/
    accounts/
    academics/
    materials/
    assignments/
    library/
    learning/
    exams/
    counseling/
    guardians/
  templates/
  static/css/tokens.css
  static/js/
  tests/
infra/
  Dockerfile
scripts/
docs/
```
Jangan membuat seluruh folder modul beserta kode kosong pada tahap pertama. Penamaan boleh disesuaikan konvensi framework tanpa mengubah batas bisnis.

## 5. Docker lokal
Tahap fondasi membutuhkan layanan `web` dan `db`, named volume database dan berkas privat. Database tidak dibuka ke jaringan umum. Bind akses pengembangan ke loopback secara default; akses LAN untuk uji perangkat dibuat secara eksplisit dengan pengaturan host/CSRF dan perlindungan yang sesuai. Jangan menggunakan kata sandi produksi pada lokal.

Sediakan Dockerfile dengan versi base terpilih, compose, healthcheck aplikasi dan database, `.dockerignore`, `.env.example` tanpa rahasia, serta petunjuk PowerShell untuk Docker Desktop. Catat prasyarat virtualisasi/WSL2 yang benar-benar berlaku saat pemasangan; jangan menganggap Docker tersedia di komputer pengguna.

Konfigurasi minimum: secret aplikasi, mode debug, allowed hosts, trusted origins, koneksi PostgreSQL, timezone, penyimpanan privat, batas unggahan. Kredensial admin dibuat melalui perintah interaktif/secret lokal, bukan password tetap dalam seed. Data contoh sintetis dapat dimuat idempoten melalui perintah khusus dev.

Dokumentasikan urutan build/start → migrasi → admin → seed demo opsional → pemeriksaan kesehatan. Migrasi eksplisit dan dapat ditelusuri, bukan dijalankan berulang oleh setiap worker. Restart container tidak boleh menghilangkan database/berkas. Bedakan stop biasa dari penghapusan volume; jangan menyarankan `down -v` untuk troubleshooting rutin.

## 6. Keamanan dan operasi yang proporsional
Gunakan autentikasi sesi framework; cookie HttpOnly, Secure pada HTTPS dan SameSite yang sesuai. CSRF untuk aksi browser; validasi objek pada server; rate limit login dan endpoint sensitif. Gunakan ORM/parameterized query, template escaping dan sanitasi konten kaya bila diizinkan. Format unggahan dibatasi sesuai kebutuhan, nama acak, batas ukuran dan penyimpanan di luar static publik.

Dokumentasikan log dan audit tanpa token/password/isi konseling di log umum. Lampiran berbahaya tidak dieksekusi atau dirender sebagai HTML aktif. Rahasia melalui environment/secrets di lingkungan tujuan. HTTPS diwajibkan untuk layanan nyata; localhost development dipisahkan jelas.

Uji yang bernilai: izin lintas kelas/anak, integritas pinjaman, koreksi poin, pengumpulan idempoten, koneksi terputus, pemulihan data. Jangan menambah test sepele yang hanya mengulang konstanta desain atau membuktikan framework bekerja.

## 7. Migrasi kemudian
Gunakan image aplikasi yang sama dengan konfigurasi lingkungan berbeda. Tahapan: inventaris → backup terverifikasi → restore percobaan → konfigurasi database/berkas/HTTPS → migrasi skema → smoke test → pembekuan penulisan saat cutover → sinkronisasi akhir → pemeriksaan jumlah/hash → pengalihan akses → pemantauan. Jangan menggabungkan migrasi server dengan perubahan fitur besar.

Backup mencakup database, berkas dan konfigurasi pemulihan yang aman. Salinan terpisah dari volume produksi. Retensi, RPO/RTO dan pemilik operasi ditetapkan sekolah; belum merupakan SLA. Bukti restore mencakup login, materi, pinjaman, ujian dan BK yang konsisten. Jika rollback diperlukan setelah ada tulisan baru, cegah kehilangan data melalui rekonsiliasi; jangan langsung memulihkan backup lama di atas data baru.

Reverse proxy dan object storage ditambahkan ketika lingkungan tujuan membutuhkannya. Integrasi penyimpanan memakai mekanisme standar framework; jangan membuat layer abstraksi untuk kebutuhan hipotetis. Cloud hanya pilihan hosting, bukan komponen bisnis wajib.
