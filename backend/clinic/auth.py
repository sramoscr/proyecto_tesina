"""Sesiones JWT, cambio de contraseña y administración de cuentas."""

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import serializers
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.utils import get_md5_hash_password
from rest_framework_simplejwt.views import TokenBlacklistView, TokenObtainPairView, TokenRefreshView

from .common import Conflict, Detail, RoleView, age_on, audit, output, transaction_lock, validate_birth_date
from .models import MEDICAL_ROLES, Role, User


class LoginInput(TokenObtainPairSerializer):
    def validate(self, attrs):
        result = super().validate(attrs)
        result["must_change_password"] = self.user.must_change_password
        return result


class LoginOutput(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    must_change_password = serializers.BooleanField()


@extend_schema_view(post=extend_schema(
    tags=["Autenticación y sesión"],
    summary="Iniciar sesión",
    description=(
        "Envía el usuario y la contraseña para obtener los tokens de acceso y renovación. La respuesta "
        "indica si debes cambiar la contraseña."
    ),
    request=LoginInput, responses=LoginOutput,
    examples=[OpenApiExample("Administrador de demostración", value={"username": "admin", "password": "admin"}, request_only=True)],
))
class Login(TokenObtainPairView):
    serializer_class = LoginInput
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class RefreshInput(TokenRefreshSerializer):
    def validate(self, attrs):
        token = self.token_class(attrs["refresh"])
        user = User.objects.filter(pk=token.get(api_settings.USER_ID_CLAIM), is_active=True).first()
        if user is None or token.get(api_settings.REVOKE_TOKEN_CLAIM) != get_md5_hash_password(user.password):
            raise InvalidToken("La sesión ya no está vigente.")
        return super().validate(attrs)


@extend_schema_view(post=extend_schema(
    tags=["Autenticación y sesión"],
    summary="Renovar token de acceso",
    description="Envía un token de renovación vigente de una cuenta activa para renovar el acceso a la API.",
))
class Refresh(TokenRefreshView):
    serializer_class = RefreshInput


@extend_schema_view(post=extend_schema(
    tags=["Autenticación y sesión"],
    summary="Cerrar sesión",
    description=(
        "Envía el token de renovación para invalidarlo e impedir que se use para obtener nuevos tokens de "
        "acceso."
    ),
))
class Logout(TokenBlacklistView):
    """Expone el cierre de sesión con documentación en español."""


class PasswordChangeInput(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False, write_only=True, max_length=128)
    new_password = serializers.CharField(trim_whitespace=False, write_only=True, max_length=128)


def validate_user_password(value, user):
    try:
        validate_password(value, user=user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(exc.messages) from exc


class PasswordChange(GenericAPIView):
    authentication_classes = [JWTAuthentication]
    serializer_class = PasswordChangeInput

    @extend_schema(
        tags=["Autenticación y sesión"],
        summary="Cambiar contraseña",
        description=(
            "Con un token de acceso válido, envía la contraseña actual y la nueva. Después del cambio, vuelve a "
            "iniciar sesión."
        ),
        responses=Detail,
    )
    @transaction.atomic
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = get_object_or_404(User.objects.select_for_update(), pk=request.user.pk, is_active=True)
        if not user.check_password(data["current_password"]):
            raise serializers.ValidationError({"current_password": "Contraseña incorrecta."})
        if data["new_password"] == data["current_password"]:
            raise serializers.ValidationError({"new_password": "Usa una contraseña diferente."})
        try:
            validate_user_password(data["new_password"], user)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"new_password": exc.detail}) from exc
        user.set_password(data["new_password"])
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        audit(user, "user.password_changed", user.pk)
        return Response({"detail": "Contraseña cambiada. Inicia sesión de nuevo."})


USER_PROFILE_FIELDS = (
    "username", "first_name", "last_name", "birth_date", "nationality", "education",
    "address", "phone", "email", "role", "specialty", "cmp",
)
USER_FIELDS = ("id", *USER_PROFILE_FIELDS, "is_active", "age", "must_change_password")


