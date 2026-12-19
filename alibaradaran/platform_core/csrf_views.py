from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect


def csrf_failure(request, reason=""):
    """به‌جای صفحهٔ خام 403، کاربر را به همان صفحه برمی‌گرداند تا توکن تازه بگیرد."""
    if request.headers.get("X-Requested-With") == "fetch" or request.path.startswith("/api/"):
        return JsonResponse({"ok": False, "detail": "نشست منقضی شد؛ صفحه را دوباره باز کنید."}, status=403)
    if request.user.is_authenticated:
        messages.error(request, "نشست شما منقضی شده بود؛ لطفاً دوباره تلاش کنید.")
        target = request.META.get("HTTP_REFERER", "")
        host = request.get_host()
        if target and f"//{host}/" in target:
            return redirect(target)
        return redirect("/")
    messages.error(request, "نشست شما منقضی شده بود؛ لطفاً دوباره وارد شوید.")
    return redirect("/login")
