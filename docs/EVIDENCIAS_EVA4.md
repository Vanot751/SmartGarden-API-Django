# SmartGarden — Evidencias Verificables (Evaluación Sumativa 4)

**Asignatura:** Programación Backend (TI3041) — INACAP  
**Integrantes:** Alexander Cortés y Angelo Zamora  
**URLs Públicas en Producción:**
* **Frontend Web (React + Three.js):** https://smart-garden-web-react.vercel.app
* **Backend API (Django REST):** https://smart-garden-api-django.vercel.app
* **Documentación Swagger / OpenAPI:** https://smart-garden-api-django.vercel.app/api/docs/
* **Video Demostrativo (YouTube):** https://youtu.be/H4_iMv4RKBg

---

## 1. Evidencia de Continuidad ES03 y Pruebas Automatizadas

### 1.1 Pruebas Nativas de Django (`python manage.py test core`)
Ejecución de la suite unitaria y de integración en `API-Django/core/tests.py` (registro de usuarios, login dual por usuario o correo electrónico y resolución de catálogo botánico):

```text
Found 12 test(s).
test_login_with_email_case_insensitive_on_auth_login_and_token ... ok
test_login_with_email_rejects_wrong_password ... ok
test_login_with_explicit_email_field ... ok
test_login_with_username_returns_tokens_and_canonical_username ... ok
test_register_creates_user_and_returns_tokens ... ok
test_register_rejects_duplicate_username ... ok
test_catalog_copihue_resolves_by_scientific_name ... ok
test_catalog_never_reuses_generic_local_thumbnail ... ok
test_manzanilla_has_english_search_aliases ... ok
test_normalizes_cultivar_and_hybrid_names ... ok
test_rejects_upgrade_fallback_and_uses_placeholder ... ok
test_uses_inaturalist_before_wikipedia_and_fallback ... ok
----------------------------------------------------------------------
Ran 12 tests in 9.470s

OK
```

### 1.2 Colección de Pruebas Postman (`SmartGarden_EVA4_Postman_Collection.json`)
Se ejecutaron las **8 peticiones / 14 aserciones** contra el servidor público en Vercel (`https://smart-garden-api-django.vercel.app`), cubriendo casos exitosos (`200 OK`) y rechazos controlados (`400 Bad Request` y `401 Unauthorized`):

* **Resultado:** `All 14 | Passed 14 | Failed 0`

![Ejecución exitosa de la colección Postman (14/14 PASS)](./img/evidencia_postman_14_pass.jpg)

---

## 2. Evidencia Característica Avanzada 1: Datos en Tiempo Real (< 30ms)

* **Tecnología:** Firebase Realtime Database (RTDB) vía Server-Sent Events (SSE) / `onValue`.
* **Aislamiento y Reglas:** Los datos se segregan por operador bajo la ruta `/telemetria/<username>/actual.json` y `/telemetria/<username>/actuadores.json`, evitando escrituras cruzadas entre cuentas.
* **Ejemplo de payload JSON en tiempo real:**

```json
{
  "temperatura": 24.5,
  "humedad": 68.0,
  "luz": 742.0,
  "nodo": "ESP32-SmartGarden-01",
  "user": "sicosis3dfx",
  "actuadores": {
    "bombaAgua": false,
    "nebulizador": false,
    "dosisRiegoMl": 100,
    "paradaEmergencia": false
  }
}
```

![Dashboard Tiempo Real — Bomba ON, Nebulizador ON y botón E-STOP activo](./img/evidencia_tiemporeal_actuadores.png)

---

## 3. Evidencia Característica Avanzada 2: FloraBot IA con Telemetría Viva

* **Endpoint Backend:** `POST https://smart-garden-api-django.vercel.app/api/chat/` (protegido con `JWT Bearer`).
* **Proveedor:** GroqCloud (`openai/gpt-oss-120b`), credencial `GROQ_API_KEY` almacenada exclusivamente en variables de entorno de Vercel.

### Ejemplo Request HTTP/JSON (Caso Exitoso)
```json
{
  "message": "¿Cómo está mi planta ahora mismo?",
  "plant_context": {
    "apodo": "Limonero Sutil",
    "especie": "Citrus limon",
    "temperatura": 24.5,
    "humedad": 32,
    "luz": 65,
    "temp_min": 10.0,
    "temp_max": 32.0,
    "humedad_optima": 60
  },
  "history": []
}
```

### Ejemplo Response HTTP `200 OK`
```json
{
  "status": "success",
  "reply": "Tu Limonero Sutil presenta una humedad de suelo baja (32% frente a un óptimo de 60%). Con 24.5 °C y buena luz (65%), conviene aplicar un riego moderado (aprox. 150-200 ml) hasta recuperar el rango óptimo sin encharcar."
}
```

### Ejemplo Response Error Controlado HTTP `400 Bad Request` (Mensaje vacío)
```json
{
  "error": "El campo 'message' es obligatorio."
}
```

![FloraBot IA respondiendo con telemetría viva — Limonero Sutil y Ciruelo en maceta](./img/evidencia_florabot_ia.jpg)

---

## 4. Evidencia Característica Avanzada 3: Gemelo Digital 3D y Gráficos Dinámicos

* **Tecnología:** `Three.js` (WebGL) + `Chart.js`.
* **Comportamiento reactivo:** El sustrato 3D y el follaje reaccionan a la humedad del suelo y temperatura provenientes de la telemetría; los gráficos históricos muestran curvas de 24h/7d contrastadas contra los límites `temp_min`, `temp_max` y `humedad_optima` de la API Django.
![Gemelo Digital 3D con sustrato reactivo y gráfico histórico 24h (Chart.js)](./img/evidencia_gemelo3d_grafico.jpg)

---

## 5. Evidencia de Seguridad y Despliegue en Producción

* **Protección de Secretos:** `.env` excluido vía `.gitignore`; plantillas limpias en `API-Django/.env.example` y `Web-React/.env.example`.
* **Aislamiento Multi-Tenant en Django:** Cada ViewSet filtra estrictamente `queryset.filter(user=request.user)` y requiere `IsAuthenticated`.
* **Despliegue Público:** Verificado en Swagger (`/api/docs/`) y Panel Admin (`/admin/`) en Vercel.
![Swagger UI — Endpoints documentados en producción: auth, chat, modules, plants](./img/evidencia_swagger_api.png)
