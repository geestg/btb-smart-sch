# Tahap pembangunan dan kriteria penerimaan

## Prinsip
Prioritas terbaru pemilik: penyempurnaan UI bersama, kemudian **tahap 8 BK didahulukan** sesudah tahap 4. Tahap 5 Kurikulum/LMS telah diimplementasikan sesudah BK, ujian serta layanan berikutnya mengikuti dependensi, dan AI tetap paling akhir sesudah seluruh layanan inti selesai dan diterima. Nomor tahap di bawah tetap dipertahankan untuk ketertelusuran.
Satu tahap aktif; tahap dapat dibagi menjadi beberapa sesi. Status selesai implementasi bukan persetujuan sekolah. Jangan memaksakan tenggat harian atau jumlah commit. Jika sesi habis, serahkan keadaan nyata melalui PROJECT_STATE, bukan menyatakan selesai.

Tahap 0–5 sejalan dengan kelompok hari kerja 1–55 proposal; tahap 6–10 dengan 56–125; tahap 11 dengan 126–150. Pembagian ini rencana teknis, bukan perubahan kontrak durasi.

## Tahap 0 — pemetaan dan keputusan awal
Keluaran: inspeksi Git, daftar sumber, kebutuhan tujuh modul, matriks akses awal, versi stack terverifikasi, struktur folder, rencana Docker, register pertanyaan dan PROJECT_STATE. Tidak menulis aplikasi pada sesi prompt master pertama.

Lulus bila tidak ada fakta sumber yang dicampur dengan asumsi; kebutuhan sumber dan keputusan belum final dapat ditelusuri; tahap 1 memiliki keluaran dan cara verifikasi yang konkret. Bila versi belum dapat diverifikasi, catat hambatan tanpa mengklaim tahap sepenuhnya lulus.

## Tahap 1 — Docker, identitas, data induk dan portal
Bangun Dockerfile/compose, PostgreSQL persisten, konfigurasi lokal, healthcheck, migrasi, akun/peran, kelas/mapel/semester minimal, penugasan, portal dan navigasi bersama. Buat token desain dan komponen yang dipakai portal. Modul lain ditandai belum tersedia.

Lulus: startup dari dokumentasi pada lingkungan bersih; migrasi berhasil; restart mempertahankan data; login/logout berjalan; menu sesuai peran; URL terlarang ditolak; data demo jelas sintetis; rahasia tidak masuk Git; layout mobile/desktop dan keyboard diperiksa. Catat perintah aktual serta hasilnya.

## Tahap 2 — Materi
Bangun daftar, filter, detail, unggah privat, penetapan kelas/mapel/minggu, draf/publikasi/arsip dan akses siswa. Gunakan kelas dan identitas tahap 1.

Lulus: guru menerbitkan, siswa kelas yang tepat mengakses, siswa kelas lain ditolak termasuk unduhan; validasi unggahan dan error state bekerja; penggantian/arsip tidak menimbulkan tautan rusak yang tidak dijelaskan. Jangan menambahkan AI.

## Tahap 3 — Tugas
Bangun instruksi, tenggat, pengumpulan, versi revisi, bukti, umpan balik dan rekap. Konfirmasi aturan yang diperlukan sebelum menerapkan penalti atau nilai akhir.

Lulus: tugas dapat dikerjakan sampai dinilai; retry tidak menggandakan pengumpulan; riwayat revisi utuh; siswa hanya melihat miliknya; tenggat berbasis waktu server; unggahan gagal dapat diperbaiki tanpa kehilangan konteks.

## Tahap 4 — Perpustakaan
Bangun katalog/eksemplar, impor berpratinjau, barcode, pinjam/kembali dan metadata izin koleksi digital. Barcode USB cukup sebagai input keyboard pada awal, lalu diuji dengan perangkat nyata.

Lulus: barcode unik; impor ulang terkendali; dua transaksi bersamaan tidak menghasilkan pinjaman aktif ganda; pengembalian idempoten; koleksi digital privat dan berizin; batas pinjam tidak dibuat tanpa dasar. Perangkat scanner yang belum diuji dicatat.

