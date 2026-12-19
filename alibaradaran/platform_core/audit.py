from __future__ import annotations

import hashlib
from django.conf import settings
from .models import AuditEvent, SecurityEvent

SENSITIVE_KEYS = {"response", "responses", "score", "scores", "note", "notes", "interpretation", "classification", "password"}


def _scrub(value, *, depth=0):
    if depth > 4:
        return "[truncated]"
    if isinstance(value, dict):
        return {
            str(key)[:100]: _scrub(item, depth=depth + 1)
            for key, item in value.items()
            if str(key).lower() not in SENSITIVE_KEYS
        }
    if isinstance(value, (list, tuple)):
        return [_scrub(item, depth=depth + 1) for item in value[:50]]
    if isinstance(value, str):
        return value[:500]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)[:500]


def safe_metadata(metadata: dict | None) -> dict:
    return _scrub(metadata or {})


def client_ip(request):
    if getattr(settings, "TRUST_PROXY_HEADERS", False):
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def audit(request, action: str, entity_type: str, entity=None, metadata=None):
    user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    return AuditEvent.objects.create(
        organization=getattr(user, "organization", None), actor=user, action=action, entity_type=entity_type,
        entity_public_id=getattr(entity, "public_id", None), metadata=safe_metadata(metadata), ip_address=client_ip(request),
    )


def security_event(request, event_type: str, target=None, metadata=None):
    user = request.user if getattr(request, "user", None) and request.user.is_authenticated else None
    ua = request.META.get("HTTP_USER_AGENT", "")
    return SecurityEvent.objects.create(
        organization=getattr(user, "organization", None), actor=user, event_type=event_type, path=request.path[:500],
        target_public_id=getattr(target, "public_id", None), ip_address=client_ip(request),
        user_agent_hash=hashlib.sha256(ua.encode()).hexdigest() if ua else "", metadata=safe_metadata(metadata),
    )
