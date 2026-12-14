from modules.accounts.roles import can_administer, role_names
from .services import services_for


def navigation(request):
    roles = role_names(request.user)
    match = getattr(request, "resolver_match", None)
    return {"main_navigation": [s for s in services_for(request.user) if s.available],
            "management_access": request.user.is_authenticated and can_administer(request.user),
            "current_service": {"materials": "materi", "assignments": "tugas", "library": "perpustakaan", "counseling": "bk", "learning": "lms"}.get(match.namespace if match else "", "")}
