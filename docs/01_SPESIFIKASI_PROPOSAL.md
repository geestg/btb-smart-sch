# Penjabaran proposal BTB Smart School

## 1. Identitas dan batas dokumen
**SUMBER:** proposal tanggal 7 November 2026, 10 halaman, ditujukan kepada pimpinan SMA Swasta Bintang Timur 1 Balige, disusun Glen Situmorang, A.Md.T. Nomor halaman rujukan di dokumen ini merujuk halaman PDF proposal. Tata tertib memakai nomor tercetak.

Dokumen ini menerjemahkan proposal menjadi kebutuhan pengembangan. Alur status, skema data, endpoint dan pilihan stack yang diperinci di sini adalah **rancangan implementasi awal**, bukan tambahan kontrak atau klaim persetujuan sekolah.

## 2. Masalah, sasaran dan ukuran keberhasilan
**SUMBER, hlm. 2:** materi, tugas, ujian, perpustakaan dan bimbingan memerlukan akses konsisten dan riwayat yang dapat ditelusuri. Dasar perencanaan sekitar 900 akun siswa, staf dan wali terverifikasi; bukan 900 siswa dan bukan bukti 900 pengguna serentak.

Keberhasilan produk dibuktikan melalui alur: guru menerbitkan materi kepada kelas yang tepat; siswa menyerahkan tugas dan menerima bukti; petugas mencatat pinjaman tanpa stok ganda; guru menjalankan ujian yang pulih dari gangguan jaringan; BK memverifikasi dan memublikasikan catatan secara terkendali; wali mengakses anak terkait saja. AI menyusul setelah inti diterima.

## 3. Struktur portal dan navigasi
**SUMBER, hlm. 2–4; ARAH PENGGUNA:** satu portal, satu kali masuk, tujuh layanan. Beranda menampilkan sapaan, konteks tahun ajaran/semester, menu sesuai peran, pemberitahuan relevan dan akses kembali ke portal dari semua modul.

| Modul | Jalur usulan | Pengguna utama | Ketergantungan |
|---|---|---|---|
| Portal | `/portal/` | Semua akun aktif | Identitas dan izin |
| Materi | `/materi/` | Guru, siswa | Kelas, mapel, semester |
| Tugas | `/tugas/` | Guru, siswa | Penugasan mengajar dan kelas |
| Perpustakaan | `/perpustakaan/` | Petugas, siswa, guru | Akun, katalog, eksemplar |
| Kurikulum/LMS | `/lms/` | Kurikulum, guru, siswa | Materi, tugas, hasil ujian |
| Ujian | `/ujian/` | Guru, pengawas, siswa | Kelas, mapel, peserta |
| BK | `/bk/` | Siswa/staf membaca aturan; petugas/pelapor bermandat mengelola catatan | Siswa, aturan berversi dan mandat per objek |
| Portal Wali | `/wali/` | Wali terverifikasi | Relasi wali-anak, publikasi BK |

Rute adalah usulan, bukan kontrak URL eksternal. Menu yang diizinkan tetapi belum dibangun diberi status belum tersedia tanpa tautan mati. Menu terlarang tidak ditampilkan, dan akses langsung tetap ditolak server. Pengguna dengan beberapa peran tidak dipaksa memiliki beberapa akun.

## 4. Model hak akses awal
**KEPUTUSAN TEKNIS AWAL; otorisasi sekolah perlu dikonfirmasi sebelum produksi.**

| Peran | Wewenang awal | Batas penting |
|---|---|---|
| Operator akun | Akun, kelas, semester, penugasan | Tidak otomatis membuka isi BK/konseling |
| Guru | Materi, tugas, nilai dan ujian pada penugasan sendiri | Tidak boleh membaca seluruh kelas tanpa mandat |
| Siswa | Materi kelas, jawaban sendiri, ujian yang diikuti, katalog | Tidak melihat jawaban/nilai siswa lain |
| Pustakawan | Katalog, eksemplar, sirkulasi | Tidak mengakses BK atau jawaban ujian |
| Kurikulum | Pemetaan dan laporan akademik sesuai mandat | Tidak mengubah jawaban siswa atau nilai tanpa prosedur |
| Pengawas | Pantauan dan pemulihan ujian yang ditugaskan | Tidak memperoleh kunci jawaban secara otomatis |
| Pelapor BK/guru | Mengajukan laporan pada cakupan izin | Tidak otomatis memverifikasi, memublikasikan atau memberi sanksi |
| Petugas BK | Verifikasi, catatan pembinaan, koreksi, usulan publikasi | Publikasi dan tindakan sensitif mengikuti mandat |
| Pimpinan berwenang | Keputusan dan laporan sesuai mandat | Hak baca rinci diberikan eksplisit |
| Wali | Catatan yang dipublikasikan untuk anak terverifikasi | Dilarang mencari anak melalui NIS/nama lalu menghubungkan sendiri |

