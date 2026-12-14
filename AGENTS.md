# BTB SMART SCH — aturan tetap pengembangan

## Tujuan dan sumber acuan
Bangun BTB Smart School untuk SMA Swasta Bintang Timur 1 Balige, dengan satu akun, satu portal, dan tujuh layanan web. Kerjakan dari awal pada repositori ini, jalankan melalui Docker lokal, dan pertahankan jalur migrasi ke server sekolah/cloud.

Baca `docs/PROJECT_STATE.md`, `docs/01_SPESIFIKASI_PROPOSAL.md`, `docs/02_DESAIN_DAN_ARSITEKTUR.md`, `docs/04_TAHAP_DAN_PENERIMAAN.md`; baca `docs/03_BK_DAN_TATA_TERTIB.md` saat mengerjakan BK. Periksa perubahan pengguna dan status Git sebelum mengedit.

Instruksi terbaru pemilik menentukan lingkup pengerjaan. PDF sumber menentukan fakta proposal dan tata tertib. Jika ada konflik yang berdampak pada hak akses, kebijakan, penilaian atau sanksi, catat konflik dan minta keputusan spesifik; lanjutkan bagian lain yang tidak bergantung padanya. Jangan mengubah isi kebijakan secara diam-diam.

## Batas kerja
- Satu tahap aktif. Selesaikan alur yang dipilih dari antarmuka, otorisasi server, penyimpanan, sampai pengujian. Jangan membangun seluruh platform sekaligus.
- Portal adalah pintu masuk tujuh modul, bukan tujuh sistem akun/database yang terpisah.
- Gunakan modular monolith; jangan menambahkan microservices, Kubernetes, message broker, event sourcing, atau beberapa framework frontend tanpa kebutuhan terukur.
- Tidak ada fitur pembayaran sekolah, absensi biometrik, integrasi Dapodik, chat WhatsApp, aplikasi native umum, analitik prediktif siswa, atau AI pemberi sanksi dalam lingkup awal.
- Jangan membuat tombol palsu, angka statistik rekaan, fungsi kosong berlabel selesai, atau data demo yang tampak seperti data nyata. Modul belum siap diberi status belum tersedia dan akses rutenya ditolak.
- Jangan menyalin kode proyek lama tanpa penilaian dan instruksi yang sesuai.
- Jangan menciptakan aturan sekolah, nilai poin, batas pinjaman, denda, bobot nilai, toleransi ujian, atau relasi wali.

## Mutu dan keamanan
- Hak akses diuji di server untuk setiap objek dan unduhan. Menyembunyikan menu tidak cukup.
- Jangan mengirim data siswa nyata, kredensial, catatan BK, dump database, lampiran atau PDF sumber internal ke repositori publik.
- Gunakan autentikasi framework yang terawat, hash kata sandi, CSRF, validasi masukan, cookie aman sesuai lingkungan dan pembatasan percobaan login. Jangan membuat kriptografi sendiri.
- Berkas pengguna disimpan privat; periksa ukuran, tipe yang diizinkan dan otorisasi. Nama berkas pengguna bukan path penyimpanan.
- Poin BK dihitung dari catatan sah yang terverifikasi, bukan dari draf. Publikasi kepada wali merupakan proses terpisah. Koreksi mempertahankan riwayat.
- Sanksi tetap keputusan petugas berwenang; sistem tidak otomatis menskors atau mengeluarkan siswa.
- Ujian menggunakan waktu server, penyimpanan jawaban yang terkonfirmasi, idempotensi pengumpulan, dan pemulihan sesi. Jangan menjanjikan browser biasa dapat mengunci OS.
- AI hanya memakai materi yang disetujui dan boleh diakses pengguna; BK individu, konseling dan jawaban ujian tidak masuk indeks/prompt AI.
- Jangan mengklaim lulus uji, siap produksi, mendukung seluruh perangkat, atau memiliki kapasitas tertentu tanpa bukti.

## Desain dan bahasa
Patuhi token dan batas efek pada `docs/02_DESAIN_DAN_ARSITEKTUR.md`. Bahasa antarmuka Indonesia yang jelas; pesan galat menjelaskan tindakan pemulihan. Semua kontrol nyata dapat dipakai dengan keyboard dan memiliki fokus terlihat. Tidak ada animasi berulang selama ujian. Hindari klaim pemasaran dan istilah teknis yang tidak membantu pengguna sekolah.

Jangan memakai aksen garis biru pada tepi atas/sudut kartu, garis vertikal di sisi informasi, atau bingkai/garis dekoratif pada navigasi aktif, termasuk variasi pseudo-element/gradient/outline/inset-shadow. Gunakan bidang bersih, border netral tipis menyeluruh dan latar sky lembut; perbaiki aturan asal tanpa tumpukan override. Fokus keyboard `:focus-visible` dan penanda validasi/status penting tetap jelas. Aturan ini juga berlaku untuk Kurikulum, Ujian dan halaman berikutnya.

## Git, dependensi dan dokumentasi
- Jangan menghapus pekerjaan pengguna, menjalankan reset destruktif, force push, merge, atau deploy tanpa mandat yang sesuai.
- Jangan membuat commit untuk setiap edit kecil. Jika commit diminta, kelompokkan perubahan menjadi satu unit kerja yang teruji dan koheren; jangan memaksakan jumlah commit.
- Push/PR hanya dalam lingkup instruksi pengguna. Jangan menyamakan izin membangun lokal dengan izin publikasi.
- Pin versi yang telah diverifikasi dan simpan lockfile. Hindari tag image `latest`. Jangan memperbarui seluruh dependensi hanya untuk terlihat baru.
- Setelah satu unit kerja selesai, perbarui `docs/PROJECT_STATE.md`; keputusan arsitektur cukup dalam tabel keputusan sampai kompleksitas memerlukan dokumen tersendiri.
- Jangan membuat banyak berkas status yang isinya berulang. Dokumentasi menjelaskan perilaku akhir, keterbatasan dan cara menjalankan, bukan riwayat percakapan.

## Protokol sesi
1. Baca keadaan nyata dan tetapkan tahap aktif serta kriteria selesai.
2. Susun rencana singkat, lalu kerjakan; jangan berhenti hanya pada rencana ketika implementasi diminta.
3. Uji jalur sukses, penolakan akses, kegagalan jaringan/transaksi yang relevan, dan regresi terdampak.
4. Laporkan perubahan, cara menjalankan, hasil uji aktual, batasan dan pekerjaan berikutnya.
5. Bila lingkungan tidak mendukung Docker atau perangkat fisik, nyatakan belum diuji dan berikan langkah verifikasi; jangan menganggap simulasi setara uji perangkat nyata.
