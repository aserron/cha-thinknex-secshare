# Entregable 5: Documentación Operativa, Decisiones y Pendientes

## 0. Selección y Justificación del Flujo Implementado en el Prototipo (Entregable 4)

De acuerdo con la pauta (*"Código ejecutable de un flujo relevante, seleccionado y justificado por el postulante"*), el prototipo implementa el **corte vertical completo de compartición segura y trazabilidad de extremo a extremo** (`UC-01` a `UC-14`):

1. **Consulta al sistema documental existente por `document_id`** (`mock-upstream-dms`) y **emisión de enlace con vigencia de 48h** por `EMAIL` o `SECURE_LINK` registrando quién, cuándo y por qué medio se compartió (`UC-01`, `UC-02`).
2. **Verificación de posesión del correo autorizado mediante OTP de un solo uso** y **descarga vía pasarela al sistema origen** sin duplicar almacenamiento (`UC-05`, `UC-06`, `UC-07`).
3. **Revocación anticipada, bloqueo de abusos/expiración y consulta filtrada sobre auditoría inmutable** (`UC-03`, `UC-04`, `UC-08`, `UC-09`).

**Por qué se seleccionó este flujo frente a otros módulos periféricos**:
- Cubre de principio a fin el riesgo principal de negocio (evitar pérdida de control sobre documentos compartidos con externos y asegurar evidencia no alterable de envío, acceso y rechazo).
- Excluye deliberadamente componentes comoditizados que no aportan validación arquitectónica al problema central (ABM de usuarios internos, portales de carga de archivos que duplicarían al sistema existente o integraciones SMTP comerciales con credenciales externas).

---

## 1. Requisitos de Ejecución