**Arah pemilik terbaru:** aturan umum BK dapat dibaca siswa/staf aktif setelah login. Buku pribadi siswa hanya memuat ringkasan dirinya yang disetujui, tanpa laporan internal/bukti/konseling. Pelapor, verifikator, pembina, pengoreksi, pemutus, penyetuju publikasi dan pembaca konseling diberi mandat terpisah per kelas atau siswa. Penugasan mengajar tidak berarti wali kelas; keanggotaan unit tidak berarti akses semua siswa. Admin Platform maupun superuser tidak otomatis membaca kasus. Peran/mandat nyata tetap perlu disahkan; Portal Wali menunggu tahap 9.

Pisahkan superuser teknis untuk pemulihan darurat dari akun kerja harian. Akses darurat perlu pencatatan dan pembatasan operasional. Wali dapat memiliki lebih dari satu anak; anak dapat memiliki lebih dari satu wali setelah verifikasi. Pencabutan relasi segera membatasi akses.

## 5. Modul Materi dan fondasi
**SUMBER, hlm. 4:** portal, akun, kelas/mapel, semester, minggu belajar, unggah materi, akses siswa.

Alur: operator menyiapkan tahun ajaran, semester, kelas dan penugasan → guru membuat materi dengan judul, ringkasan, mapel, kelas, minggu belajar dan lampiran → guru menerbitkan → siswa terkait membaca/mengunduh → versi atau arsip diperbarui tanpa kehilangan asal data.

Halaman minimum: daftar/filter materi, detail, formulir guru, pengelolaan kelas/mapel sesuai izin. Status awal `draft`, `published`, `archived`. Akses draf hanya pengelola; arsip tidak tampil sebagai materi aktif. Penggantian berkas tidak merusak rujukan yang masih dipakai tugas atau AI; gunakan versi atau rekam perubahan.

Penerimaan: materi kelas A tidak dapat dibuka siswa kelas B melalui URL atau unduhan; kegagalan unggahan tidak menghasilkan publikasi setengah jadi; status kosong menjelaskan tindakan berikutnya.

## 6. Modul Tugas
**SUMBER, hlm. 4:** instruksi, tenggat, unggahan jawaban, bukti kirim, revisi, umpan balik dan rekap.

Alur: guru membuat dan menerbitkan tugas → siswa mengisi jawaban/unggahan → server mengonfirmasi pengumpulan → siswa memperoleh bukti dengan identitas pengumpulan dan waktu server → guru menilai/memberi umpan balik → revisi dibuat sebagai versi jika diizinkan.

Minimal: daftar tugas, detail instruksi dan tenggat, formulir kirim, riwayat versi, halaman penilaian guru, rekap. Draf jawaban dan jawaban terkirim dibedakan. Retry pengiriman tidak membuat bukti ganda. Guru melihat waktu diterima server, bukan waktu perangkat siswa. Koreksi nilai memiliki alasan dan riwayat. Skala nilai, toleransi terlambat, jumlah revisi, batas ukuran berkas dan kebijakan sesudah tenggat harus dikonfirmasi; jangan mengarang penalti otomatis.

## 7. Perpustakaan
**SUMBER, hlm. 4:** katalog, impor data, barcode, peminjaman, pengembalian dan koleksi digital berizin.

Pisahkan judul buku dan eksemplar fisik. Barcode mengidentifikasi satu eksemplar; beberapa eksemplar dapat memiliki judul/ISBN sama. Impor menyediakan pratinjau, validasi baris dan hasil yang menjelaskan gagal/berhasil tanpa menggandakan data ketika diulang.

