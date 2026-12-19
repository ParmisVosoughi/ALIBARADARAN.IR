from django.middleware.csrf import get_token


def legacy_csrf(request):
    return {"csrf_token_value": get_token(request)}


def notifications_bell(request):
    """Unread count for the mobile bell icon + the user's avatar for the drawer."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {"notif_unread": 0, "avatar_url": "", "plan_off_nav": False, "seminar_access": False, "assessment_access": False, "sms_access": False, "panel_key": "", "sms_approver": False, "sms_pending": 0, "chat_access": False, "chat_unread": 0, "scanner_access": False, "scanner_creator": False}
    from django.utils.functional import SimpleLazyObject
    from webui.notifications import notifications_for, unread_count
    from webui.profile import avatar_url_for
    from platform_core.permissions import assessment_builder_access_for, plan_disabled_for, seminar_access_for, sms_access_for
    from django.utils.functional import SimpleLazyObject as _Lazy
    from webui.panels import panel_key_for
    from platform_core.permissions import sms_approver_for, scanner_access_for, scanner_creator_for
    from platform_core.models import SmsMessage
    from webui.chat import chat_allowed, unread_total
    return {"scanner_access": _Lazy(lambda: scanner_access_for(user)), "scanner_creator": _Lazy(lambda: scanner_creator_for(user)), "chat_access": _Lazy(lambda: chat_allowed(user)), "chat_unread": _Lazy(lambda: unread_total(user)),
            "panel_key": _Lazy(lambda: panel_key_for(user)),
            "sms_approver": _Lazy(lambda: sms_approver_for(user)),
            "sms_pending": _Lazy(lambda: SmsMessage.objects.filter(approval_status="pending", organization=user.organization).count() if sms_approver_for(user) else 0),
            "notif_unread": _Lazy(lambda: unread_count(user)), "notif_items": SimpleLazyObject(lambda: notifications_for(user, 30)), "avatar_url": _Lazy(lambda: avatar_url_for(user)), "plan_off_nav": _Lazy(lambda: plan_disabled_for(user)), "seminar_access": _Lazy(lambda: seminar_access_for(user)), "assessment_access": _Lazy(lambda: assessment_builder_access_for(user)), "sms_access": _Lazy(lambda: sms_access_for(user))}


def site_base(request) -> str:
    """آدرس پایه سایت برای canonical، og:image، sitemap و JSON-LD."""
    from django.conf import settings
    return settings.SITE_URL or f"{request.scheme}://{request.get_host()}"


def seo(request):
    from django.conf import settings
    return {
        "site_url": site_base(request),
        "public_nav": _public_nav(),
        "google_site_verification": settings.GOOGLE_SITE_VERIFICATION,
        "bing_site_verification": settings.BING_SITE_VERIFICATION,
    }


def _public_nav():
    from webui.landing_data import PUBLIC_NAV
    return PUBLIC_NAV