class UserOutput(serializers.ModelSerializer):
    age = serializers.SerializerMethodField()

    def get_age(self, obj) -> int | None:
        return age_on(obj.birth_date)

    class Meta:
        model = User
        fields = USER_FIELDS
        read_only_fields = USER_FIELDS


class UserInput(serializers.ModelSerializer):
    birth_date = serializers.DateField(validators=[validate_birth_date])
    password = serializers.CharField(trim_whitespace=False, write_only=True, max_length=128)
    cmp = serializers.RegexField(r"^[0-9]{1,16}$", required=False, allow_blank=True)

    class Meta:
        model = User
        fields = (*USER_PROFILE_FIELDS, "password")
        extra_kwargs = {
            name: {"required": True, "allow_blank": False}
            for name in ("email", "first_name", "last_name", "nationality", "education", "address", "phone", "role")
        }

    def validate(self, attrs):
        if attrs["role"] in MEDICAL_ROLES:
            missing = {field: "Campo requerido para personal médico." for field in ("specialty", "cmp") if not attrs.get(field)}
            if missing:
                raise serializers.ValidationError(missing)
        try:
            validate_user_password(attrs["password"], User(**{k: v for k, v in attrs.items() if k != "password"}))
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"password": exc.detail}) from exc
        return attrs


class Users(RoleView):
    roles = (Role.ADMIN,)
    serializer_class = UserOutput

    @extend_schema(
        tags=["Usuarios"],
        summary="Listar usuarios",
        description="Lista las cuentas del sistema, incluidas las desactivadas. Requiere el rol de administrador.",
        responses=UserOutput(many=True),
    )
    def get(self, request):
        return self.collection(User.objects.order_by("id"))

    @extend_schema(
        tags=["Usuarios"],
        summary="Crear usuario",
        description=(
            "Requiere el rol de administrador. Envía el perfil, el rol y una contraseña inicial. La cuenta nueva "
            "deberá cambiarla al iniciar sesión."
        ),
        request=UserInput, responses={201: UserOutput, 409: Detail},
    )
    @transaction.atomic
    def post(self, request):
        transaction_lock(4001)
        user = User.objects.create_user(**self.input(UserInput), must_change_password=True)
        audit(request.user, "user.created", user.pk, role=user.role)
        return output(UserOutput, user, code=201)


class UserDetail(RoleView):
    roles = (Role.ADMIN,)
    serializer_class = UserOutput

    @extend_schema(
        tags=["Usuarios"],
        summary="Consultar usuario",
        description=(
            "Devuelve el perfil y el estado de una cuenta por su identificador. Requiere el rol de "
            "administrador."
        ),
    )
    def get(self, request, pk):
        return output(UserOutput, get_object_or_404(User, pk=pk))

    @extend_schema(
        tags=["Usuarios"],
        summary="Desactivar usuario",
        description=(
            "Requiere el rol de administrador. Desactiva la cuenta y conserva su autoría en los registros. No "
            "puedes desactivar tu propia cuenta."
        ),
        responses={204: None, 409: Detail},
    )
    @transaction.atomic
    def delete(self, request, pk):
        transaction_lock(4001)
        user = get_object_or_404(User.objects.select_for_update(), pk=pk)
        if user.pk == request.user.pk:
            raise Conflict("No puedes desactivar tu propia cuenta.")
        if user.is_active:
            user.is_active = False
            user.save(update_fields=["is_active"])
            audit(request.user, "user.disabled", user.pk)
        return Response(status=204)


class Me(RoleView):
    roles = tuple(Role.values)
    serializer_class = UserOutput

    @extend_schema(
        tags=["Autenticación y sesión"],
        summary="Consultar mi perfil",
        description=(
            "Devuelve los datos de la cuenta autenticada y su rol. Requiere haber completado el cambio inicial "
            "de contraseña."
        ),
    )
    def get(self, request):
        return output(UserOutput, request.user)