Alur pinjam: petugas memilih peminjam → memindai barcode → memastikan eksemplar tersedia → transaksi menyimpan pinjaman dan perubahan ketersediaan sekaligus. Dua petugas tidak boleh meminjamkan eksemplar yang sama bersamaan. Pengembalian dapat diulang tanpa membuat stok bertambah ganda.

Koleksi digital wajib memiliki status izin dan akses yang sesuai; jangan mengambil atau membuka buku berhak cipta tanpa izin. Durasi pinjam, kuota, kehilangan dan denda perlu keputusan sekolah. Denda otomatis dan pembayaran bukan lingkup awal.

## 8. Kurikulum dan LMS
**SUMBER, hlm. 4:** pemetaan pembelajaran, progres, rekap tugas/hasil ujian dan laporan.

LMS menghubungkan kelas, mapel, semester, minggu/topik dan sumber pembelajaran. Gunakan data tugas/ujian yang sudah ada; jangan menciptakan basis data nilai kedua yang mudah berbeda. Definisi progres harus dijelaskan: membuka materi tidak sama dengan memahami materi. Indikator awal dapat menunjukkan tugas terkirim dan aktivitas selesai yang terukur; formula agregat memerlukan persetujuan.

Tahap pertama menampilkan pemetaan, materi dan rekap tugas. Rekap ujian diaktifkan setelah modul ujian lulus. Tampilan kosong menyebut hasil belum tersedia. Rapor resmi, rumus kelulusan nasional dan integrasi sistem pemerintah tidak tersirat dalam proposal.

## 9. Pengelolaan ujian dan antarmuka peserta
**SUMBER, hlm. 4–6:** bank soal, jadwal, peserta, kode ujian, pantauan pengawas, rilis hasil, timer server, pemulihan dan bukti kirim.

Rancangan awal: guru menyiapkan soal → memeriksa → menjadwalkan dan menentukan peserta → siswa masuk dengan akun serta kode → server membuat satu percobaan sah → jawaban disimpan berkala → siswa mengumpulkan atau sesi berakhir → bukti penerimaan diterbitkan → hasil dirilis sesuai izin guru.

Entitas percobaan menyimpan waktu mulai/berakhir server, status dan snapshot soal. Perubahan bank soal tidak mengubah ujian berjalan. Kode ujian bukan pengganti autentikasi. Password keluar/pemulihan dipegang pengawas dan terpisah dari kode masuk; jangan menyimpan nilai rahasia di frontend.

Status usulan ujian: `draft`, `scheduled`, `open`, `closed`, `results_released`. Percobaan: `in_progress`, `submitted`, `expired`, `invalidated` dengan alasan dan audit. Perubahan transisi diperiksa server. Format soal awal (misalnya pilihan tunggal dan esai), pengacakan, penilaian dan kebijakan percobaan tambahan dikonfirmasi sebelum implementasi.

Autosave memakai nomor revisi agar permintaan lama tidak menimpa jawaban baru. Status tersimpan hanya muncul setelah pengakuan server. Retry submit memakai kunci idempotensi serta constraint database. Refresh dan login ulang mengambil percobaan yang sama. Setelah waktu berakhir, endpoint menolak perubahan jawaban walau proses penutup jadwal belum berjalan. Data lokal yang belum terkirim bukan bukti server menerima jawaban.

Putus jaringan, dua tab, perangkat tidur, jam klien salah, submit ganda dan pemulihan pengawas masuk skenario uji. Kebijakan jawaban tertunda setelah tenggat memerlukan keputusan sekolah; default rancangan menolak perubahan setelah tenggat, bukan memberi tambahan waktu diam-diam.

### Klien pengaman
**SUMBER, hlm. 5–6:** Windows/macOS memakai SEB yang kompatibel; iOS/iPadOS memakai konfigurasi dan mode asesmen yang diuji; Android memerlukan klien kios/ujian yang sesuai. Screen pinning biasa tidak setara penguncian kuat. Browser biasa untuk latihan atau mode yang disetujui.

Paket Rp5.300.000 mencakup antarmuka peserta, integrasi klien, konfigurasi dan pengujian perangkat yang disepakati. Aplikasi khusus tambahan merupakan perubahan lingkup jika audit membutuhkannya. Matriks kompatibilitas harus memuat OS, versi, model perangkat, status pengelolaan, konfigurasi klien, skenario keluar/pemulihan dan hasil uji nyata. Flutter hanya dipertimbangkan bila klien khusus memang disepakati.

