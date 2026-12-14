from dataclasses import dataclass


@dataclass(frozen=True)
class Service:
    slug: str
    name: str
    description: str
    category: str
    mark: str
    roles: frozenset
    available: bool = False

    @property
    def url(self):
        return f"/{self.slug}/" if self.available else None


ACADEMIC = frozenset({"teacher", "student"})
SERVICES = (
    Service("materi", "Materi", "Bahan belajar dan referensi untuk kelas Anda.", "Pembelajaran", "Ma", ACADEMIC, available=True),
    Service("tugas", "Tugas", "Penugasan, pengumpulan, dan umpan balik belajar.", "Pembelajaran", "Tg", ACADEMIC, available=True),
    Service("perpustakaan", "Perpustakaan", "Katalog buku dan layanan peminjaman sekolah.", "Sumber belajar", "Pp", ACADEMIC | {"librarian"}, available=True),
    Service("lms", "Kurikulum / LMS", "Pemetaan pembelajaran dan rekap akademik.", "Akademik", "Lm", ACADEMIC | {"curriculum"}, available=True),
    Service("ujian", "Ujian", "Jadwal dan ruang ujian sesuai penugasan Anda.", "Asesmen", "Uj", ACADEMIC | {"proctor"}),
    Service("bk", "Bimbingan Konseling", "Tata tertib, buku pribadi dan pendampingan sesuai mandat.", "Pendampingan", "Bk", frozenset({"platform_admin", "operator", "teacher", "student", "librarian", "curriculum", "proctor", "bk_reporter", "bk_staff", "leadership", "guardian"}), available=True),
    Service("wali", "Portal Orang Tua", "Informasi sekolah bagi Orang Tua.", "Keluarga", "Wl", frozenset({"guardian"})),
)


def services_for(user):
    from modules.accounts.roles import role_names
    from modules.counseling.access import require_rules_reader
    from django.core.exceptions import PermissionDenied
    roles=role_names(user)
    result=[]
    for service in SERVICES:
        if not service.roles & roles: continue
        if service.slug=='bk':
            if 'guardian' in roles:
                result.append(service);continue
            try: require_rules_reader(user)
            except PermissionDenied: continue
        result.append(service)
    return result
