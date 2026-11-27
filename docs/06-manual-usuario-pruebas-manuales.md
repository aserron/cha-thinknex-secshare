# Manual de Usuario y Guía de Pruebas Manuales

Este manual detalla cómo ejecutar y comprobar manualmente cada funcionalidad del sistema (`UC-01` a `UC-14`), tanto desde el navegador web (simulando dos clientes independientes) como desde Swagger UI (`/docs`) y PowerShell.

---

## 1. Puesta en Marcha del Sistema

Elija una de las dos modalidades siguientes antes de iniciar las pruebas.

### Opción A: Con Docker Compose (Recomendada si Docker Desktop está activo)

```powershell
docker compose up --build -d
```

Verifique que ambos servicios respondan:

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health
```

Resultado esperado: `status : ok`.

### Opción B: Con `uv` en Local (Dos terminales PowerShell, sin Docker)

**Terminal 1 (Sistema documental existente simulado en puerto `8001`):**
```powershell
$env:UPSTREAM_API_KEY = "fictitious-upstream-dev-key-not-secret"
uv run uvicorn secureshare.upstream_mock.app:app --port 8001
```

**Terminal 2 (Servicio principal SecureShare en puerto `8000`):**
```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
uv run uvicorn secureshare.main:app --port 8000
```

### Credenciales Ficticias de Operadores Internos

| Operador | Correo (`HTTPBasic`) | Contraseña | Propósito en las pruebas |
| :--- | :--- | :--- | :--- |
| Operador 1 | `ana.morales@thinknex.test` | `demo-ana-2026` | Consultar catálogo y compartir documentos |
| Operador 2 | `carlos.silva@thinknex.test` | `demo-carlos-2026` | Compartir como segundo autor y revocar enlaces |

---

## 2. Preparación para Simular Dos Clientes en el Navegador

Para reproducir de manera realista la separación entre quien comparte dentro de ThinkNex y quien recibe afuera:

1. **Cliente A (Operador Interno)**: abra una ventana normal del navegador en `http://localhost:8000/`.
2. **Cliente B (Destinatario Externo o Interno)**: abra una **ventana privada / incógnito** (o un segundo navegador distinto) donde pegará los enlaces `/s/{token}` generados por el Cliente A.

---

## 3. Detalle de Pruebas Manuales por Funcionalidad

### Prueba 1: Autenticación de Operador y Consulta del Catálogo Documental (`UC-01`, `UC-10`)

**Objetivo**: comprobar que solo operadores autenticados pueden consultar los documentos del sistema origen y que el catálogo carga los 7 documentos iniciales (`DOC-001` a `DOC-007`).

1. En el **Cliente A** (`http://localhost:8000/`), ubique la sección **Operación Interna y Auditoría** -> **1. Credenciales del Operador (HTTPBasic)**.
2. Mantenga seleccionada la cuenta `ana.morales@thinknex.test` y pulse **Cargar catálogo documental**.
   - **Resultado esperado**: el recuadro de estado cambia a verde indicando `Autenticado como ana.morales@thinknex.test. 7 documentos disponibles.` y el selector **Documento del sistema existente** muestra desde `DOC-001` hasta `DOC-007`.
3. **Validación de rechazo por credencial inválida (`HTTP 401`)**:
   - Cambie temporalmente el campo **Contraseña operador** a `clave-incorrecta` y pulse **Cargar catálogo documental**.
   - **Resultado esperado**: el recuadro pasa a rojo mostrando `Invalid operator credentials` (o el navegador solicita credenciales válidas).
   - Vuelva a seleccionar `ana.morales@thinknex.test (Operador 1)` en el selector superior para restaurar la clave correcta.
4. **Consulta puntual por `document_id` en Swagger (`/docs`)**:
   - Abra `http://localhost:8000/docs`, pulse **Authorize**, ingrese `ana.morales@thinknex.test` y `demo-ana-2026`.
   - Ejecute `GET /api/v1/documents/{document_id}` con `DOC-004`.
   - **Resultado esperado**: respuesta `200 OK` con `filename: "don-quijote-cap1-cervantes-1605.txt"`, `size_bytes` y hash `sha256` de 64 caracteres.

---

### Prueba 2: Compartir Documento por Correo Electrónico (`EMAIL`) (`UC-02`, `UC-11`, `UC-12`)

