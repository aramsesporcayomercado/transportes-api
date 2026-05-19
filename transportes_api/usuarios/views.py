from django.conf import settings
from django.utils import timezone

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.throttling import AnonRateThrottle

from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.authentication import JWTAuthentication

from .serializer import LoginSerializer, UsuarioSesionSerializer


class LoginRateThrottle(AnonRateThrottle):
    """
    Máximo 5 intentos de login por minuto por IP.
    Configura 'login' : '5/min' en THROTTLE_RATES de settings.py
    """
    scope = 'login'


class LoginView(APIView):
    """
    POST /api/v1/auth/login/

    """
    permission_classes = [AllowAny]
    throttle_classes   = [LoginRateThrottle]

    def post(self, request):
        serializer = LoginSerializer(
            data=request.data,
            context={'request': request},
        )

        if not serializer.is_valid():
            return Response(
                {'detail': serializer.errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = serializer.validated_data['user']

        # Generar par de tokens JWT
        refresh = RefreshToken.for_user(user)
        access  = str(refresh.access_token)

        # Actualizar último login
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])

        usuario_data = UsuarioSesionSerializer(user).data

        response = Response(
            {
                'access':  access,
                'usuario': usuario_data,
            },
            status=status.HTTP_200_OK,
        )

        # Refresh token en cookie httpOnly — invisible para JavaScript
        response.set_cookie(
            key      = 'refresh_token',
            value    = str(refresh),
            httponly = True,
            secure   = not settings.DEBUG,   # False en dev, True en producción
            samesite = 'Lax',
            max_age  = 60 * 60 * 24 * 7,     # 7 días en segundos
            path     = '/api/v1/auth/',       # Solo se envía a rutas de auth
        )

        return response


class RefreshView(APIView):
    """
    POST /api/v1/auth/refresh/
    """
    permission_classes = [AllowAny]

    def post(self, request):
        refresh_token = request.COOKIES.get('refresh_token')

        if not refresh_token:
            return Response(
                {'detail': 'No hay sesión activa.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        try:
            refresh  = RefreshToken(refresh_token)
            access   = str(refresh.access_token)

            # Rotar: invalidar el refresh anterior, emitir uno nuevo
            refresh.blacklist()
            new_refresh = RefreshToken.for_user(
                refresh.access_token  # el user está en el payload
            )

        except TokenError:
            return Response(
                {'detail': 'Sesión expirada. Inicia sesión nuevamente.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        response = Response({'access': access}, status=status.HTTP_200_OK)

        response.set_cookie(
            key      = 'refresh_token',
            value    = str(new_refresh),
            httponly = True,
            secure   = not settings.DEBUG,
            samesite = 'Lax',
            max_age  = 60 * 60 * 24 * 7,
            path     = '/api/v1/auth/',
        )

        return response


class LogoutView(APIView):
    """
    POST /api/v1/auth/logout/
    """
    permission_classes = [AllowAny]  # AllowAny porque el access puede haber expirado ya

    def post(self, request):
        refresh_token = request.COOKIES.get('refresh_token')

        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()   # Queda inválido en DB para siempre
            except TokenError:
                pass  # Ya expirado o inválido — no es un error

        response = Response(
            {'detail': 'Sesión cerrada correctamente.'},
            status=status.HTTP_200_OK,
        )

        # Eliminar la cookie del navegador
        response.delete_cookie(
            key      = 'refresh_token',
            path     = '/api/v1/auth/',
            samesite = 'Lax',
        )

        return response


class MeView(APIView):
    """
    GET /api/v1/auth/me/
    """
    permission_classes     = [IsAuthenticated]
    authentication_classes = [JWTAuthentication]

    def get(self, request):
        data = UsuarioSesionSerializer(request.user).data
        return Response(data, status=status.HTTP_200_OK)