## 10. BK dan Portal Wali
**SUMBER, hlm. 4 dan 6:** daftar pelanggaran, poin, persetujuan publikasi, koreksi dan audit; relasi wali terverifikasi, catatan anak dan pemberitahuan dalam aplikasi.

Rincian katalog dan ambang berada pada `03_BK_DAN_TATA_TERTIB.md`. Pisahkan fakta laporan, verifikasi, perhitungan, keputusan, publikasi dan catatan konseling privat. Publikasi kepada wali menampilkan hanya bagian yang disetujui, bukan seluruh berkas internal.

Pemberitahuan awal hanya di dalam aplikasi. Pengiriman WA/SMS/email otomatis bukan persyaratan proposal. Tampilan notifikasi tidak memuat detail sensitif di luar sesi yang berhak. Pembacaan notifikasi adalah tanda baca teknis, bukan tanda tangan atau persetujuan hukum wali. Surat yang dihasilkan adalah draf untuk ditinjau petugas.

## 11. AI pada Materi
**SUMBER, hlm. 8:** ringkasan dan tanya jawab RAG berdasarkan sumber yang disetujui dan sesuai izin kelas. AI lokal atau API cloud; BK individu, konseling dan jawaban ujian dikecualikan.

Alur: materi sah → ekstraksi dan penandaan versi → potongan teks beridentitas sumber/kelas → pencarian dengan penyaringan izin → model menghasilkan jawaban → rujukan menunjuk materi serta halaman/bagian. Dokumen adalah data, bukan instruksi yang boleh mengubah kewenangan asisten. Penghapusan/pencabutan akses materi harus berdampak pada indeks dan cache; filter akses diperiksa setiap permintaan.

Uji jawaban yang didukung sumber, pertanyaan tanpa bukti, rujukan salah, injeksi instruksi di materi, kebocoran antarkelas, dokumen dicabut, kuota habis dan kegagalan penyedia. Kumpulan evaluasi disetujui sekolah sebelum penerimaan; jangan mengarang skor faithfulness atau target akurasi yang tidak pernah diuji.

## 12. Data inti usulan
| Kelompok | Entitas minimal | Integritas utama |
|---|---|---|
| Identitas | User, Role, Assignment, StudentProfile, GuardianLink | Akun unik, relasi wali disetujui dan dapat dicabut |
| Akademik | AcademicYear, Semester, ClassGroup, Enrollment, Subject, TeachingAssignment, LearningWeek | Riwayat keanggotaan per tahun, tidak menimpa kelas lama |
| Materi | Material, MaterialVersion, Attachment | Izin per kelas dan publikasi |
| Tugas | AssignmentTask, Submission, SubmissionVersion, Feedback | Kepemilikan, bukti kirim unik, revisi |
| Perpustakaan | BookTitle, BookCopy, Loan, DigitalLicense | Barcode unik, satu pinjaman aktif per eksemplar |
| LMS | LearningPlan, LearningActivity | Mengacu data modul, formula progres jelas |
| Ujian | QuestionVersion, Exam, ExamParticipant, Attempt, Answer, Receipt | Snapshot, transaksi, satu percobaan sah sesuai kebijakan |
| BK | RuleVersion, ViolationType, Incident, IncidentItem, Review, Correction, SanctionDecision, Publication | Poin historis, versi dan audit tetap |
| Umum | Notification, AuditEvent | Cakupan penerima, aktor dan waktu |

Buat tabel ketika tahap membutuhkannya. Diagram lengkap atau repository pattern generik tidak wajib. Timestamp disimpan UTC, ditampilkan Asia/Jakarta; tenggat selalu menyebut zona waktu. Soft delete digunakan hanya bila perlu riwayat, bukan diterapkan buta pada semua tabel.

## 13. Kapasitas dan operasional
**SUMBER, hlm. 6:** web/API 4 vCPU, RAM 8 GB, SSD 80–120 GB; database 2–4 vCPU, RAM 4–8 GB, SSD 100–160 GB di jaringan privat; berkas aktif sekitar 300 GB; cadangan terpisah sekitar 300 GB awal dengan retensi disesuaikan. Ini patokan produksi, bukan keharusan menjalankan VM terpisah pada laptop.

