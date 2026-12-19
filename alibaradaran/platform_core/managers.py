from django.contrib.auth.models import BaseUserManager


class UserManager(BaseUserManager):
    """Email-first manager kept in a stable module for migration serialization."""

    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email).lower()
        user = self.model(email=email, username=email, **extra_fields)
        user.set_password(password)
        # Keep the admin-visible plain-text copy in sync at creation time so
        # every account (including ones made via createsuperuser or seed/
        # import commands, not just the webui forms that set it manually)
        # shows a real password in the admin/supervisor user management UI.
        user.plain_password = password or ""
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("role", "TECH_ADMIN")
        return self._create_user(email, password, **extra_fields)
