from django.contrib.auth import authenticate
from rest_framework import serializers


class LoginSerializer(serializers.Serializer):
    """
    Valida email + password.
    authenticate() respeta USERNAME_FIELD = 'email' automáticamente.
    """
    email    = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})

    def validate(self, attrs):
        email    = attrs.get('email', '').strip().lower()
        password = attrs.get('password', '')

        user = authenticate(
            request=self.context.get('request'),
            email=email,
            password=password,
        )

        if not user:
            raise serializers.ValidationError('Credenciales inválidas.')

        if not user.activo:
            raise serializers.ValidationError('Esta cuenta está desactivada.')

        attrs['user'] = user
        return attrs


class UsuarioSesionSerializer(serializers.Serializer):
    """
    Solo los datos necesarios para el frontend.
    Nunca devolver password ni campos sensibles.
    """
    id              = serializers.UUIDField()
    email           = serializers.EmailField()
    nombre_completo = serializers.CharField()
    rol             = serializers.CharField()
    foto            = serializers.ImageField(allow_null=True)