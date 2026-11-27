# Limitaciones del Prototipo, Supuestos de Frontera y Vectores de Abuso Conocidos

Por criterio de proporcionalidad, el prototipo acota su implementación al flujo esencial de compartición y auditoría. Este documento declara de forma transparente los **defectos de seguridad conocidos (*known security trade-offs*)**, **vectores de suplantación (*spoofing*) y abuso** derivados de las simplificaciones del prototipo, los supuestos bajo los cuales son aceptables en evaluación y los controles obligatorios antes de exponer el servicio en producción.

---

## 1. Resumen Ejecutivo de Vectores y Brechas Conocidas

| ID | Categoría | Vector / Limitación conocida en el prototipo | Severidad en prod | Remediación requerida para producción |
| :--- | :--- | :--- | :--- | :--- |
| `LIM-01` | Spoofing de red | Suplantación de IP en auditoría vía cabecera `X-Forwarded-For` | Media | Aceptar `X-Forwarded-For` solo desde proxies reversos confiables (`trusted_hosts`). |
| `LIM-02` | Simulación / Bypasses | Exposición de códigos OTP e invitaciones cuando `ENABLE_DEV_OUTBOX=true` | Crítica (si se activa en prod) | Forzar `ENABLE_DEV_OUTBOX=false`, eliminar endpoint `/dev/outbox` y usar SMTP/SES real. |
| `LIM-03` | Spoofing de correo | Ausencia de transporte SMTP real con validación SPF, DKIM y DMARC | Alta | Proveedor transaccional autenticado con dominio firmado y TLS obligatorio. |
| `LIM-04` | Identidad / Autorización | `HTTPBasic` estático sin MFA, sin sesiones revocables y sin segregación de roles | Alta | Federación OIDC/SSO corporativa con MFA y RBAC (emisor vs. supervisor vs. auditor). |
| `LIM-05` | Abuso / Fuerza bruta | Inundación de `request-otp` (*OTP flooding*) y reinicio del contador de intentos | Alta | *Cooldown* por share, tope total de OTPs emitidos por enlace y *rate limiting* por IP en WAF/Redis. |
| `LIM-06` | Reutilización de sesión | `download_grant` sin estado reutilizable durante 15 minutos sin ligadura de IP/sesión | Media | Invalidar el `jti` en el primer uso (*single-use grant*) o atarlo a cookie `HttpOnly; Secure`. |
| `LIM-07` | Integridad de auditoría | Triggers SQLite vulnerables ante un atacante con permisos OS sobre el archivo `.db` | Media | PostgreSQL con rol sin permisos `UPDATE`/`DELETE`/`DROP` y envío en tiempo real a SIEM/WORM. |
| `LIM-08` | Disponibilidad (DoS) | Carga completa de documentos en RAM y escritor único SQLite | Media | Streaming por fragmentos (`aiter_bytes`), límite de tamaño máximo y pool PostgreSQL. |
| `LIM-09` | Fuga post-descarga | Redistribución externa del archivo una vez descargado por el destinatario | Media | Marcas de agua dinámicas por destinatario/fecha o visor controlado según sensibilidad. |
| `LIM-10` | Concurrencia / Fuerza bruta | Actualizaciones perdidas en `otp_attempts` y `access_count` (lectura-modificación-escritura en Python) | Media | `UPDATE ... SET x = x + 1 WHERE ... RETURNING` atómico o bloqueo de fila (`SELECT ... FOR UPDATE` en PostgreSQL). |
| `LIM-11` | Disponibilidad / Auditoría | Inundación de `audit_events` con `ACCESS_DENIED` anónimos en tabla *append-only* | Media | *Rate limiting* por IP en `/api/v1/public/*` y agregación de rechazos repetidos por ventana temporal. |

---

## 2. Detalle Técnico de Defectos Conocidos, Supuestos y Mitigaciones

### `LIM-01`: Suplantación de Dirección IP en Auditoría (`X-Forwarded-For` Spoofing)
- **Comportamiento actual**: `extract_client_ip()` en `src/secureshare/audit.py` toma el primer valor de `X-Forwarded-For` cuando la cabecera viene presente en la solicitud HTTP.
- **Vector de abuso**: si `secureshare-api` recibe tráfico directo de clientes sin un balanceador o API Gateway intermedio que limpie dicha cabecera, un atacante puede enviar `X-Forwarded-For: 192.0.2.55` y falsificar la columna `ip_address` registrada en `audit_events` durante sondas `ACCESS_DENIED` u `OTP_FAILED`.
- **Supuesto en el prototipo**: se asume ejecución en red controlada o detrás de un proxy reverso corporativo.
- **Corrección para producción**: deshabilitar la lectura directa de `X-Forwarded-For` en la aplicación y delegarla a `ProxyHeadersMiddleware` configurado estrictamente con las IPs de los balanceadores internos de ThinkNex.

