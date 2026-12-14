from django.core.exceptions import PermissionDenied
from django.db.models import F, Q, OuterRef, Subquery
from modules.accounts.roles import ROLES, role_names
from modules.academics.models import StudentProfile
from .models import Incident, IncidentRevision, Mandate, Publication

STAFF_ROLES = {"teacher", "bk_staff", "bk_reporter", "leadership"}


def require_rules_reader(user):
    roles = role_names(user)
    if not roles & (set(ROLES) - {"guardian"}) and not (user.is_authenticated and user.is_active and user.is_staff):
        from .family import valid_links
        if not valid_links(user).exists(): raise PermissionDenied


def mandates(user, capability=None):
    if not STAFF_ROLES & role_names(user):
        return Mandate.objects.none()
    query = Mandate.objects.filter(user=user, is_active=True)
    return query.filter(capability=capability) if capability else query


def scoped_students(user, capability):
    grants = mandates(user, capability)
    return StudentProfile.objects.filter(Q(pk__in=grants.values("student_id")) |
        Q(enrollments__class_group_id__in=grants.values("class_group_id"), enrollments__is_active=True), user__is_active=True).distinct()


def allowed(user, capability, student):
    return scoped_students(user, capability).filter(pk=student.pk).exists()


def require(user, capability, student):
    if not allowed(user, capability, student):
        raise PermissionDenied


def capabilities(user, student):
    return {key for key in Mandate.Capability.values if allowed(user, key, student)}


def visible_incidents(user):
    scope = Q(pk__in=[])
    for cap in ["verify", "correct", "decide", "publish"]:
        scope |= Q(student__in=scoped_students(user, cap))
    scope |= Q(student__in=scoped_students(user, "support"), status="verified")
    scope |= Q(student__in=scoped_students(user, "report"), author=user)
    author_title = IncidentRevision.objects.filter(incident_id=OuterRef("pk"), actor_id=OuterRef("author_id")).order_by("-number").values("title")[:1]
    return Incident.objects.filter(scope).annotate(reported_title=Subquery(author_title)).select_related("student__user", "author", "current_content__rule__version", "current_content__attachment", "current_publication")


def public_entries(user):
    if "student" not in role_names(user):
        raise PermissionDenied
    return Publication.objects.filter(incident__student__user=user, incident__status="verified", incident__publication_state="published",
        incident__current_publication_id=F("pk"), proposal__content_revision_id=F("incident__current_content_id")).select_related("proposal__content_revision__rule__version")