**Objetivo**: emitir un enlace con expiración inicial de 48 horas enviado por correo simulado y verificar su registro en auditoría.

1. En el **Cliente A**, dentro de **2. Compartir Documento (Vigencia inicial: 48 horas)**:
   - **Documento del sistema existente**: elija `DOC-004 - Don Quijote de la Mancha...`
   - **Correo destinatario autorizado**: escriba `contacto@proveedor-externo.cl`
   - **Medio de compartición**: marque **Correo electrónico (EMAIL)**
2. Pulse **Crear enlace seguro (48h)**.
3. **Resultados esperados**:
   - Aparece la URL generada (`http://localhost:8000/s/<token>`) junto al botón **Copiar enlace**.
   - En **Bandeja de Correo Simulada - Mock Email** aparece un correo `[SHARE_INVITATION]` dirigido a `contacto@proveedor-externo.cl` con la fecha de vencimiento (+48h UTC) y el enlace seguro.
   - En **3. Enlaces Emitidos y Revocación** aparece la fila en estado `ACTIVE (descargas: 0)`.
   - En **4. Historial de Auditoría Inmutable** aparece un evento `DOCUMENT_SHARED` con **Quién** = `ana.morales@thinknex.test (OPERATOR)`, **Medio** = `EMAIL` y **Documento / Destinatario** = `DOC-004 / contacto@proveedor-externo.cl`.

---

### Prueba 3: Compartir Documento por Enlace Seguro Directo (`SECURE_LINK`) (`UC-02`, `UC-11`)

**Objetivo**: comprobar la compartición por enlace directo con un segundo operador interno (hacia un usuario interno o externo) sin despacho de correo de invitación inicial.

1. En el **Cliente A**, cambie el selector **Cuentas ficticias locales** a `carlos.silva@thinknex.test (Operador 2)`.
2. En el formulario **2. Compartir Documento**:
   - **Documento**: elija `DOC-005 - Declaración Universal de los Derechos Humanos...`
   - **Correo destinatario autorizado**: escriba `ana.morales@thinknex.test` (o un correo externo como `auditor@cliente.cl`)
   - **Medio de compartición**: marque **Enlace seguro directo (SECURE_LINK)**
3. Pulse **Crear enlace seguro (48h)** y luego **Copiar enlace**.
   - **Resultados esperados**:
     - Se entrega el enlace directo `http://localhost:8000/s/<token>` y el mensaje `Copiado` confirma la copia al portapapeles.
     - **No** se agrega un correo `SHARE_INVITATION` en Mock Email (porque el canal elegido fue `SECURE_LINK`).
     - En **Historial de Auditoría** queda registrado `DOCUMENT_SHARED` con **Quién** = `carlos.silva@thinknex.test`, **Medio** = `SECURE_LINK` y `DOC-005`.

---

### Prueba 4: Aceptar el Enlace desde Otro Cliente, Verificar OTP y Descargar (`UC-05`, `UC-06`, `UC-07`, `UC-13`, `UC-14`)

**Objetivo**: completar el flujo del destinatario desde un segundo cliente sin credenciales de operador.

1. Tome el enlace copiado en la Prueba 2 (`http://localhost:8000/s/<token>`) y ábralo en el **Cliente B (ventana de incógnito)**.
   - **Resultado esperado (`UC-05`)**: la sección superior **Acceso de Destinatario Autorizado** carga automáticamente el token y muestra en verde el título del documento, el correo enmascarado (`c***@proveedor-externo.cl`) y la fecha de expiración. El botón **Descargar documento autorizado** permanece deshabilitado.
2. Pulse **Solicitar código OTP**.
   - **Resultado esperado (`UC-05`, `UC-12`)**: aparece el mensaje confirmando el envío del OTP al correo enmascarado, y en la sección **Bandeja de Correo Simulada - Mock Email** aparece un nuevo mensaje `[OTP_CODE]` con un código numérico de 6 dígitos.
3. En la tarjeta `[OTP_CODE]` de **Mock Email**, pulse **Usar código OTP XXXXXX** (o escriba manualmente los 6 dígitos en el campo **Código OTP (6 dígitos)**) y pulse **Verificar OTP**.
   - **Resultado esperado (`UC-06`, `UC-13`)**: el recuadro cambia a `Identidad verificada. Ya puede descargar el documento autorizado.` y se habilita el botón **Descargar documento autorizado**.