## Tahap 5 — Kurikulum dan LMS awal
Implementasi: ruang per penugasan, rencana draf/terbit, topik/minggu berurutan, referensi Materi/Tugas asli, rekap siswa/kelas dan mandat peninjauan Kurikulum. Definisi progres menghitung Tugas unik terbit/arsip dan versi pengumpulan terkini, tanpa nilai salinan. Sisakan integrasi hasil ujian sebagai dependensi eksplisit tahap 6.

Lulus: rekap konsisten dengan data sumber dan tidak membuka kelas terlarang; tidak ada angka progres palsu; laporan mempunyai filter dan definisi; ketiadaan hasil ujian terlihat jujur.

## Tahap 6 — ujian web dan integrasi LMS
Bangun bank soal berversi, jadwal/peserta/kode, percobaan, autosave, timer server, submit idempoten, bukti, pantauan, penilaian/rilis hasil. Hubungkan hasil ke LMS tanpa menduplikasi kebenaran nilai.

Lulus: ujian end-to-end dengan data sintetis; refresh melanjutkan percobaan; jam klien salah tidak mengubah tenggat; autosave out-of-order tidak menimpa versi baru; submit bersamaan menghasilkan satu bukti; waktu habis menutup perubahan; hasil belum rilis tidak bocor; dua tab dan jaringan putus ditangani sesuai kebijakan. Jangan mengklaim penguncian OS.

## Tahap 7 — klien aman dan matriks perangkat
Audit perangkat sekolah, tentukan mode yang disetujui, verifikasi dokumentasi resmi SEB/Android yang relevan, buat konfigurasi dan uji pada perangkat fisik. Pisahkan mode latihan dari mode ujian resmi. Aplikasi khusus hanya setelah kebutuhan dan lingkup disetujui.

Lulus per kombinasi perangkat yang disetujui: masuk, mulai, simpan, pindah aplikasi, keluar terbatas, jaringan putus, waktu habis, submit dan pemulihan pengawas diuji. Kombinasi belum diuji diberi status belum didukung, bukan dianggap lulus. Web tidak boleh mengklaim klien aman hanya dari User-Agent yang dapat dipalsukan; mekanisme verifikasi integrasi mengikuti dokumentasi resmi.

## Tahap 8 — BK
**Didahulukan sesudah penyempurnaan visual bersama dan tahap 4, atas instruksi terbaru pemilik; nomor tahap tetap 8.** Bangun aturan umum berdaftar isi/pencarian dari sumber, katalog 66 aturan, versi, buku pribadi siswa, laporan, verifikasi, total, pembinaan, riwayat, keputusan manual, koreksi, publikasi dan audit. Mandat kelas/individu memisahkan setiap kewenangan serta konseling privat; bukan otomatis dari peran atau penugasan mengajar. Instruksi pemilik 9 November 2026 mendahulukan akses wali khusus BK, relasi terverifikasi dan surat/kotak masuk; Portal Wali umum tetap tahap 9. Selesaikan hak akses dan pertanyaan kebijakan yang menghalangi perilaku produksi. Hal ambigu tidak diberi keputusan otomatis.

Lulus teknis lokal: kasus BK dokumen 03 yang berlaku untuk tahap ini; nilai sesuai sumber; seed idempoten; retry/verifikasi serentak tidak menggandakan poin; audit koreksi utuh; siswa hanya membuka publikasi dirinya yang masih disetujui; versi ditarik/koreksi dan bukti internal tertutup; mandat lintas kelas/unit/individu diuji; konseling tetap privat; tidak ada sanksi otomatis; persistensi setelah pembuatan ulang container serta UI/regresi terdampak diuji. Tambahan penerimaan BK: indeks topik terbaca/pencarian berjangkar, Orang Tua langsung satu akun–satu siswa, batas database/konkurensi, penerima langsung/tertunda, publikasi wali terpisah, PDF A4 CONTOH, pengesahan→pengiriman otomatis, retry tanpa nomor/notifikasi ganda, penarikan/penerbitan ulang serta pencabutan akses diuji. Daftar kebijakan belum disahkan mencegah klaim siap operasional penuh. BK didahulukan; tahap 5 kemudian diimplementasikan pada sesi terpisah. Hasil aktual masing-masing berada di PROJECT_STATE.

