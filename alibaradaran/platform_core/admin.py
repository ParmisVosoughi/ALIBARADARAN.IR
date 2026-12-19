from __future__ import annotations

from django.contrib import admin
from django.contrib.admin.utils import unquote
from django.contrib.auth.admin import UserAdmin
from django.http import HttpResponseRedirect

from .models import (
    AuditEvent,
    CounselorStudentRelation,
    InterpretationBand,
    Organization,
    Permission,
    Role,
    ScoringRule,
    SecurityEvent,
    StudentProfile,
    SupervisorCounselorRelation,
    Test,
    TestApproval,
    TestItem,
    TestOption,
    TestOptionSet,
    TestSubscale,
    TestSubscaleItem,
    TestVersion,
    User,
    UserRole,
    
)


class RestrictedAdminMixin:
    """Role-aware Django admin boundary for non-psychological administration."""

    allowed_roles: tuple[str, ...] = (User.Role.TECH_ADMIN,)
    organization_lookup: str | None = None
    readonly_for_non_superuser: tuple[str, ...] = ()

    def _allowed(self, request) -> bool:
        user = request.user
        return bool(
            getattr(user, "is_authenticated", False)
            and getattr(user, "is_active", False)
            and not getattr(user, "is_disabled", False)
            and (getattr(user, "is_superuser", False) or getattr(user, "role", None) in self.allowed_roles)
        )

    def has_module_permission(self, request):
        return self._allowed(request)

    def has_view_permission(self, request, obj=None):
        return self._allowed(request)

    def has_add_permission(self, request):
        return self._allowed(request)

    def has_change_permission(self, request, obj=None):
        return self._allowed(request)

    def has_delete_permission(self, request, obj=None):
        return bool(request.user.is_superuser)

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if request.user.is_superuser or not self.organization_lookup:
            return queryset
        value = request.user.organization_id if self.organization_lookup == "pk" else request.user.organization
        return queryset.filter(**{self.organization_lookup: value})

    def get_readonly_fields(self, request, obj=None):
        base = tuple(super().get_readonly_fields(request, obj))
        if request.user.is_superuser:
            return base
        return tuple(dict.fromkeys(base + self.readonly_for_non_superuser))

    def save_model(self, request, obj, form, change):
        if not request.user.is_superuser and hasattr(obj, "organization_id"):
            obj.organization = request.user.organization
        super().save_model(request, obj, form, change)
        AuditEvent.objects.create(
            organization=request.user.organization,
            actor=request.user,
            action="admin.change" if change else "admin.create",
            entity_type=obj.__class__.__name__,
            entity_public_id=getattr(obj, "public_id", None),
            metadata={"changed_fields": sorted(form.changed_data)},
        )


@admin.register(User)
class PlatformUserAdmin(RestrictedAdminMixin, UserAdmin):
    ordering = ("email",)
    list_display = ("email", "name", "role", "organization", "is_active", "is_disabled")
    list_select_related = ("organization",)
    fieldsets = UserAdmin.fieldsets + (
        ("Platform", {"fields": ("name", "role", "organization", "is_disabled", "result_content_permission", "public_id")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Platform", {"fields": ("email", "name", "role", "organization")}),
    )
    readonly_fields = ("public_id",)
    readonly_for_non_superuser = ("result_content_permission", "is_superuser", "groups", "user_permissions")
    organization_lookup = "organization"

    def save_model(self, request, obj, form, change):
        # UserCreationForm (add-user screen) exposes the raw password as
        # "password1". Keep the admin-visible plain-text copy in sync so
        # accounts created from Django's built-in /admin also show a real
        # password in the app's own "مدیریت کاربران" panel, not just accounts
        # created through the webui forms.
        password1 = form.cleaned_data.get("password1")
        if password1:
            obj.plain_password = password1
        super().save_model(request, obj, form, change)

    def user_change_password(self, request, id, form_url=""):
        # This is the dedicated "change password" screen Django's UserAdmin
        # uses for existing users (separate from the normal change form,
        # whose password field is a read-only hash). Sync plain_password
        # here too, after confirming the password change actually succeeded.
        response = super().user_change_password(request, id, form_url)
        if request.method == "POST" and isinstance(response, HttpResponseRedirect):
            new_password = request.POST.get("password1")
            if new_password:
                obj = self.get_object(request, unquote(id))
                if obj is not None:
                    obj.plain_password = new_password
                    obj.save(update_fields=["plain_password"])
        return response


class TechScopedAdmin(RestrictedAdminMixin, admin.ModelAdmin):
    allowed_roles = (User.Role.TECH_ADMIN,)


class DefinitionAdmin(RestrictedAdminMixin, admin.ModelAdmin):
    allowed_roles = (User.Role.TECH_ADMIN, User.Role.PSYCHOMETRIC_APPROVER)


class ReadOnlyLogAdmin(TechScopedAdmin):
    organization_lookup = "organization"
    readonly_fields = ("public_id", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Organization)
class OrganizationAdmin(TechScopedAdmin):
    organization_lookup = "pk"
    list_display = ("name", "slug", "is_active")

    def has_add_permission(self, request):
        return bool(request.user.is_superuser)


@admin.register(StudentProfile)
class StudentProfileAdmin(TechScopedAdmin):
    organization_lookup = "organization"
    list_display = ("student_code", "user", "organization", "account_status")
    list_select_related = ("user", "organization")


@admin.register(SupervisorCounselorRelation)
class SupervisorCounselorRelationAdmin(TechScopedAdmin):
    organization_lookup = "organization"
    list_display = ("supervisor", "counselor", "status", "valid_from", "valid_to")
    list_select_related = ("supervisor", "counselor")


@admin.register(CounselorStudentRelation)
class CounselorStudentRelationAdmin(TechScopedAdmin):
    organization_lookup = "organization"
    list_display = ("counselor", "student", "status", "valid_from", "valid_to")
    list_select_related = ("counselor", "student")


@admin.register(UserRole)
class UserRoleAdmin(TechScopedAdmin):
    organization_lookup = "organization"


@admin.register(AuditEvent)
class AuditEventAdmin(ReadOnlyLogAdmin):
    list_display = ("created_at", "actor", "action", "entity_type", "entity_public_id")
    search_fields = ("action", "entity_type", "entity_public_id")
    list_select_related = ("actor",)


@admin.register(SecurityEvent)
class SecurityEventAdmin(ReadOnlyLogAdmin):
    list_display = ("created_at", "actor", "event_type", "path")
    search_fields = ("event_type", "path", "target_public_id")
    list_select_related = ("actor",)


for model in (Role, Permission):
    admin.site.register(model, TechScopedAdmin)

for model in (
    Test,
    TestVersion,
    TestOptionSet,
    TestItem,
    TestOption,
    TestSubscale,
    TestSubscaleItem,
    ScoringRule,
    InterpretationBand,
):
    admin.site.register(model, DefinitionAdmin)


@admin.register(TestApproval)
class TestApprovalAdmin(DefinitionAdmin):
    readonly_fields = ("public_id", "created_at", "updated_at", "approver", "approver_role")

    def has_add_permission(self, request):
        return bool(request.user.is_superuser or request.user.role == User.Role.PSYCHOMETRIC_APPROVER)


# Deliberately not registered: TestAssignment, TestAttempt, TestResponse,
# ScoreResult, SubscaleResult, CounselorReview/Note, SupervisorReview/Note,
# and Notification. Their contents are outside ordinary technical/approver
# administration and remain available only through record-scoped services.