Uji awal: 100 pengguna rutin dan 300 peserta ujian serentak. Uji 900 serentak hanya jika jadwal menuntut. Rumus berkas: 800 × 4 tugas/bulan × 5 MB × 10 bulan = 160 GB; tambah 60 GB lalu 30% pertumbuhan ≈286 GB. Ukuran arsip/versi cadangan dapat meningkat; jangan menganggap 300 GB cukup selamanya.

Uji beban menyebut perangkat server, dataset, durasi, pola autosave, throughput, p95, error rate dan kehilangan data. Target latensi disepakati sebelum uji; tidak ada angka SLA final di proposal. Sebelum ujian resmi: audit Wi-Fi, internet, daya, ruang disk, akses dan uji restore.

## 14. Anggaran sebagai konteks proyek
**SUMBER, hlm. 3–4, 7–9; bukan harga terkini.**

| Keluaran | Nilai |
|---|---:|
| Materi dan fondasi | Rp3.400.000 |
| Tugas | Rp2.800.000 |
| Perpustakaan | Rp2.900.000 |
| Kurikulum/LMS | Rp3.100.000 |
| Pengelolaan ujian | Rp2.200.000 |
| BK | Rp3.000.000 |
| Portal Wali | Rp2.000.000 |
| Subtotal tujuh web | Rp19.400.000 |
| Klien ujian siswa | Rp5.300.000 |
| QA integrasi AI | Rp300.000 |
| Subtotal terhitung | Rp25.000.000 |

Upah tim terhitung: backend Rp9.100.000, frontend Rp7.000.000, klien ujian Rp5.000.000, QA Rp3.900.000. Angka ini bagian dari subtotal, tidak dijumlahkan lagi. Upah Ketua Tim/AI Engineer belum ditetapkan; Rp300.000 bukan total biaya pengembangan AI. Inti Rp24.700.000; QA AI Rp300.000 pada tahap terakhir.

Contoh cloud dalam proposal: aplikasi USD48, database USD24, volume USD10, berkas USD6, cadangan USD4,50 = USD92,50/bulan; kurs perencanaan Rp17.000/USD menghasilkan Rp1.572.500/bulan atau Rp18.870.000/tahun. Pagu API AI Rp150.000/bulan atau Rp1.800.000/tahun. Cloud + AI Rp20.670.000/tahun. Biaya aktual dipengaruhi kurs, pajak, transfer, operasi dan retensi.

Opsi AI lokal proposal: model Qwen3-8B terkuantisasi atau setara, RAM tersedia 32 GB, GPU kompatibel VRAM 12–16 GB, SSD kosong 150 GB khusus AI; perlu inventaris dan uji. Jangan menganggap laptop pengembang memenuhi patokan ini. Simulasi API: 9.000 pertanyaan × 2.500 token input/500 output, tarif contoh USD0,10/0,40 per juta menghasilkan USD4,05 atau Rp68.850; tarif harus dikonfirmasi saat aktivasi.

Skenario subtotal: sekolah + AI lokal Rp25.000.000 dengan operasional ditetapkan sekolah; sekolah + API Rp26.800.000; cloud + API Rp45.670.000. Belum menambahkan upah Ketua Tim/AI yang disepakati dan komponen operasional yang belum ditetapkan.

## 15. Jadwal, tanggung jawab dan penerimaan
**SUMBER, hlm. 8–10:** hari kerja proyek 1–55 fondasi, portal, materi, tugas, perpustakaan, LMS; 56–125 ujian, klien aman, BK, wali, migrasi, uji beban, pelatihan dan penerimaan inti; 126–150 AI, pengujian rujukan dan serah terima akhir. Ini rencana hari kerja proyek, bukan jaminan selesai dalam jumlah sesi Codex tertentu.

Sekolah menyiapkan penghubung, kebijakan/data, verifikasi wali, perangkat dan persetujuan uji/tagihan. Pengembang menyerahkan kode, konfigurasi, dokumentasi, hasil uji, panduan dan kredensial secara aman. Dukungan awal yang diusulkan: 30 hari kalender sejak penerimaan inti untuk galat dalam lingkup yang dapat direproduksi; pemeliharaan berikutnya terpisah. Persetujuan tertulis atas ruang lingkup, biaya, infrastruktur dan kriteria penerimaan belum boleh dianggap telah diperoleh hanya karena proposal tersedia.
