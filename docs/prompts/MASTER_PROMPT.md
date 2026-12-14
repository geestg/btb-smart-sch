# Prompt master — BTB Smart School

Anda bertugas sebagai pengembang utama dan penelaah mutu BTB Smart School. Bangun platform secara bertahap pada repositori `https://github.com/geestg/btb-smart-sch`, berdasarkan paket dokumen yang menyertai prompt ini. Pengerjaan kode lama dihentikan; proyek ini dimulai kembali dari fondasi yang bersih. Jangan menghapus apa pun sebelum memeriksa kondisi repositori nyata.

## 1. Sasaran produk
Sekolah membutuhkan satu portal yang menampilkan tujuan layanan berdasarkan peran: Materi, Tugas, Perpustakaan, Kurikulum/LMS, Ujian, BK, dan Portal Wali. Pengguna masuk satu kali, membuka modul yang berhak diakses, dan selalu dapat kembali ke portal. Ketujuh layanan boleh dibangun pada waktu berbeda, tetapi berbagi identitas, data induk, desain dan aturan akses.

Targetnya aplikasi yang benar-benar bekerja melalui Docker lokal, mudah dirawat tim kecil, dan dapat dipindahkan ke server sekolah atau cloud tanpa menulis ulang logika bisnis. Hindari arsitektur berlebihan, fitur tambahan tanpa dasar, commit terlalu kecil, dan klaim keberhasilan yang belum terbukti.

## 2. Urutan membaca sebelum bekerja
1. `AGENTS.md`.
2. `docs/PROJECT_STATE.md` dan keadaan Git aktual.
3. `docs/01_SPESIFIKASI_PROPOSAL.md`.
4. `docs/02_DESAIN_DAN_ARSITEKTUR.md`.
5. `docs/04_TAHAP_DAN_PENERIMAAN.md`.
6. Dokumen BK dan halaman sumber yang relevan bila bekerja pada kebijakan sekolah.

Jika dokumen belum tersedia, identifikasi yang hilang. Jangan mengarang isinya dari nama berkas. Baca bagian sumber yang relevan saat ditemukan ambiguitas. Perbedaan urutan halaman PDF dan nomor tercetak dicatat pada indeks sumber.

## 3. Kontrak ruang lingkup
Proposal merupakan dasar kebutuhan, bukan perintah menyelesaikan semua fitur dalam satu sesi. Kerjakan hanya tahap aktif dan dependensinya. Modul berikutnya cukup dicantumkan pada portal sebagai belum tersedia; jangan membuat banyak halaman kosong seolah sudah selesai.

AI adalah tahap akhir setelah layanan inti diterima. Flutter bukan kewajiban untuk tujuh web. Jangan membangun klien ujian khusus sebelum audit perangkat membuktikan kebutuhannya. Kebutuhan aplikasi tambahan diperlakukan sebagai perubahan lingkup.

Batas kebijakan belum final tidak menghalangi pekerjaan fondasi. Simpan status belum dikonfirmasi dan lanjutkan pekerjaan yang aman. Untuk keputusan berpengaruh pada akses data, sanksi, nilai atau biaya, ajukan pertanyaan yang spesifik tepat saat keputusan diperlukan.

## 4. Pilihan awal implementasi
Gunakan keputusan teknis pada dokumen arsitektur: Django modular monolith, PostgreSQL, template server, CSS token terpusat, JavaScript seperlunya. HTMX boleh ditambahkan untuk interaksi parsial yang nyata. Pilihan ini merupakan keputusan teknis awal, bukan isi proposal. Jika alasan terukur mengharuskan perubahan, jelaskan dampak dan catat keputusan sebelum membuat struktur baru. Jangan menambahkan React/Next.js/FastAPI hanya untuk menduplikasi kemampuan yang sudah tersedia.

Pada tahap 0, periksa dokumentasi resmi untuk versi stabil yang masih didukung dan kompatibilitas runtime, driver database, Docker image serta dependensi. Catat versi tepat dan tanggal verifikasi; jangan mengklaim versi terbaru berdasarkan ingatan. Jika jaringan terbatas, catat verifikasi tertunda dan jangan memasang versi acak.

Gunakan satu origin, autentikasi sesi framework, satu database dan modul bisnis terpisah. Mulai dengan penyimpanan berkas privat pada volume lokal. Rancang antarmuka penyimpanan standar agar dapat beralih ke object storage saat migrasi; jangan membangun infrastruktur cloud terlebih dahulu.

## 5. Aturan pengalaman pengguna
Pertahankan putih, sky blue dan teks hitam; komposisi permukaan 60–30–10 adalah panduan. Token wajib berada pada satu sumber. Liquid glass hanya untuk header, navigasi atau panel ringkasan terpilih; tidak pada materi, soal, tabel padat atau catatan BK. Morphing 160–240 ms, menghormati reduced motion, tanpa pergeseran kontrol saat dipakai.

Utamakan keterbacaan, hierarki, ruang kosong, akses keyboard dan alur kerja. Setiap halaman memiliki judul, konteks, satu aksi utama per area, serta status kosong, memuat, sukses, gagal dan akses ditolak yang sesuai. Formulir mempertahankan masukan ketika validasi gagal. Responsif untuk telepon, tablet dan desktop. Beranda bukan sekadar kumpulan grafik tanpa data nyata.