4. Pulse **Descargar documento autorizado**.
   - **Resultado esperado (`UC-07`, `UC-14`)**: el navegador descarga el archivo `don-quijote-cap1-cervantes-1605.txt` íntegro y legible.
5. Regrese al **Cliente A** y pulse **Filtrar auditoría**:
   - **Resultado esperado**: verá la secuencia completa en UTC (`DOCUMENT_SHARED` -> `OTP_SENT` -> `OTP_VERIFIED` -> `DOCUMENT_ACCESSED`) y el contador del share habrá subido a `ACTIVE (descargas: 1)`.

---

### Prueba 5: Uso Único del OTP y Bloqueo por Intentos Fallidos (`UC-06`, `UC-08`)

**Objetivo**: comprobar que un código OTP ya utilizado no puede repetirse y que tras 5 intentos fallidos el código se bloquea.

1. **Prueba de no reutilización (uso único)**:
   - En el **Cliente B**, vuelva a escribir los mismos 6 dígitos que ya usó en la Prueba 4 y pulse **Verificar OTP**.
   - **Resultado esperado**: rechazo con mensaje `OTP has not been requested or has expired` (`HTTP 401`) y registro `OTP_FAILED` (`reason: OTP_MISSING_OR_EXPIRED`) en auditoría.
2. **Prueba de límite de fuerza bruta (máximo 5 intentos)**:
   - Pulse nuevamente **Solicitar código OTP** para generar un código fresco.
   - Ingrese `000000` (código incorrecto) y pulse **Verificar OTP** cuatro veces seguidas: observará rechazo `Invalid OTP verification code` (`HTTP 401`) en cada intento.
   - En el **quinto intento** con `000000`, pulse **Verificar OTP**: el sistema responde `Maximum OTP verification attempts exceeded; request a new code` (`HTTP 429`) e invalida el código activo.
   - En el **Cliente A**, revise la tabla de auditoría: verá los 5 eventos `OTP_FAILED` con el conteo de intentos y el bloqueo en el quinto intento.

---

### Prueba 6: Revocación Manual Anticipada de un Enlace (`UC-03`, `UC-08`, `UC-11`)

**Objetivo**: verificar que al revocar un share antes de las 48 horas queda inutilizado de inmediato para cualquier operación posterior.

1. En el **Cliente A**, vaya a **3. Enlaces Emitidos y Revocación** y localice un share en estado `ACTIVE`.
2. Pulse el botón rojo **Revocar** en esa fila.
   - **Resultado esperado**: el estado cambia de inmediato a `REVOKED`, indicando qué operador ejecutó la revocación, y se agrega el evento `SHARE_REVOKED` en auditoría.
3. En el **Cliente B**, pegue el token de ese enlace revocado y pulse **Validar enlace** (o intente **Solicitar código OTP** / **Descargar documento autorizado**):
   - **Resultado esperado**: rechazo `Shared link has been revoked` (`HTTP 410 Gone`) y nuevo evento `ACCESS_DENIED` (`reason: SHARE_REVOKED`) registrado en auditoría.

---

### Prueba 7: Consulta y Filtrado del Historial de Auditoría (`UC-04`, `UC-11`)

**Objetivo**: responder con filtros precisos quién compartió o accedió a cada documento, cuándo y por qué medio.

1. En el **Cliente A**, ubique **4. Historial de Auditoría Inmutable**.
2. Pruebe las siguientes combinaciones y pulse **Filtrar auditoría** en cada una:
   - **Medio = `EMAIL`** y **Acción = `DOCUMENT_SHARED`**: lista únicamente las comparticiones realizadas por correo electrónico.
   - **Medio = `SECURE_LINK`**: muestra las comparticiones, revocaciones o accesos asociados a enlaces directos.
   - **Documento = `DOC-004`** y **Acción = `DOCUMENT_ACCESSED`**: muestra exactamente quién descargó ese documento y en qué instante UTC.
3. Para filtros adicionales (`actor_id`, `share_id`, `from_date`, `to_date`), ejecute `GET /api/v1/audit` desde `http://localhost:8000/docs`.

---

