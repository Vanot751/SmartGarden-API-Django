from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, override_settings
from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch

from .models import GardenModule, UserPlant, TelemetryLog, DeviceCommand

from .views import (
    PLANT_IMAGE_CACHE,
    LOCAL_PLANT_PLACEHOLDER,
    SPANISH_PLANT_SEARCH_ALIASES,
    PlantSearchProxy,
    CHILEAN_PLANT_CATALOG,
    normalizeScientificName,
    resolvePlantImage,
)


class RegisterViewTests(APITestCase):
    def test_register_creates_user_and_returns_tokens(self):
        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'garden-user',
                'email': 'garden@example.com',
                'password': 'StrongGardenPass123!',
                'password2': 'StrongGardenPass123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertTrue(
            get_user_model().objects.filter(username='garden-user').exists()
        )

    def test_register_rejects_duplicate_username(self):
        get_user_model().objects.create_user(
            username='garden-user',
            password='StrongGardenPass123!',
        )

        response = self.client.post(
            '/api/auth/register/',
            {
                'username': 'garden-user',
                'password': 'AnotherGardenPass123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class EmailOrUsernameLoginTests(APITestCase):
    def setUp(self):
        self.password = 'StrongGardenPass123!'
        self.user = get_user_model().objects.create_user(
            username='garden-user',
            email='garden@example.com',
            password=self.password,
        )

    def test_login_with_username_returns_tokens_and_canonical_username(self):
        response = self.client.post(
            '/api/token/',
            {
                'username': 'garden-user',
                'password': self.password,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertEqual(response.data['username'], 'garden-user')

    def test_login_with_email_case_insensitive_on_auth_login_and_token(self):
        for endpoint in ('/api/token/', '/api/auth/login/'):
            response = self.client.post(
                endpoint,
                {
                    'username': 'GARDEN@EXAMPLE.COM',
                    'password': self.password,
                },
                format='json',
            )

            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertIn('access', response.data)
            self.assertEqual(response.data['username'], 'garden-user')

    def test_login_with_explicit_email_field(self):
        response = self.client.post(
            '/api/auth/login/',
            {
                'email': 'garden@example.com',
                'password': self.password,
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], 'garden-user')

    def test_login_with_email_rejects_wrong_password(self):
        response = self.client.post(
            '/api/auth/login/',
            {
                'username': 'garden@example.com',
                'password': 'WrongPassword123!',
            },
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class PlantImageResolverTests(SimpleTestCase):
    def setUp(self):
        PLANT_IMAGE_CACHE.clear()

    def test_normalizes_cultivar_and_hybrid_names(self):
        self.assertEqual(
            normalizeScientificName("Acer palmatum 'Bloodgood'"),
            'Acer palmatum',
        )
        self.assertEqual(
            normalizeScientificName('Magnolia × soulangeana'),
            'Magnolia soulangeana',
        )

    def test_manzanilla_has_english_search_aliases(self):
        self.assertIn(
            'chamomile',
            SPANISH_PLANT_SEARCH_ALIASES['manzanilla'],
        )

    @patch('core.views.requests.get')
    def test_catalog_copihue_resolves_by_scientific_name(self, mock_get):
        mock_get.return_value.raise_for_status.return_value = None
        mock_get.return_value.json.return_value = {
            'results': [{
                'default_photo': {'medium_url': 'https://example.com/copihue.jpg'},
            }],
        }
        copihue = next(
            item for item in CHILEAN_PLANT_CATALOG
            if item['common_name'] == 'Copihue'
        )

        normalized = PlantSearchProxy._normalize_catalog([copihue])

        self.assertEqual(
            normalized[0]['thumbnail'],
            'https://example.com/copihue.jpg',
        )

    @patch('core.views.requests.get')
    def test_catalog_never_reuses_generic_local_thumbnail(self, mock_get):
        import requests
        mock_get.side_effect = requests.exceptions.HTTPError()
        copihue = next(
            item for item in CHILEAN_PLANT_CATALOG
            if item['common_name'] == 'Copihue'
        )

        normalized = PlantSearchProxy._normalize_catalog([copihue])

        self.assertEqual(normalized[0]['thumbnail'], LOCAL_PLANT_PLACEHOLDER)
        self.assertNotEqual(normalized[0]['thumbnail'], copihue['thumbnail'])

    @patch('core.views.requests.get')
    def test_uses_inaturalist_before_wikipedia_and_fallback(self, mock_get):
        mock_get.return_value.raise_for_status.return_value = None
        mock_get.return_value.json.return_value = {
            'results': [{
                'default_photo': {'medium_url': 'https://example.com/plant.jpg'},
            }],
        }

        resolved = resolvePlantImage("Acer palmatum 'Bloodgood'", 'https://fallback.jpg')

        self.assertEqual(resolved, 'https://example.com/plant.jpg')
        self.assertEqual(mock_get.call_count, 1)
        self.assertIn('q', mock_get.call_args.kwargs['params'])

    @patch('core.views.requests.get')
    def test_rejects_upgrade_fallback_and_uses_placeholder(self, mock_get):
        import requests
        mock_get.side_effect = requests.exceptions.HTTPError()

        resolved = resolvePlantImage(
            'Unknown plant',
            'https://perenual.com/upgrade_access/test.jpg',
        )

        self.assertEqual(resolved, LOCAL_PLANT_PLACEHOLDER)


@override_settings(IOT_INGEST_API_KEY='test-iot-secret-key')
class IoTTelemetryIngestTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username='iot-owner',
            password='StrongGardenPass123!',
        )
        self.module = GardenModule.objects.create(
            user=self.user,
            mac_address='AA:BB:CC:DD:EE:01',
            nodo_id='nodo_central_01',
            nombre='Maceta Central',
        )
        self.esp32_payload = {
            'nodo': 'nodo_central_01',
            'sensores': {
                'temperatura': 24.5,
                'humedadAmbiente': 58,
                'humedadSuelo': 42,
                'luzSolar': 85,
            },
            'actuadores': {
                'bombaAgua': False,
                'nebulizador': True,
            },
        }

    def test_iot_ingest_accepts_esp32_payload_and_exposes_fields_on_get(self):
        response = self.client.post(
            '/api/iot/telemetry/',
            self.esp32_payload,
            format='json',
            HTTP_X_API_KEY='test-iot-secret-key',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['module'], self.module.id)
        self.assertEqual(response.data['nodo'], 'nodo_central_01')
        self.assertEqual(response.data['temperatura'], 24.5)
        self.assertEqual(response.data['humedad'], 42.0)
        self.assertEqual(response.data['humedad_ambiente'], 58.0)
        self.assertEqual(response.data['luz'], 85.0)
        self.assertIs(response.data['bomba_agua'], False)
        self.assertIs(response.data['nebulizador'], True)

        self.client.force_authenticate(user=self.user)
        get_response = self.client.get('/api/telemetry/')
        self.assertEqual(get_response.status_code, status.HTTP_200_OK)
        item = get_response.data['results'][0]
        self.assertEqual(item['humedad_ambiente'], 58.0)
        self.assertIs(item['bomba_agua'], False)
        self.assertIs(item['nebulizador'], True)
        self.assertEqual(item['nodo'], 'nodo_central_01')

    def test_iot_ingest_rejects_missing_or_invalid_api_key(self):
        for headers in ({}, {'HTTP_X_API_KEY': 'wrong-key'}):
            response = self.client.post(
                '/api/iot/telemetry/',
                self.esp32_payload,
                format='json',
                **headers,
            )
            self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_iot_ingest_returns_404_when_nodo_not_found(self):
        payload = {**self.esp32_payload, 'nodo': 'nodo_inexistente'}
        response = self.client.post(
            '/api/iot/telemetry/',
            payload,
            format='json',
            HTTP_X_API_KEY='test-iot-secret-key',
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_legacy_flat_payload_still_works_on_module_endpoint(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            f'/api/modules/{self.module.id}/telemetry/',
            {'temperatura': 23.0, 'humedad': 55.0, 'luz': 70.0},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(TelemetryLog.objects.filter(module=self.module).count(), 1)


class MultiTenantNodeAndTelemetryFilterTests(APITestCase):
    def setUp(self):
        self.admin_user = get_user_model().objects.create_user(
            username='admin-iot',
            password='StrongGardenPass123!',
        )
        self.other_user = get_user_model().objects.create_user(
            username='sim-user',
            password='StrongGardenPass123!',
        )
        self.real_module = GardenModule.objects.create(
            user=self.admin_user,
            mac_address='AA:BB:CC:DD:EE:10',
            nodo_id='nodo_central_01',
            nombre='Maceta Velxio',
        )
        self.sim_module = GardenModule.objects.create(
            user=self.admin_user,
            mac_address='AA:BB:CC:DD:EE:11',
            nodo_id=None,
            nombre='Maceta Simulada',
        )
        self.other_module = GardenModule.objects.create(
            user=self.other_user,
            mac_address='AA:BB:CC:DD:EE:12',
            nodo_id=None,
            nombre='Maceta Otro Usuario',
        )
        self.real_plant = UserPlant.objects.create(
            module=self.real_module,
            api_species_id='smartgarden-limonero',
            apodo='Limonero Real',
        )
        self.sim_plant = UserPlant.objects.create(
            module=self.sim_module,
            api_species_id='smartgarden-menta',
            apodo='Menta Simulada',
        )

    def test_modules_and_user_plants_include_nodo_id(self):
        self.client.force_authenticate(user=self.admin_user)

        modules_resp = self.client.get('/api/modules/')
        self.assertEqual(modules_resp.status_code, status.HTTP_200_OK)
        modules_by_id = {m['id']: m for m in modules_resp.data['results']}
        self.assertEqual(modules_by_id[self.real_module.id]['nodo_id'], 'nodo_central_01')
        self.assertIsNone(modules_by_id[self.sim_module.id]['nodo_id'])

        plants_resp = self.client.get('/api/user-plants/')
        self.assertEqual(plants_resp.status_code, status.HTTP_200_OK)
        plants_by_id = {p['id']: p for p in plants_resp.data['results']}
        self.assertEqual(plants_by_id[self.real_plant.id]['nodo_id'], 'nodo_central_01')
        self.assertIsNone(plants_by_id[self.sim_plant.id]['nodo_id'])

    def test_telemetry_filter_by_module_multi_tenant_and_ordering(self):
        older = TelemetryLog.objects.create(
            module=self.real_module, temperatura=20.0, humedad=40.0, luz=50.0
        )
        newer = TelemetryLog.objects.create(
            module=self.real_module, temperatura=25.0, humedad=45.0, luz=80.0
        )
        TelemetryLog.objects.create(
            module=self.sim_module, temperatura=22.0, humedad=50.0, luz=60.0
        )
        TelemetryLog.objects.create(
            module=self.other_module, temperatura=19.0, humedad=55.0, luz=70.0
        )

        # Admin filtra por su módulo real y recibe primero el registro más reciente
        self.client.force_authenticate(user=self.admin_user)
        resp = self.client.get(f'/api/telemetry/?module={self.real_module.id}')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        ids = [row['id'] for row in resp.data['results']]
        self.assertEqual(ids, [newer.id, older.id])

        # Otro usuario no puede ver telemetría del módulo real aunque pase ?module=<id>
        self.client.force_authenticate(user=self.other_user)
        other_resp = self.client.get(f'/api/telemetry/?module={self.real_module.id}')
        self.assertEqual(other_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(other_resp.data['results'], [])


@override_settings(IOT_INGEST_API_KEY='test-iot-secret-key')
class BidirectionalCommandsAndBatchTests(APITestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(
            username='cmd-owner',
            password='StrongGardenPass123!',
        )
        self.other = get_user_model().objects.create_user(
            username='cmd-other',
            password='StrongGardenPass123!',
        )
        self.module = GardenModule.objects.create(
            user=self.owner,
            mac_address='AA:BB:CC:DD:EE:20',
            nodo_id='nodo_central_01',
            nombre='Maceta Controlada',
        )

    def test_command_creation_deduplication_delivery_in_telemetry_and_ack(self):
        # 1. Otro usuario no puede crear comandos en este módulo
        self.client.force_authenticate(user=self.other)
        forbidden = self.client.post(
            f'/api/modules/{self.module.id}/commands/',
            {'comando': 'bomba_agua', 'valor': True},
            format='json',
        )
        self.assertEqual(forbidden.status_code, status.HTTP_404_NOT_FOUND)

        # 2. Dueño crea dos comandos del mismo tipo; el primero pasa a 'failed'
        self.client.force_authenticate(user=self.owner)
        first = self.client.post(
            f'/api/modules/{self.module.id}/commands/',
            {'comando': 'bomba_agua', 'valor': True},
            format='json',
        )
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        first_id = first.data['id']

        second = self.client.post(
            f'/api/modules/{self.module.id}/commands/',
            {'comando': 'bomba_agua', 'valor': False},
            format='json',
        )
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        second_id = second.data['id']

        self.assertEqual(DeviceCommand.objects.get(pk=first_id).estado, 'failed')
        self.assertEqual(DeviceCommand.objects.get(pk=second_id).estado, 'pending')

        # 3. ESP32 envía telemetría y recibe pending_commands (que pasan a 'sent')
        self.client.force_authenticate(user=None)
        ingest = self.client.post(
            '/api/iot/telemetry/',
            {
                'nodo': 'nodo_central_01',
                'sensores': {
                    'temperatura': 24.0,
                    'humedadAmbiente': 55,
                    'humedadSuelo': 40,
                    'luzSolar': 75,
                },
                'actuadores': {'bombaAgua': False, 'nebulizador': False},
            },
            format='json',
            HTTP_X_API_KEY='test-iot-secret-key',
        )
        self.assertEqual(ingest.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            ingest.data['pending_commands'],
            [{'id': second_id, 'comando': 'bomba_agua', 'valor': False}],
        )
        self.assertEqual(DeviceCommand.objects.get(pk=second_id).estado, 'sent')

        # 4. GET /api/iot/commands/?nodo=... devuelve el comando aún en 'sent'
        poll = self.client.get(
            '/api/iot/commands/?nodo=nodo_central_01',
            HTTP_X_API_KEY='test-iot-secret-key',
        )
        self.assertEqual(poll.status_code, status.HTTP_200_OK)
        self.assertEqual(len(poll.data), 1)
        self.assertEqual(poll.data[0]['id'], second_id)

        # 5. ESP32 confirma con ACK -> pasa a 'executed' con executed_at
        ack = self.client.post(
            f'/api/iot/commands/{second_id}/ack/',
            {},
            format='json',
            HTTP_X_API_KEY='test-iot-secret-key',
        )
        self.assertEqual(ack.status_code, status.HTTP_200_OK)
        self.assertEqual(ack.data['estado'], 'executed')
        self.assertIsNotNone(ack.data['executed_at'])

    def test_offline_batch_ingest_preserves_timestamps_and_validates_limits_and_ranges(self):
        # Batch válido con timestamps históricos
        batch_payload = {
            'nodo': 'nodo_central_01',
            'lecturas': [
                {
                    'sensores': {
                        'temperatura': 21.5,
                        'humedadAmbiente': 60,
                        'humedadSuelo': 48,
                        'luzSolar': 30,
                    },
                    'actuadores': {'bombaAgua': False, 'nebulizador': False},
                    'timestamp': '2026-12-07T10:00:00Z',
                },
                {
                    'sensores': {
                        'temperatura': 25.0,
                        'humedadAmbiente': 52,
                        'humedadSuelo': 44,
                        'luzSolar': 82,
                    },
                    'actuadores': {'bombaAgua': True, 'nebulizador': False},
                    'timestamp': '2026-12-07T11:00:00Z',
                },
            ],
        }
        resp = self.client.post(
            '/api/iot/telemetry/',
            batch_payload,
            format='json',
            HTTP_X_API_KEY='test-iot-secret-key',
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data['created'], 2)
        self.assertIn('pending_commands', resp.data)
        self.assertEqual(TelemetryLog.objects.filter(module=self.module).count(), 2)
        timestamps = list(
            TelemetryLog.objects.filter(module=self.module)
            .order_by('timestamp')
            .values_list('timestamp', flat=True)
        )
        self.assertEqual(timestamps[0].hour, 10)
        self.assertEqual(timestamps[1].hour, 11)

        # Rechaza valores fuera de rango físico (integridad)
        bad_range = self.client.post(
            '/api/iot/telemetry/',
            {
                'nodo': 'nodo_central_01',
                'sensores': {
                    'temperatura': 150.0,
                    'humedadSuelo': 40,
                    'luzSolar': 50,
                },
            },
            format='json',
            HTTP_X_API_KEY='test-iot-secret-key',
        )
        self.assertEqual(bad_range.status_code, status.HTTP_400_BAD_REQUEST)

        # Rechaza más de 50 lecturas en un batch
        too_many = self.client.post(
            '/api/iot/telemetry/',
            {
                'nodo': 'nodo_central_01',
                'lecturas': [
                    {'sensores': {'temperatura': 22.0, 'humedadSuelo': 50, 'luzSolar': 60}}
                    for _ in range(51)
                ],
            },
            format='json',
            HTTP_X_API_KEY='test-iot-secret-key',
        )
        self.assertEqual(too_many.status_code, status.HTTP_400_BAD_REQUEST)