### `LIM-02`: Exposición de Códigos OTP en la Bandeja Simulada (`ENABLE_DEV_OUTBOX`)
- **Comportamiento actual**: en `.env.example` y `docker-compose.yml` se define `ENABLE_DEV_OUTBOX=true`, habilitando `GET /api/v1/dev/outbox` sin autenticación para que el evaluador inspeccione correos y códigos OTP desde el navegador.
- **Vector de abuso**: en cualquier entorno donde esta bandera esté activa, quien conozca el enlace `/s/{token}` puede solicitar un OTP y leerlo en `/api/v1/dev/outbox`, anulando en la práctica la barrera de posesión de correo electrónico (suplantación del destinatario externo).
- **Mitigación ya incorporada**: en el código (`src/secureshare/config.py`), el valor por defecto seguro es `enable_dev_outbox: bool = False`; solo `.env.example` y `docker-compose.yml` lo activan para la evaluación.
- **Pendiente para producción**: `APP_ENV` se declara en la configuración pero **aún no se utiliza** en el código. Antes de producción debe añadirse una validación de arranque que rechace `ENABLE_DEV_OUTBOX=true` cuando `APP_ENV != development`, y retirarse el router `dev_outbox`.

### `LIM-03`: Riesgos de Suplantación de Correo (*Email Spoofing*) e Interceptación en Tránsito
- **Comportamiento actual**: los correos no salen a Internet sino a `simulated_emails`.
- **Vector de abuso al pasar a correo real**:
  1. Si el dominio remitente carece de políticas **SPF, DKIM y DMARC (`p=reject`)**, terceros podrían enviar correos falsos imitando invitaciones de ThinkNex (*phishing*).
  2. El correo electrónico viaja por saltos SMTP de terceros; si el buzón del destinatario externo está comprometido, el atacante recibe tanto el enlace como el código OTP por el mismo canal.
- **Corrección para producción**: despacho vía proveedor corporativo con DKIM/DMARC estrictos, TLS oportuno/forzado (`MTA-STS`) y, para documentos críticos, entrega del segundo factor por un canal fuera de banda distinto del correo o federación B2B.

### `LIM-04`: Limitaciones de `HTTPBasic`, Falta de MFA y Ausencia de Autorización Fina (RBAC)
- **Comportamiento actual**: los operadores internos se autentican enviando usuario y contraseña en cabecera `Authorization: Basic ...` verificados contra `INTERNAL_USERS`. Además, cualquier operador válido puede listar todos los shares, consultar toda la auditoría y revocar shares creados por otro operador.
- **Vectores de abuso**:
  1. *Interceptación sin TLS*: en local se sirve sobre `http://localhost:8000`; en red abierta sin HTTPS las credenciales viajarían codificadas en Base64 reversible.
  2. *Suplantación por robo de credencial estática*: no existe MFA, expiración de sesión ni bloqueo por intentos fallidos sobre `HTTPBasic`.
  3. *Abuso de privilegios horizontales*: un operador podría revocar enlaces legítimos de otra área comercial sin segregación de funciones.
- **Corrección para producción**: exigir HTTPS/TLS extremo a extremo, reemplazar `require_operator` por validación de JWT/OIDC emitido por el IdP corporativo con MFA obligatorio e introducir RBAC (`operator` restringido a sus propios shares o departamento, `auditor` con permiso de solo lectura en `/api/v1/audit` y `security_admin` con facultad de revocación global).

### `LIM-05`: Abuso del Endpoint `request-otp` (*OTP Flooding* y Erosión del Límite de Intentos)
- **Comportamiento actual**: `POST /api/v1/public/shares/{token}/verify-otp` impone un máximo de 5 intentos fallidos por código OTP (`429 Too Many Requests`), pero `POST /api/v1/public/shares/{token}/request-otp` permite emitir un nuevo OTP de inmediato y reinicia `otp_attempts = 0`.
- **Vectores de abuso**:
  1. *Bombardeo de correos*: un atacante en posesión de un enlace válido puede disparar cientos de solicitudes `request-otp` por minuto contra la casilla del destinatario.
  2. *Fuerza bruta distribuida en ciclos*: aunque cada OTP tiene probabilidad $5 / 10^6 = 0.0005\%$ de acierto antes de invalidarse, no limitar cuántas veces se puede regenerar el OTP durante las 48 horas permite repetir ciclos de 5 intentos indefinidamente.
- **Corrección para producción**:
  1. Imponer un *cooldown* mínimo de 60 segundos entre emisiones de OTP para un mismo `share_id`.
  2. Imponer un tope acumulado por enlace (por ejemplo, máximo 5 emisiones de OTP o 10 fallos totales acumulados en la vida del share, revocando automáticamente el enlace al superarlo).
  3. Aplicar *rate limiting* por dirección IP en el API Gateway.

### `LIM-06`: Reutilización Temporal del `download_grant` (Ventana de 15 Minutos)
- **Comportamiento actual**: mientras que el código OTP sí se destruye al primer uso (`otp_hash = NULL`), el `download_grant` devuelto tras verificar el OTP es un token firmado sin tabla de estado que permanece válido durante 15 minutos (siempre que el share siga activo y no revocado).
- **Vector de abuso**: si el token Bearer se filtra desde la memoria/red del cliente dentro de esa ventana de 15 minutos, puede invocarse `/download` más de una vez sin volver a pedir OTP (quedando igualmente registrada cada descarga en `DOCUMENT_ACCESSED`).
- **Corrección para producción**: persistir el identificador único `jti` del grant y marcarlo como consumido en la primera descarga exitosa, o acotar la vigencia a 60-120 segundos.

