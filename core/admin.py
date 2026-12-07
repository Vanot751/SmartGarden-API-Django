from django.contrib import admin
from .models import GardenModule, UserPlant, TelemetryLog


@admin.register(GardenModule)
class GardenModuleAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'nodo_id', 'mac_address', 'user', 'created_at')
    search_fields = ('nombre', 'nodo_id', 'mac_address', 'user__username')
    list_filter = ('created_at',)


@admin.register(UserPlant)
class UserPlantAdmin(admin.ModelAdmin):
    list_display = ('apodo', 'api_species_id', 'module', 'temp_min', 'temp_max', 'humedad_optima')
    search_fields = ('apodo', 'api_species_id', 'module__nombre')


@admin.register(TelemetryLog)
class TelemetryLogAdmin(admin.ModelAdmin):
    list_display = (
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
    list_filter = ('module', 'bomba_agua', 'nebulizador', 'timestamp')
    readonly_fields = ('timestamp',)