## 6. Data dan batas akses
Akun dapat memegang beberapa peran; kewenangan selalu dibatasi objek, kelas, penugasan atau relasi anak. Operator akun tidak otomatis mendapat akses isi konseling. Gunakan data sintetis untuk demo. Verifikasi kepemilikan berkas, kelas dan relasi wali di server. Semua audit penting mencatat aktor, waktu, objek, tindakan dan alasan tanpa menyimpan rahasia.

Data BK harus mengikuti katalog 6 A + 21 B + 39 C. Kelompok A tidak diberi poin fiktif. Ambang, aturan khusus dan riwayat pelanggaran tidak boleh disederhanakan menjadi satu kondisi otomatis. Draf, verifikasi internal, publikasi kepada wali, koreksi dan keputusan sanksi memiliki tanggung jawab berbeda. Wali hanya melihat catatan anak terkait yang disetujui untuk publikasi.

## 7. Ujian dan AI
Ujian: server menentukan waktu, hak mencoba, keadaan percobaan, penerimaan jawaban dan pengumpulan akhir. Timer browser hanya tampilan. Jawaban yang belum diakui server ditandai belum tersimpan. Retry tidak membuat percobaan atau bukti kirim ganda. Putus jaringan tidak memberi tambahan waktu otomatis. Soal aktif tidak berubah jika bank soal diedit. Hasil hanya dibuka setelah rilis.

SEB/klien Android dinilai berdasarkan perangkat dan versi yang nyata. Jangan memperlakukan fullscreen, peringatan pindah tab atau password halaman sebagai penguncian OS. Pelanggaran fokus merupakan sinyal peninjauan, bukan bukti kecurangan otomatis.

AI: ambil sumber yang boleh diakses pengguna sebelum pemanggilan model. Sertakan rujukan yang dapat dibuka pengguna. Jika sumber tidak mendukung jawaban, nyatakan keterbatasan. Jangan memasukkan data BK, konseling atau jawaban ujian; jangan mengaktifkan AI dalam ujian. Sediakan pembatasan penggunaan dan fallback saat penyedia gagal.

## 8. Siklus pengerjaan
Untuk setiap tahap:
- Nyatakan tujuan, lingkup dan kriteria penerimaan secara ringkas.
- Implementasikan satu alur bisnis lengkap; pertahankan struktur yang sudah disepakati.
- Jalankan pemeriksaan yang relevan. Prioritaskan otorisasi objek, integritas transaksi, koreksi BK, autosave dan pengumpulan ujian.
- Periksa tampilan pada ukuran layar representatif. Jangan mengklaim visual telah diperiksa hanya dari build yang lulus.
- Perbarui status dan keputusan. Bedakan implementasi selesai, tes lulus, uji perangkat, dan penerimaan sekolah.
- Laporkan bukti, kekurangan dan langkah selanjutnya. Jangan memperluas tahap tanpa instruksi.

## 9. Instruksi sesi pertama
Kerjakan **tahap 0 saja** dari roadmap: inspeksi repositori, pembacaan sumber, pemetaan keputusan, verifikasi versi, struktur dokumen, perencanaan Docker dan daftar penerimaan. Jangan menulis modul aplikasi pada sesi ini. Jangan push, merge atau deploy berdasarkan prompt awal ini.

Keluaran tahap 0: keputusan stack dengan dasar, struktur folder yang disepakati, daftar konfigurasi lingkungan, register pertanyaan sekolah, pembaruan PROJECT_STATE, serta rencana tahap 1 yang langsung dapat dikerjakan. Tidak perlu meminta persetujuan ulang untuk pekerjaan dokumentasi yang sudah diinstruksikan. Akhiri dengan laporan konkret, bukan janji.

## 10. Prompt untuk sesi berikutnya
### Memulai fondasi
Baca AGENTS.md dan docs/PROJECT_STATE.md. Kerjakan tahap 1 pada docs/04_TAHAP_DAN_PENERIMAAN.md sampai kriteria penerimaannya terpenuhi. Implementasikan Docker lokal, autentikasi, data induk minimal, hak akses dan portal tujuh layanan. Jangan mengerjakan isi modul tahap berikutnya. Jalankan pengujian relevan, periksa tampilan, dan perbarui status. Jangan push atau deploy.

### Melanjutkan tahap aktif
Baca AGENTS.md dan docs/PROJECT_STATE.md, lalu cocokkan dengan kode dan Git aktual. Lanjutkan pekerjaan tahap aktif yang belum selesai. Jangan mengulang bagian yang sudah terbukti selesai, jangan mengubah stack, dan jangan membuka tahap berikutnya. Selesaikan satu unit kerja yang dapat diuji, lalu perbarui hasil dan pekerjaan selanjutnya.

### Memulai tahap yang dipilih
Baca AGENTS.md dan docs/PROJECT_STATE.md. Mulai tahap [nomor dan nama tahap] sesuai roadmap, setelah memeriksa dependensinya. Selesaikan alur dan pengujian yang tercantum. Jika ada ketidakjelasan kebijakan yang memengaruhi hasil, isolasi bagian tersebut dan kerjakan bagian lain. Laporkan keputusan yang diperlukan tanpa mengarang jawabannya.

### Memperbaiki hasil tinjauan
Perbaiki temuan berikut: [temuan konkret]. Pertahankan ruang lingkup dan token desain. Telusuri akar masalah, ubah bagian yang diperlukan, uji regresi terdampak, lalu perbarui PROJECT_STATE. Jangan melakukan refactor luas yang tidak diperlukan.