- **Opción recomendada (Contenedores)**: Docker Engine y Docker Compose (`docker compose version`). No requiere instalar Python ni configurar archivos `.env` adicionales para la demostración inicial.
- **Opción local (Sin Docker)**: Python `3.12+` (`3.13` recomendado) y gestor [`uv`](https://docs.astral.sh/uv/).

---

## 2. Instrucciones de Ejecución Paso a Paso

### 2.1 Ejecución con Docker Compose (Dos contenedores reales)

Levanta simultáneamente el servicio simulado del sistema documental existente (`mock-upstream-dms`) y la API principal (`secureshare-api`):

```powershell
docker compose up --build -d
```

Puntos de acceso disponibles una vez iniciado:
- **Interfaz mínima de evaluación (Operador + Mock Email)**: `http://localhost:8000/`
- **Documentación interactiva OpenAPI (Swagger UI)**: `http://localhost:8000/docs`
- **Estado de salud**: `http://localhost:8000/api/v1/health`

Para ejecutar el recorrido automatizado de casos de uso contra los contenedores activos:

```powershell
uv run python scripts/demo.py --base-url http://localhost:8000
```

Para detener y limpiar volúmenes:

```powershell
docker compose down -v
```

### 2.2 Ejecución Local con `uv` (Desarrollo y Pruebas)

1. Crear archivo `.env` local a partir de la plantilla de datos ficticios:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Instalar dependencias bloqueadas:
   ```powershell
   uv sync
   ```
3. Ejecutar la suite automatizada de pruebas (`UC-01` a `UC-14` e inmutabilidad SQLite):
   ```powershell
   uv run pytest -v
   ```
4. Ejecutar verificación estática de estilo y calidad:
   ```powershell
   uv run ruff check .
   uv run ruff format --check .
   ```
5. Ejecutar la demostración autónoma en memoria (sin levantar puertos):
   ```powershell
   uv run python scripts/demo.py
   ```
6. Si desea levantar ambos procesos manualmente sin Docker en dos terminales PowerShell:
   ```powershell
   # Terminal 1: Sistema documental existente simulado
   $env:UPSTREAM_API_KEY="fictitious-upstream-dev-key-not-secret"
   uv run uvicorn secureshare.upstream_mock.app:app --port 8001

   # Terminal 2: Servicio SecureShare (lee .env automáticamente)
   uv run uvicorn secureshare.main:app --port 8000
   ```

---

## 3. Credenciales Ficticias de Prueba

Definidas exclusivamente en `.env.example` y `docker-compose.yml` para evaluación local (ninguna credencial existe en el código fuente dentro de `src/`):

| Rol | Usuario (`HTTPBasic`) | Contraseña ficticia | Uso sugerido |
| :--- | :--- | :--- | :--- |
| Operador Interno 1 | `ana.morales@thinknex.test` | `demo-ana-2026` | Compartir documentos y consultar auditoría |
| Operador Interno 2 | `carlos.silva@thinknex.test` | `demo-carlos-2026` | Compartir por segundo canal, revocar y validar atribución multiusuario |

---

## 4. Guía Rápida de Prueba en la Interfaz Mínima (`UC-10` a `UC-14`)

1. Abrir `http://localhost:8000/`.
2. Seleccionar una de las cuentas operadoras precargadas para entorno local (o escribir usuario/clave) y pulsar **Cargar catálogo**.
3. Elegir un documento del catálogo precargado (`DOC-001` a `DOC-007`, incluyendo textos de dominio público en `.txt`, `.md`, `.csv` y `.json`), ingresar un correo destinatario (externo como `cliente@empresa.cl` o interno como `carlos.silva@thinknex.test`), seleccionar `EMAIL` o `SECURE_LINK` y pulsar **Crear enlace seguro (48h)**.
4. Abrir la URL `/s/{token}` generada (desde el cuadro de resultado o desde el correo de invitación visible en la sección **Bandeja Mock Email**).
5. En la vista del destinatario (`/s/{token}`), pulsar **Solicitar código OTP**, copiar el código de 6 dígitos que aparece en **Bandeja Mock Email**, ingresarlo en el campo de verificación y pulsar **Verificar OTP**.
6. Pulsar **Descargar documento** y comprobar en la tabla de **Historial de Auditoría** los eventos `DOCUMENT_SHARED`, `OTP_SENT`, `OTP_VERIFIED` y `DOCUMENT_ACCESSED` con su autor, fecha UTC y medio empleado.

---

## 5. Resumen de Decisiones Técnicas

Documentadas en detalle en [`docs/adr/`](adr/README.md):
- **Enlaces de capacidad + OTP de uso único ([ADR-001](adr/ADR-001-enlaces-capacidad-y-otp.md))**: asegura expiración efectiva de 48 horas y revocación incluso cuando se comparte por correo electrónico, evitando que un adjunto pierda control al salir de la organización.
- **Pasarela bajo demanda hacia la API REST origen sin duplicar archivos ([ADR-002](adr/ADR-002-integracion-sistema-documental-dos-contenedores.md))**: mantiene una única fuente de verdad documental.
- **Atribución autenticada proporcional ([ADR-003](adr/ADR-003-autenticacion-operadores-http-basic.md))**: garantiza veracidad en "quién realizó la acción" sin añadir infraestructura OAuth2 fuera del alcance del desafío.
- **Inmutabilidad relacional ([ADR-004](adr/ADR-004-auditoria-inmutable-append-only.md))**: triggers SQLite impiden ediciones o eliminaciones en `audit_events`.
- **Simulación aislada de correo ([ADR-005](adr/ADR-005-interfaz-minima-y-bandeja-correo-simulada.md))**: `ENABLE_DEV_OUTBOX=true` permite evaluar el flujo OTP sin cuentas SMTP externas y se apaga (`false`) fuera de desarrollo.

---

## 6. Limitaciones Actuales del Prototipo y Trabajo Pendiente

El análisis exhaustivo de vectores de abuso conocidos (*spoofing* de `X-Forwarded-For`, exposición de *Mock Email*, *OTP flooding*, alcance de triggers SQLite) y notas específicas de compatibilidad sobre Windows 11 y binarios nativos se encuentran dedicados en:
- [`docs/08-limitaciones-y-vectores-seguridad.md`](08-limitaciones-y-vectores-seguridad.md)
- [`docs/09-notas-entorno-win11-y-binarios.md`](09-notas-entorno-win11-y-binarios.md)

| Área | Limitación actual en el prototipo | Evolución prevista para producción |
| :--- | :--- | :--- |
| **Identidad de operadores** | Cuentas estáticas cargadas desde variable de entorno con `HTTPBasic`. | Integración con proveedor OIDC/SSO corporativo de ThinkNex y control de acceso basado en roles (operador vs. auditor). |
| **Despacho de correo** | Persistencia en tabla `simulated_emails` para lectura local. | Conector asíncrono con servicio transaccional corporativo (AWS SES / SendGrid / Exchange) con reintentos, colas y `ENABLE_DEV_OUTBOX=false`. |
| **Motor de persistencia** | SQLite en modo `WAL` (escritor único en nodo local). | PostgreSQL administrado con rol de aplicación sin privilegios `UPDATE`/`DELETE` sobre `audit_events` y envío continuo de logs a SIEM / almacenamiento WORM. |
| **Control de abuso de red** | Límite de 5 intentos por código OTP a nivel de share. | *Rate limiting* distribuido por dirección IP y por destinatario en API Gateway / WAF para mitigar inundación de solicitudes `request-otp`. |
| **Tamaño de documentos** | Lectura HTTP en memoria adecuada para documentos corporativos estándar. | Streaming por fragmentos (`aiter_bytes`) de extremo a extremo con límites de tamaño máximo configurables. |