### Prueba 8: Rechazo de Token Inexistente y Errores del Sistema Origen (`UC-08`, `UC-09`)

**Objetivo**: confirmar que los accesos inválidos y las fallas del sistema documental existente quedan auditados sin exponer información interna sensible.

1. **Token inexistente (`UC-08`)**:
   - Abra en el navegador `http://localhost:8000/s/token-inventado-no-existe`.
   - **Resultado esperado**: mensaje `Shared link is invalid or does not exist` (`HTTP 404`) y registro en auditoría con **Acción** = `ACCESS_DENIED`, **Quién** = `anonymous (VISITOR)` y `detail = {"operation": "INSPECT_SHARE", "reason": "INVALID_TOKEN"}`.
2. **Documento inexistente en el sistema origen (`UC-09`)**:
   - Ejecute en PowerShell una solicitud para compartir un identificador inexistente (`DOC-999`):
     ```powershell
     $pair = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("ana.morales@thinknex.test:demo-ana-2026"))
     Invoke-WebRequest -Method Post -Uri "http://localhost:8000/api/v1/shares" `
       -Headers @{ Authorization = "Basic $pair" } `
       -ContentType "application/json" `
       -Body '{"document_id":"DOC-999","recipient_email":"ext@cliente.cl","channel":"EMAIL"}' `
       -SkipHttpErrorCheck | Select-Object StatusCode, Content
     ```
   - **Resultado esperado**: `StatusCode = 404` con mensaje controlado `{"detail":"Document not found in upstream system"}` (sin exponer URLs internas ni claves) y evento `UPSTREAM_ERROR` (`reason: DOCUMENT_NOT_FOUND`) en auditoría.
3. **Caída temporal del sistema documental origen (`UC-09`)**:
   - Detenga momentáneamente el servicio origen (`docker compose stop mock-upstream-dms` o `Ctrl+C` en la Terminal 1 si usa `uv`).
   - En el **Cliente A**, pulse **Cargar catálogo documental** o intente crear un share.
   - **Resultado esperado**: error controlado `Upstream document system is temporarily unavailable` (`HTTP 502`) y evento `UPSTREAM_ERROR` (`reason: UPSTREAM_UNAVAILABLE`) en auditoría.
   - Vuelva a levantar el servicio origen (`docker compose start mock-upstream-dms` o reinicie el comando en la Terminal 1).

---

## 4. Prueba Manual Completa por Consola (PowerShell, Dos Clientes)

Si desea validar todo el ciclo manualmente desde línea de comandos sin navegador:

```powershell
# 1. Cliente Operador (Ana) consulta el catalogo y crea un share por EMAIL para DOC-006
$auth = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes("ana.morales@thinknex.test:demo-ana-2026"))
$opHeaders = @{ Authorization = "Basic $auth" }

Invoke-RestMethod -Uri "http://localhost:8000/api/v1/documents/DOC-006" -Headers $opHeaders

$share = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/shares" `
  -Headers $opHeaders -ContentType "application/json" `
  -Body '{"document_id":"DOC-006","recipient_email":"revisor@externo.cl","channel":"EMAIL"}'

$token = ($share.share_url -split "/s/")[1]
Write-Host "Enlace compartido:" $share.share_url

# 2. Cliente Destinatario (sin credenciales de operador) valida enlace, pide OTP y descarga
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/public/shares/$token"
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/public/shares/$token/request-otp"

$mail = (Invoke-RestMethod -Uri "http://localhost:8000/api/v1/dev/outbox?share_id=$($share.id)" |
  Where-Object { $_.kind -eq "OTP_CODE" })[0]
$otp = ([regex]::Match($mail.body, "\b(\d{6})\b")).Groups[1].Value

$grantResp = Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/v1/public/shares/$token/verify-otp" `
  -ContentType "application/json" -Body (@{ otp_code = $otp } | ConvertTo-Json)

Invoke-RestMethod -Uri "http://localhost:8000/api/v1/public/shares/$token/download" `
  -Headers @{ Authorization = "Bearer $($grantResp.download_grant)" }

# 3. Cliente Operador consulta la auditoria del share creado
Invoke-RestMethod -Uri "http://localhost:8000/api/v1/audit?share_id=$($share.id)" -Headers $opHeaders |
  Format-Table id, occurred_at, actor_id, channel, action, document_id
```
