from django.contrib.auth.models import User
from rest_framework import authentication, exceptions, permissions

from .models import AuthToken, UserProfile


def get_user_role(user: User | None) -> str:
    if not user or not user.is_authenticated:
        return ""
    profile = getattr(user, "profile", None)
    if profile:
        return profile.role
    if user.is_superuser or user.is_staff:
        return UserProfile.ROLE_ADMIN
    return UserProfile.ROLE_FAN


def serialize_user(user: User) -> dict:
    profile = getattr(user, "profile", None)
    name = profile.name if profile else (user.get_full_name() or user.username)
    role = get_user_role(user)
    return {
        "id": user.id,
        "email": user.email,
        "name": name,
        "role": role,
    }


class BearerTokenAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        auth_header = authentication.get_authorization_header(request).decode("utf-8").strip()
        if not auth_header:
            return None

        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != self.keyword.lower():
            raise exceptions.AuthenticationFailed("Invalid Authorization header. Expected 'Bearer <token>'.")

        raw_token = parts[1].strip()
        user = AuthToken.resolve_user(raw_token)
        if not user or not user.is_active:
            raise exceptions.AuthenticationFailed("Invalid or expired authentication token.")

        return (user, raw_token)

    def authenticate_header(self, request):
        return self.keyword


class IsAdminRole(permissions.BasePermission):
    message = "Admin role required for this action."

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return get_user_role(request.user) == UserProfile.ROLE_ADMIN
