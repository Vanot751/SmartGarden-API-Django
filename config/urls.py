from django.contrib import admin
from django.conf import settings
from django.views.static import serve
from django.urls import path, include
from django.views.generic import RedirectView
from django.urls import re_path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
)
from core.views import (
    GardenModuleViewSet,
    UserPlantViewSet,
    TelemetryLogViewSet,
    TelemetryHistoryView,
    IoTTelemetryIngestView,
    IoTCommandsListView,
    IoTCommandAckView,
    PlantSearchProxy,
    RegisterView,
    ChatbotAPIView,
    EmailOrUsernameTokenObtainPairView,
)
from config.views import FrontendView

router = DefaultRouter()
router.register(r'modules', GardenModuleViewSet, basename='gardenmodule')
router.register(r'user-plants', UserPlantViewSet, basename='userplant')
router.register(r'telemetry', TelemetryLogViewSet, basename='telemetrylog')

# Personalización institucional del Panel de Administración Django
admin.site.site_header = "SmartGarden"
admin.site.site_title = "SmartGarden • Administración IoT"
admin.site.index_title = "Panel de Supervisión Botánica & IoT"
admin.site.site_url = "https://smart-garden-web-react.vercel.app"

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', RedirectView.as_view(url='/admin/', permanent=False)),

    # Endpoints de Autenticación JWT
    path('api/token/', EmailOrUsernameTokenObtainPairView.as_view(), name='token_obtain_pair_standard'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh_standard'),
    path('api/auth/register/', RegisterView.as_view(), name='register'),
    # Rutas heredadas conservadas para compatibilidad con clientes existentes.
    path('api/auth/login/', EmailOrUsernameTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/auth/refresh/', TokenRefreshView.as_view(), name='token_refresh'),

    # Documentación OpenAPI 3 / Swagger UI (drf-spectacular)
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),

    # Endpoint Proxy de Plantas (antes del router para evitar colisiones de rutas)
    path('api/plants/search/', PlantSearchProxy.as_view(), name='plant_search_proxy'),
    path('api/telemetry/history/', TelemetryHistoryView.as_view(), name='telemetry_history'),
    path('api/iot/telemetry/', IoTTelemetryIngestView.as_view(), name='iot_telemetry_ingest'),
    path('api/iot/commands/', IoTCommandsListView.as_view(), name='iot_commands_list'),
    path('api/iot/commands/<int:command_id>/ack/', IoTCommandAckView.as_view(), name='iot_command_ack'),
    path('api/chat/', ChatbotAPIView.as_view(), name='chatbot_api'),

    # Rutas generadas por DefaultRouter bajo /api/
    path('api/', include(router.urls)),

    # Aplicación React compilada; API y administración conservan sus rutas.
    re_path(
        r'^assets/(?P<path>.*)$',
        serve,
        {'document_root': settings.BASE_DIR.parent / 'Web-React' / 'dist' / 'assets'},
    ),
    re_path(
        r'^(?P<path>SmartGarden\.png)$',
        serve,
        {'document_root': settings.BASE_DIR.parent / 'Web-React' / 'dist'},
    ),
    re_path(
        r'^plants/(?P<path>.*)$',
        serve,
        {'document_root': settings.BASE_DIR.parent / 'Web-React' / 'public' / 'plants'},
    ),
    re_path(r'^(?!api/|admin/|static/|assets/).*$',
            FrontendView.as_view(), name='frontend'),
]
