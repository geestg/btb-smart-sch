from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from modules.accounts.roles import role_names
from .models import BookTitle, DigitalResource, Loan


def is_librarian(user):
    return "librarian" in role_names(user)


def require_librarian(user):
    if not is_librarian(user):
        raise PermissionDenied


def require_reader(user):
    if not {"teacher", "student", "librarian"} & role_names(user):
        raise PermissionDenied


def borrowers():
    return get_user_model().objects.filter(is_active=True, groups__name__in=["teacher", "student", "librarian"]).distinct().order_by("username")


def visible_books(user):
    require_reader(user)
    return BookTitle.objects.all() if is_librarian(user) else BookTitle.objects.filter(archived=False)


def visible_loans(user):
    require_reader(user)
    query = Loan.objects.select_related("copy__book", "borrower", "lent_by", "returned_by")
    return query if is_librarian(user) else query.filter(borrower=user)


def visible_digital(user):
    require_reader(user)
    query = DigitalResource.objects.select_related("book", "attachment")
    if is_librarian(user):
        return query
    roles = role_names(user)
    audience = Q(pk__in=[])
    if "teacher" in roles:
        audience |= Q(allow_teacher=True)
    if "student" in roles:
        audience |= Q(allow_student=True)
    return query.filter(audience, published=True, permission="granted", book__archived=False, attachment__isnull=False).exclude(rights_holder="").exclude(permission_basis="")
