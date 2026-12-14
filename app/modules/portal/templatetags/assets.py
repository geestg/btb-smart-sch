"""Content-versioned local assets; no database access, including on error pages."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
@lru_cache(maxsize=32)
def versioned_static(name):
    filename = finders.find(name)
    if not filename:
        raise ValueError(f'Static asset not found: {name}')
    revision = sha256(Path(filename).read_bytes()).hexdigest()[:16]
    url = static(name)
    return f'{url}{"&" if "?" in url else "?"}v={revision}'