### `LIM-07`: Alcance de Inmutabilidad de SQLite frente a Administradores del Host
- **Comportamiento actual**: los triggers `audit_events_no_update` y `audit_events_no_delete` abortan cualquier `UPDATE` o `DELETE` ejecutado por la aplicación.
- **Limitación conocida**: quien posea permisos de superusuario en el sistema operativo o contenedor donde reside `secureshare.db` puede abrir el archivo SQLite directamente, ejecutar `DROP TRIGGER`, modificar registros y recrear el trigger sin dejar rastro fuera del host.
- **Corrección para producción**: base de datos gestionada externa (PostgreSQL) donde la cuenta de la aplicación carezca de permisos DDL y solo posea `INSERT, SELECT` sobre `audit_events`, complementado con replicación inmediata (*log shipping*) hacia un repositorio inmutable externo (SIEM / S3 Object Lock en modo *Compliance*).

### `LIM-08`: Consumo de Memoria en Descargas y Concurrencia de Escritura en SQLite
- **Comportamiento actual**: el servicio no persiste copias del documento (pasarela directa desde el sistema origen), pero **no hay streaming por bloques**: `UpstreamDocumentClient.fetch_document_bytes()` recibe el cuerpo completo del archivo en memoria antes de responder al destinatario, sin límite de tamaño. SQLite, además, serializa las transacciones de escritura en un único archivo local.
- **Vector de abuso**: compartir y descargar de forma concurrente archivos de cientos de megabytes agotaría la memoria RAM del contenedor (*Out-Of-Memory*), y ráfagas altas de escritura generarían contención `SQLITE_BUSY` ni permitirían escalar horizontalmente a múltiples réplicas sin estado.
- **Corrección para producción**: transmisión asíncrona por bloques (`StreamingResponse` con generador `aiter_bytes(chunk_size=65536)`), cota máxima de tamaño permitida y migración de estado a PostgreSQL.

### `LIM-09`: Ausencia de Control sobre Copias Locales Post-Descarga
- **Limitación inherente**: una vez que el destinatario externo autorizado descarga el archivo legítimamente dentro de las 48 horas, el control criptográfico del enlace no impide que reenvíe el archivo descargado por fuera de la plataforma.
- **Mitigación complementaria futura**: estampar marcas de agua dinámicas con el correo del receptor, `share_id` y marca UTC en documentos PDF/imagen para disuadir filtraciones y atribuir el origen en caso de divulgación no autorizada.


### `LIM-10`: Actualizaciones Perdidas en Contadores (`otp_attempts`, `access_count`)
- **Comportamiento actual**: `verify-otp` lee `Share.otp_attempts`, lo incrementa en Python y lo persiste; la descarga hace lo mismo con `access_count` en una sesión distinta a la de autorización. FastAPI ejecuta los endpoints síncronos en un *threadpool*, por lo que hay concurrencia real incluso con un único proceso.
- **Vector de abuso**: un atacante con el enlace puede enviar N verificaciones OTP en paralelo; todas leen `otp_attempts = 0` antes de que alguna confirme, superando el tope de 5 intentos por código y amplificando `LIM-05`. En descargas simultáneas, `access_count` puede quedar por debajo del número real (los eventos `DOCUMENT_ACCESSED` en `audit_events` sí quedan completos, por lo que la auditoría no pierde registros).
- **Corrección para producción**: incremento atómico en base de datos (`UPDATE shares SET otp_attempts = otp_attempts + 1 WHERE id = :id AND otp_attempts < :max RETURNING otp_attempts`) evaluando el resultado antes de comparar el OTP, o bloqueo de fila (`SELECT ... FOR UPDATE`) tras migrar a PostgreSQL.

### `LIM-11`: Inundación de la Auditoría por Rechazos Anónimos
- **Comportamiento actual**: cada token inválido, enlace revocado/expirado o grant ausente genera un evento `ACCESS_DENIED` (o `OTP_FAILED`) confirmado en `audit_events`, sin autenticación previa ni *rate limiting*.
- **Vector de abuso**: un cliente anónimo puede generar millones de filas con tokens aleatorios contra `/api/v1/public/shares/{token}`. Como la tabla es *append-only* por diseño (`LIM-07`), no es posible depurarlas desde la aplicación: crece el archivo SQLite, se degradan las consultas de `/api/v1/audit` y los eventos legítimos quedan enterrados entre el ruido.
- **Corrección para producción**: *rate limiting* por IP en API Gateway/WAF o en la aplicación (p. ej. `slowapi`) para `/api/v1/public/*`, agregación de rechazos repetidos (un evento con contador por IP y ventana de tiempo) y política de retención/archivado en el SIEM externo.
