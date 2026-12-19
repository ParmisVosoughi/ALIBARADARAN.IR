"""Static-file storage with automatic cache-busting query strings.

Why this exists
---------------
The project deliberately avoids ``ManifestStaticFilesStorage`` (a missing or stale
manifest turns every page into a 500). The price was that CSS/JS could not be
cached by browsers at all (``max-age=0`` + a revalidation request per file on
every page view), because the file names never change.

This storage keeps the exact same file names and the exact same files on disk,
and only appends ``?v=<hash of the file content>`` to the URL that
``{% static %}`` renders. When a file changes, its URL changes, so browsers can
safely cache it for a long time; when it does not, they never ask for it again.

Safety properties
-----------------
* Nothing is required at deploy time: no manifest, no ``collectstatic`` step.
* Any error while computing a hash (file missing, permission problem, ...)
  silently falls back to the plain, un-versioned URL -- exactly the old behaviour.
* Only file types that are referenced through ``{% static %}`` and that benefit
  from long-term caching are versioned (``.css``, ``.js``, ``.json``).
"""
from __future__ import annotations

import hashlib
import os

from django.conf import settings
from django.contrib.staticfiles import finders
from whitenoise.storage import CompressedStaticFilesStorage

VERSIONED_EXTENSIONS = (".css", ".js", ".json")

# name -> (absolute path, mtime_ns, size, short hash)
_HASH_CACHE: dict[str, tuple[str, int, int, str]] = {}


def _locate(name: str) -> str | None:
    cached = _HASH_CACHE.get(name)
    if cached is not None and os.path.exists(cached[0]):
        return cached[0]
    try:
        found = finders.find(name)
    except Exception:  # noqa: BLE001 - never let a finder problem break rendering
        found = None
    if isinstance(found, (list, tuple)):
        found = found[0] if found else None
    if not found and getattr(settings, "STATIC_ROOT", None):
        candidate = os.path.join(str(settings.STATIC_ROOT), name)
        if os.path.isfile(candidate):
            found = candidate
    return str(found) if found else None


def content_version(name: str) -> str:
    """Short content hash for a static file, or ``""`` if it cannot be computed."""
    try:
        path = _locate(name)
        if not path:
            return ""
        st = os.stat(path)
        cached = _HASH_CACHE.get(name)
        if cached and cached[0] == path and cached[1] == st.st_mtime_ns and cached[2] == st.st_size:
            return cached[3]
        digest = hashlib.md5(usedforsecurity=False)
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 16), b""):
                digest.update(chunk)
        short = digest.hexdigest()[:10]
        _HASH_CACHE[name] = (path, st.st_mtime_ns, st.st_size, short)
        return short
    except Exception:  # noqa: BLE001
        return ""


class VersionedStaticFilesStorage(CompressedStaticFilesStorage):
    """WhiteNoise's compressed storage + ``?v=<content-hash>`` on CSS/JS/JSON URLs."""

    def url(self, name, *args, **kwargs):
        url = super().url(name, *args, **kwargs)
        try:
            if (
                isinstance(name, str)
                and name.lower().endswith(VERSIONED_EXTENSIONS)
                and "?" not in url
                and "#" not in url
            ):
                version = content_version(name)
                if version:
                    return f"{url}?v={version}"
        except Exception:  # noqa: BLE001
            pass
        return url
