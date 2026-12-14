import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"Konfigurasi {name} wajib diisi melalui lingkungan lokal.")
    return value


def boolean(name, default="false"):
    value = os.environ.get(name, default).lower()
    if value not in {"true", "false"}:
        raise ImproperlyConfigured(f"{name} harus true atau false.")
    return value == "true"


def positive_int(name, default):
    try:
        value = int(os.environ.get(name, default))
        if value < 1:
            raise ValueError
        return value
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} harus berupa bilangan bulat positif.") from exc


SECRET_KEY = required("DJANGO_SECRET_KEY")
if len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY harus berisi minimal 50 karakter acak.")
DEBUG = boolean("DJANGO_DEBUG")
ALLOWED_HOSTS = [item.strip() for item in required("DJANGO_ALLOWED_HOSTS").split(",") if item.strip()]
if "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Tentukan host yang diizinkan secara eksplisit; wildcard tidak diperbolehkan.")
CSRF_TRUSTED_ORIGINS = [x.strip() for x in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if x.strip()]
CSRF_FAILURE_VIEW = "modules.portal.views.csrf_failure"
INSTALLED_APPS = [
    "modules.accounts.apps.SchoolAdminConfig",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "axes",
    "modules.accounts.apps.AccountsConfig",
    "modules.academics.apps.AcademicsConfig",
    "modules.portal.apps.PortalConfig",
    "modules.materials.apps.MaterialsConfig",
    "modules.assignments.apps.AssignmentsConfig",
    "modules.library.apps.LibraryConfig",
    "modules.counseling.apps.CounselingConfig",
    "modules.learning.apps.LearningConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "modules.portal.middleware.DatabaseUnavailableMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "axes.middleware.AxesMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "modules.portal.context.navigation",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": required("POSTGRES_DB"),
    "USER": required("POSTGRES_USER"),
    "PASSWORD": required("POSTGRES_PASSWORD"),
    "HOST": required("DB_HOST"),
    "PORT": os.environ.get("DB_PORT", "5432"),
    "CONN_MAX_AGE": 0,
    "OPTIONS": {"connect_timeout": 3},
}}
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["axes.backends.AxesStandaloneBackend", "django.contrib.auth.backends.ModelBackend"]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "portal"
LOGOUT_REDIRECT_URL = "login"
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = boolean("SESSION_COOKIE_SECURE")
CSRF_COOKIE_SECURE = boolean("CSRF_COOKIE_SECURE")
SECURE_SSL_REDIRECT = boolean("SECURE_SSL_REDIRECT")
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
LANGUAGE_CODE = os.environ.get("LANGUAGE_CODE", "id")
TIME_ZONE = os.environ.get("TIME_ZONE", "Asia/Jakarta")
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "modules.accounts.storage.PrivateFileSystemStorage", "OPTIONS": {
        "location": required("PRIVATE_MEDIA_ROOT"),
    }},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
# No public MEDIA_URL: application downloads always check authorization.
FILE_UPLOAD_PERMISSIONS = 0o600
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
ENABLE_DEMO_DATA = boolean("ENABLE_DEMO_DATA")
MATERIAL_MAX_UPLOAD_BYTES = positive_int("MATERIAL_MAX_UPLOAD_BYTES", "10485760")
TASK_MAX_UPLOAD_BYTES = positive_int("TASK_MAX_UPLOAD_BYTES", "10485760")
LIBRARY_MAX_UPLOAD_BYTES = positive_int("LIBRARY_MAX_UPLOAD_BYTES", "10485760")
BK_MAX_UPLOAD_BYTES = positive_int("BK_MAX_UPLOAD_BYTES", "10485760")
BK_ALLOWED_TYPES = tuple(x.strip().lower() for x in os.environ.get("BK_ALLOWED_TYPES", "pdf,txt").split(",") if x.strip())
if not BK_ALLOWED_TYPES or not set(BK_ALLOWED_TYPES) <= {"pdf", "txt"}:
    raise ImproperlyConfigured("BK_ALLOWED_TYPES hanya mendukung pdf dan/atau txt pada pengembangan ini.")
LIBRARY_CSV_MAX_BYTES = positive_int("LIBRARY_CSV_MAX_BYTES", "1048576")
LIBRARY_CSV_MAX_ROWS = positive_int("LIBRARY_CSV_MAX_ROWS", "500")
LIBRARY_LOAN_DAYS = positive_int("LIBRARY_LOAN_DAYS", "7")
LIBRARY_LOAN_QUOTA = positive_int("LIBRARY_LOAN_QUOTA", "3")
LIBRARY_ALLOWED_TYPES = tuple(x.strip().lower() for x in os.environ.get("LIBRARY_ALLOWED_TYPES", "pdf,txt").split(",") if x.strip())
if not LIBRARY_ALLOWED_TYPES or not set(LIBRARY_ALLOWED_TYPES) <= {"pdf", "txt"}:
    raise ImproperlyConfigured("LIBRARY_ALLOWED_TYPES hanya mendukung pdf dan/atau txt.")
TASK_ALLOWED_TYPES = tuple(x.strip().lower() for x in os.environ.get("TASK_ALLOWED_TYPES", "pdf,txt").split(",") if x.strip())
if not TASK_ALLOWED_TYPES or not set(TASK_ALLOWED_TYPES) <= {"pdf", "txt"}:
    raise ImproperlyConfigured("TASK_ALLOWED_TYPES hanya mendukung pdf dan/atau txt.")
MATERIAL_ALLOWED_TYPES = tuple(x.strip().lower() for x in os.environ.get("MATERIAL_ALLOWED_TYPES", "pdf,txt").split(",") if x.strip())
if not MATERIAL_ALLOWED_TYPES or not set(MATERIAL_ALLOWED_TYPES) <= {"pdf", "txt"}:
    raise ImproperlyConfigured("MATERIAL_ALLOWED_TYPES hanya mendukung pdf dan/atau txt pada tahap ini.")
FILE_UPLOAD_HANDLERS = [
    "modules.materials.uploads.MaterialUploadLimitHandler",
    "django.core.files.uploadhandler.MemoryFileUploadHandler",
    "django.core.files.uploadhandler.TemporaryFileUploadHandler",
]
AXES_HANDLER = "axes.handlers.database.AxesDatabaseHandler"
AXES_FAILURE_LIMIT = positive_int("AXES_FAILURE_LIMIT", "5")
AXES_COOLOFF_TIME = timedelta(minutes=positive_int("AXES_COOLOFF_MINUTES", "15"))
AXES_LOCKOUT_PARAMETERS = ["username", ["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "registration/locked.html"
AXES_HTTP_RESPONSE_CODE = 429
AXES_VERBOSE = False
AXES_SENSITIVE_PARAMETERS = ["username", "ip_address"]
LOGGING = {"version": 1, "disable_existing_loggers": False, "handlers": {
    "console": {"class": "logging.StreamHandler"},
}, "loggers": {"axes": {"handlers": ["console"], "level": "WARNING", "propagate": False}}}
