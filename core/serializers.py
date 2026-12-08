from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from .models import GardenModule, UserPlant, TelemetryLog, DeviceCommand

User = get_user_model()


class EmailOrUsernameTokenObtainPairSerializer(TokenObtainPairSerializer):
    """
    Serializador JWT que permite iniciar sesión con nombre de usuario o correo electrónico.
    """

    def to_internal_value(self, data):
        if isinstance(data, dict) and not data.get(self.username_field) and data.get('email'):
            mutable_data = data.copy()
            mutable_data[self.username_field] = mutable_data.get('email')
            data = mutable_data
        return super().to_internal_value(data)

    def validate(self, attrs):
        identifier = (attrs.get(self.username_field) or '').strip()
        password = attrs.get('password') or ''

        if identifier:
            attrs[self.username_field] = identifier
            if not User.objects.filter(**{self.username_field: identifier}).exists():
                candidates = list(User.objects.filter(email__iexact=identifier))
                if len(candidates) == 1:
                    attrs[self.username_field] = candidates[0].get_username()
                elif len(candidates) > 1:
                    matched_user = next(
                        (candidate for candidate in candidates if candidate.check_password(password)),
                        None,
                    )
                    if matched_user is not None:
                        attrs[self.username_field] = matched_user.get_username()

        data = super().validate(attrs)
        data['username'] = self.user.get_username()
        data['email'] = self.user.email or ''
        return data


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password2 = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = User
        fields = ('username', 'email', 'password', 'password2')
        extra_kwargs = {'email': {'required': False, 'allow_blank': True}}

    def validate(self, attrs):
        password2 = attrs.pop('password2', None)
        if password2 is not None and attrs['password'] != password2:
            raise serializers.ValidationError(
                {'password2': 'Las contraseñas no coinciden.'}
            )
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class TelemetryLogSerializer(serializers.ModelSerializer):
    """
    Serializador para registros históricos e ingesta de telemetría IoT.
    Acepta tanto el formato plano clásico como el payload anidado del ESP32
    (nodo, sensores.*, actuadores.*).
    """
    class Meta:
        model = TelemetryLog
        fields = (
            'id',
            'module',
            'nodo',
            'temperatura',
            'humedad',
            'humedad_ambiente',
            'luz',
            'bomba_agua',
            'nebulizador',
            'timestamp',
        )
        read_only_fields = ('id',)
        extra_kwargs = {
            'module': {'required': False},
            'nodo': {'required': False},
            'humedad_ambiente': {'required': False, 'allow_null': True},
            'bomba_agua': {'required': False},
            'nebulizador': {'required': False},
            'timestamp': {'required': False},
        }

    def to_internal_value(self, data):
        if hasattr(data, 'get') and (
            isinstance(data.get('sensores'), dict)
            or isinstance(data.get('actuadores'), dict)
        ):
            normalized = dict(data)
            sensores = data.get('sensores')
            if isinstance(sensores, dict):
                if 'temperatura' not in normalized and 'temperatura' in sensores:
                    normalized['temperatura'] = sensores['temperatura']
                if 'humedad' not in normalized:
                    if 'humedadSuelo' in sensores:
                        normalized['humedad'] = sensores['humedadSuelo']
                    elif 'humedad' in sensores:
                        normalized['humedad'] = sensores['humedad']
                if 'humedad_ambiente' not in normalized and 'humedadAmbiente' in sensores:
                    normalized['humedad_ambiente'] = sensores['humedadAmbiente']
                if 'luz' not in normalized:
                    if 'luzSolar' in sensores:
                        normalized['luz'] = sensores['luzSolar']
                    elif 'luz' in sensores:
                        normalized['luz'] = sensores['luz']

            actuadores = data.get('actuadores')
            if isinstance(actuadores, dict):
                if 'bomba_agua' not in normalized and 'bombaAgua' in actuadores:
                    normalized['bomba_agua'] = actuadores['bombaAgua']
                if 'nebulizador' not in normalized and 'nebulizador' in actuadores:
                    normalized['nebulizador'] = actuadores['nebulizador']

            data = normalized
        return super().to_internal_value(data)

    def validate_temperatura(self, value):
        if value < -20.0 or value > 80.0:
            raise serializers.ValidationError(
                'La temperatura debe estar entre -20.0 y 80.0 °C.'
            )
        return value

    def validate_humedad(self, value):
        if value < 0.0 or value > 100.0:
            raise serializers.ValidationError(
                'La humedad de suelo debe estar entre 0.0 y 100.0%.'
            )
        return value

    def validate_humedad_ambiente(self, value):
        if value is not None and (value < 0.0 or value > 100.0):
            raise serializers.ValidationError(
                'La humedad ambiente debe estar entre 0.0 y 100.0%.'
            )
        return value

    def validate_luz(self, value):
        if value < 0.0 or value > 100.0:
            raise serializers.ValidationError(
                'El nivel de luz debe estar entre 0.0 y 100.0%.'
            )
        return value

    def validate_module(self, value):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if request and user and user.is_authenticated and value and value.user != user:
            raise serializers.ValidationError(
                'No tienes permiso para registrar telemetría en un módulo de otro usuario.'
            )
        return value


class DeviceCommandSerializer(serializers.ModelSerializer):
    """
    Serializador para comandos bidireccionales enviados desde la App/Web hacia el ESP32.
    """
    class Meta:
        model = DeviceCommand
        fields = (
            'id',
            'module',
            'comando',
            'valor',
            'estado',
            'created_at',
            'executed_at',
        )
        read_only_fields = ('id', 'module', 'estado', 'created_at', 'executed_at')


class UserPlantSerializer(serializers.ModelSerializer):
    """
    Serializador para la planta asignada 1-a-1 a un GardenModule.
    Expone nodo_id (solo lectura) desde el módulo asociado para distinguir
    plantas conectadas a un nodo IoT real de las plantas en modo simulación.
    """
    nodo_id = serializers.ReadOnlyField(source='module.nodo_id')

    class Meta:
        model = UserPlant
        fields = (
            'id',
            'module',
            'nodo_id',
            'api_species_id',
            'apodo',
            'temp_min',
            'temp_max',
            'humedad_optima',
            'assigned_at',
        )
        read_only_fields = ('id', 'nodo_id', 'assigned_at')

    def validate_module(self, value):
        request = self.context.get('request')
        if request and value.user != request.user:
            raise serializers.ValidationError(
                'No puedes asignar una planta a un módulo que pertenece a otro usuario.'
            )
        return value

    def validate(self, attrs):
        temp_min = attrs.get('temp_min', getattr(self.instance, 'temp_min', 15.0))
        temp_max = attrs.get('temp_max', getattr(self.instance, 'temp_max', 30.0))
        if temp_min >= temp_max:
            raise serializers.ValidationError(
                {'temp_min': 'La temperatura mínima debe ser menor que la temperatura máxima.'}
            )
        return attrs


class GardenModuleSerializer(serializers.ModelSerializer):
    """
    Serializador para módulos de hardware (macetas inteligentes).
    El campo 'user' es de solo lectura y se asigna automáticamente en el backend.
    """
    user = serializers.ReadOnlyField(source='user.username')
    plant = UserPlantSerializer(read_only=True)

    class Meta:
        model = GardenModule
        fields = ('id', 'user', 'mac_address', 'nodo_id', 'nombre', 'plant', 'created_at')
        read_only_fields = ('id', 'user', 'plant', 'created_at')