## Tahap 9 — Portal Orang Tua (nama sumber: Portal Wali)

Dependensi relasi langsung/verifikasi dan akses BK/kotak masuk telah didahulukan atas instruksi pemilik. Tahap9 umum belum selesai; gunakan GuardianLink dan identitas bersama, jangan membuat sistem relasi atau pengiriman kedua.
Bangun pengajuan/verifikasi relasi langsung oleh petugas, catatan yang dipublikasikan, pemberitahuan in-app dan pencabutan relasi. Pemberian akses tidak berdasarkan pencocokan nama saja.

Lulus: setiap akun Orang Tua hanya mengakses satu siswa terverifikasi, setiap siswa memiliki paling banyak satu penerima aktif; tebakan URL/ID ditolak; draf BK tidak muncul; koreksi/pencabutan publikasi diperbarui; relasi dicabut menutup akses; status telah dibaca tidak dianggap tanda tangan.

## Tahap 10 — penerimaan inti dan kesiapan operasional
Integrasikan tujuh layanan; uji akses, beban, backup/restore, migrasi percobaan, perangkat, pemantauan dasar, pelatihan dan panduan. Sediakan checklist penerimaan sekolah per modul dan catatan hasil aktual.

Uji beban 100 rutin dan 300 ujian sesuai proposal; 900 hanya bila jadwal menuntut. Tuliskan durasi, dataset, mesin, pola permintaan, error, p95 dan integritas jawaban. Kapasitas disimpulkan dari bukti, bukan jumlah akun seed. Tentukan target penerimaan sebelum pengujian bersama sekolah.

Lulus: restore benar-benar dicoba; risiko tersisa dan penanggung jawab jelas; inti diterima sekolah secara terdokumentasi. Jika tidak ada server tujuan, cukup verifikasi migrasi percobaan dan catat deployment belum dilakukan. Jangan melakukan deploy publik tanpa mandat.

## Tahap 11 — AI berbasis sumber dan serah terima akhir
Mulai setelah penerimaan inti. Pilih AI lokal/API berdasarkan inventaris, biaya aktual dan kebijakan data. Bangun indexing versi materi, retrieval berizin, ringkasan/Q&A, rujukan, kuota dan fallback.

Lulus: evaluasi pada pertanyaan yang disepakati; rujukan dapat dibuka dan mendukung jawaban; jawaban tanpa bukti dibatasi; uji antarkelas, prompt injection, materi dicabut, kuota dan provider gagal; tidak ada data BK/konseling/jawaban ujian masuk alur AI. Catat model/versi, konfigurasi, hasil, keterbatasan, biaya aktual dan panduan operasi.

## Format bukti setiap tahap
| Aspek | Isi yang wajib dicatat |
|---|---|
| Implementasi | Alur/fitur dan lokasi kode yang berubah |
| Uji otomatis | Perintah, tanggal, hasil, ringkasan gagal bila ada |
| Uji manual | Skenario, lingkungan/perangkat dan hasil |
| Keamanan | Akses terlarang yang diuji serta integritas transaksi relevan |
| Batasan | Belum dikerjakan, belum diuji, belum disetujui |
| Kelanjutan | Langkah berikutnya dan dependensinya |

Jangan membuat seluruh suite test ulang jika tidak ada perubahan atau alasan baru. Jalankan regresi yang sesuai lingkup. CI sederhana lint/test/build ditambahkan saat fondasi tersedia; cek Docker harus dibedakan dari cek aplikasi yang dijalankan di luar container.
