# Desglose de Requerimientos y Casos de Uso

Este documento descompone el enunciado original ([docs/problem/README.md](problem/README.md)) y las aclaraciones entregadas por la contraparte de ThinkNex en requerimientos explícitos, requerimientos implícitos estrictamente necesarios y casos de uso verificables (`UC-01` a `UC-14`).

Criterio rector de diseño: cada componente implementado responde de forma directa a un requerimiento explícito o a un control de seguridad implícito indispensable para compartir documentos y auditar la operación. Cualquier funcionalidad ajena a este alcance fue descartada para evitar complejidad innecesaria.

---

## 1. Desglose de la Premisa: Requerimientos Explícitos

| ID | Fuente | Premisa / Confirmación textual | Requerimiento técnico verificable |
| :--- | :--- | :--- | :--- |
| `REQ-EXP-01` | Enunciado §1 + Contraparte #3 | "cuenta con un sistema que permite obtener documentos" / "sistema existente con API rest por identificador de documento (no existe el contrato, por lo que se puede simular el que sea)" | Integrar por HTTP REST un servicio documental simulado que permita consultar metadatos y obtener el contenido binario mediante `document_id`. |
| `REQ-EXP-02` | Contraparte (consulta inicial) | "¿agrego algunos documentos de libre distribución para el estado inicial? -> si, esta bien" | Incluir un catálogo semilla de documentos de dominio público y prueba (`DOC-001` a `DOC-007`, en formatos `.txt`, `.md`, `.csv` y `.json`) listos para compartir sin carga previa manual. |
| `REQ-EXP-03` | Enunciado §1 + Contraparte #1 | "deben ser compartidos con otras personas... de manera segura" / "1- con externos autorizados" | Permitir compartir documentos hacia destinatarios autorizados identificados por correo electrónico (principalmente terceros externos sin cuenta corporativa, admitiendo también destinatarios internos). |
| `REQ-EXP-04` | Contraparte #2 | "2- correo electronico o link seguro" | Soportar exactamente dos medios de compartición: `EMAIL` (envío de notificación por correo con enlace controlado) y `SECURE_LINK` (entrega directa del enlace seguro al operador para distribución controlada). |
| `REQ-EXP-05` | Contraparte #3 | "3- 48 horas inicialmente" | Asignar por defecto una vigencia de 48 horas (`expires_at = created_at + 48h`) a todo recurso compartido y rechazar cualquier intento de acceso vencido ese plazo. |
| `REQ-EXP-06` | Enunciado §1 + Contraparte #4 | "manteniendo un registro de quién realizó la acción, cuándo se realizó y a través de qué medio fue compartido el documento" | Persistir en una tabla de auditoría el identificador autenticado del actor (`actor_id`), la marca temporal UTC (`occurred_at`) y el canal utilizado (`EMAIL` o `SECURE_LINK`), junto con el documento y destinatario. |
| `REQ-EXP-07` | Enunciado §2 | "priorizar una solución proporcional al problema planteado. No es necesario implementar la totalidad de la solución ni desarrollar un frontend elaborado." | Limitar la arquitectura a los servicios esenciales (API REST, mock del sistema origen, persistencia SQLite y una interfaz HTML mínima de prueba sin frameworks frontend). |
| `REQ-EXP-08` | Enunciado §2 | "Se aceptan integraciones simuladas. Deberás utilizar datos ficticios y evitar incluir credenciales o secretos en el código fuente." | Simular el sistema documental origen y el despacho de correos; cargar toda credencial o clave criptográfica desde variables de entorno sin valores secretos embebidos en el código Python. |
| `REQ-EXP-09` | Enunciado §3 y §4 | Entregables: Análisis, Diseño, Modelo de datos, Prototipo y Documentación navegables de forma autónoma. | Estructurar la documentación técnica en español con instrucciones reproducibles en un comando (`docker compose up --build`) y guía de recorrido autónomo. |

---

## 2. Requerimientos Implícitos Justificados

Cada requerimiento implícito nace de una consecuencia técnica directa de los requerimientos explícitos anteriores:

| ID | Derivado de | Requerimiento implícito | Riesgo si se omite |
| :--- | :--- | :--- | :--- |
| `REQ-IMP-01` | `REQ-EXP-03`, `REQ-EXP-04`, `REQ-EXP-05` | **Entrega por enlace de capacidad en ambos canales (nunca archivo adjunto crudo por correo)**: incluso cuando el medio elegido es `EMAIL`, el correo entrega un enlace temporal y no el binario adjunto. | Un archivo adjunto enviado por SMTP sale del perímetro de control: no puede expirar a las 48 horas, no puede revocarse y no permite auditar cuándo ni quién lo descargó. |
| `REQ-IMP-02` | `REQ-EXP-03` ("externos autorizados") | **Almacenamiento exclusivo de hash del token (`HMAC-SHA256`) y verificación OTP por correo**: el token del enlace no se guarda en texto plano en base de datos, y antes de descargar se valida un código OTP de 6 dígitos de un solo uso enviado a `recipient_email`. | Si solo existiera una URL pública sin OTP, cualquier reenvío accidental del link daría acceso a terceros no autorizados; si el token se guardara en claro, una lectura de base de datos expondría todos los enlaces activos. |
| `REQ-IMP-03` | `REQ-EXP-03`, `REQ-EXP-05` | **Revocación anticipada (`revoked_at`)**: el operador interno puede invalidar un share antes de cumplirse las 48 horas. | Si el operador detecta un error de destinatario o cambio contractual al minuto 5, no tendría forma de cortar el acceso durante las 47 horas restantes. |
| `REQ-IMP-04` | `REQ-EXP-06` ("quién realizó la acción") | **Atribución autenticada del operador interno**: la identidad `actor_id` debe obtenerse desde credenciales verificadas en el servidor (`HTTPBasic` parametrizado por entorno) y nunca desde un campo libre enviado en el JSON del request. | Si el cliente enviara `created_by` como texto libre sin autenticación, cualquier usuario podría suplantar a otro empleado en el registro de auditoría. |
| `REQ-IMP-05` | `REQ-EXP-06` | **Inmutabilidad del registro de auditoría (*append-only*) y auditoría de accesos/rechazos**: proteger `audit_events` contra `UPDATE` y `DELETE` mediante triggers en base de datos, registrando tanto la compartición como descargas exitosas, revocaciones e intentos denegados. | Un log de auditoría editable carece de valor probatorio, y registrar solo la creación sin registrar descargas ni intentos fallidos impide detectar abusos sobre enlaces compartidos. |
| `REQ-IMP-06` | `REQ-EXP-01` | **Manejo seguro de fallos del sistema origen**: ante un `document_id` inexistente (`404`) o caída/timeout del servicio origen (`502`/`504`), cancelar la operación, auditar el fallo y devolver un error sanitizado sin filtrar rutas internas ni credenciales. | Exponer trazas o URLs internas facilita reconocimiento de red; no auditar fallos dificulta diagnosticar incidentes de integración. |
| `REQ-IMP-07` | `REQ-EXP-08`, `REQ-EXP-09` | **Bandeja de correo simulada (*Mock Email Outbox*) aislada para evaluación**: exponer en modo desarrollo (`ENABLE_DEV_OUTBOX=true`) los correos simulados emitidos para que el evaluador lea las invitaciones y códigos OTP sin configurar servidores SMTP externos. | Sin visibilidad de los correos simulados, el evaluador no podría completar de forma autónoma el flujo de verificación OTP del destinatario. |

---

## 3. Catálogo de Casos de Uso (`UC-01` a `UC-14`)

### 3.1 Operador Interno (quien consulta, comparte, revoca y audita)

- **`UC-01`: Consultar documentos disponibles desde el sistema existente**
  El operador interno autenticado solicita el catálogo completo (`GET /api/v1/documents`) o consulta un documento puntual por `document_id` (`GET /api/v1/documents/{document_id}`) a través de la API REST del sistema existente para verificar su existencia, nombre de archivo, tipo MIME y hash `SHA-256` antes de compartirlo.
- **`UC-02`: Compartir documento con usuario autorizado (`EMAIL` o `SECURE_LINK`)**
  El operador selecciona un `document_id`, indica el `recipient_email` del destinatario autorizado (externo o interno) y elige el medio (`EMAIL` o `SECURE_LINK`). El sistema valida el documento en el origen, crea el share con vencimiento por defecto de 48 horas, almacena únicamente `HMAC-SHA256(token)`, despacha el correo simulado cuando el canal es `EMAIL` y registra `DOCUMENT_SHARED` en auditoría indicando quién lo compartió, cuándo y por qué medio.
- **`UC-03`: Revocar un share activo**
  Si el documento ya no debe estar disponible antes de cumplirse las 48 horas, el operador revoca el share (`POST /api/v1/shares/{share_id}/revoke`). El sistema registra `revoked_at`, bloquea de inmediato cualquier solicitud de OTP o descarga posterior (incluso si el destinatario ya había obtenido un pase temporal minutos antes) y persiste `SHARE_REVOKED` en auditoría.
- **`UC-04`: Consultar el historial de auditoría**
  El operador o responsable de control consulta `GET /api/v1/audit` filtrando por `document_id`, `actor_id`, `channel` (`EMAIL` o `SECURE_LINK`), `action` o rango de fechas (`from_date`, `to_date`) para verificar quién compartió o accedió a cada documento, cuándo y por qué medio.

### 3.2 Destinatario Autorizado / Visitante del Enlace (quien abre, verifica y descarga)

- **`UC-05`: Inspeccionar el enlace compartido y solicitar verificación OTP**
  Al abrir el enlace `/s/{token}` (o consultar `GET /api/v1/public/shares/{token}`), el sistema valida la existencia del hash del token, la vigencia dentro de las 48 horas y la ausencia de revocación. Si es válido, informa los metadatos básicos con el correo destinatario enmascarado y permite solicitar un código OTP de 6 dígitos de corta duración (`10 min`) enviado a `recipient_email`, registrando `OTP_SENT`.
- **`UC-06`: Verificar identidad del destinatario mediante OTP**
  El destinatario envía el código OTP recibido (`POST /api/v1/public/shares/{token}/verify-otp`). El sistema comprueba en tiempo constante el hash del OTP, su vigencia y que no se haya superado el límite de 5 intentos fallidos; invalida el OTP para garantizar un único uso, emite un `download_grant` temporal firmado (`15 min`) asociado al `share_id` y registra `OTP_VERIFIED`.
- **`UC-07`: Descargar el documento autorizado**
  Con el `download_grant` vigente y revalidando en ese instante que el share sigue activo (dentro de las 48 horas y sin revocar), el sistema solicita el binario a la API REST del sistema existente, transmite el archivo al destinatario, incrementa `access_count` y registra `DOCUMENT_ACCESSED` en auditoría.

### 3.3 Casos de Excepción y Seguridad (auditoría de rechazos y fallos)

- **`UC-08`: Bloquear y auditar acceso inválido, expirado, revocado o con OTP fallido**
  Si el token no existe, superó las 48 horas, fue revocado, el `download_grant` es inválido o falla la validación de OTP (código erróneo, vencido o exceso de intentos), el sistema confirma primero en base de datos el evento `ACCESS_DENIED` u `OTP_FAILED` y luego responde con el código HTTP correspondiente (`401`, `403`, `404`, `410` o `429`).
- **`UC-09`: Manejar documento inexistente o fallo del sistema origen**
  Si el `document_id` no existe en la API REST del sistema existente (`404`) o el servicio origen falla o excede el tiempo de espera (`502`/`504`), el sistema cancela la creación del share o la descarga, registra `UPSTREAM_ERROR` en `audit_events` y responde con un mensaje controlado sin exponer URLs internas, credenciales ni trazas de ejecución.

### 3.4 Interfaz Mínima de Usuario (`/` y `/s/{token}`)

- **`UC-10`: Autenticar operador y listar documentos desde la interfaz mínima (`/`)**
  El operador selecciona o ingresa sus credenciales de prueba en la vista principal, carga el catálogo de documentos disponibles del sistema existente (`DOC-001` a `DOC-003`) y puede consultar el detalle de un `document_id` puntual antes de compartirlo.
- **`UC-11`: Compartir hacia usuarios internos o externos, revocar y filtrar auditoría desde la interfaz (`/`)**
  El operador elige un documento, escribe el correo del destinatario (externo como `contacto@cliente.cl` o interno como `carlos.silva@thinknex.test`), selecciona el canal (`EMAIL` o `SECURE_LINK`) y genera el enlace de 48 horas. En la misma pantalla visualiza los shares creados con botón de revocación inmediata y consulta la tabla de auditoría con filtros por documento, actor, canal y acción.
- **`UC-12`: Inspeccionar la bandeja de correo simulada (*Mock Email*)**
  Tanto en la vista de operador (`/`) como en la vista del enlace compartido (`/s/{token}`), el panel de *Mock Email* muestra los mensajes simulados enviados (`SHARE_INVITATION` con el link seguro y `OTP_CODE` con el código de 6 dígitos), permitiendo probar el ciclo completo sin infraestructura de correo externa.
- **`UC-13`: Solicitar y enviar el código OTP desde la vista del destinatario (`/s/{token}`)**
  Al abrir el enlace compartido en el navegador, el destinatario revisa el estado del documento y su fecha de expiración, pulsa el botón para enviar el código OTP a su correo, lee el código de 6 dígitos en el panel *Mock Email* y lo envía en el formulario de verificación.
- **`UC-14`: Descargar el documento desde la interfaz tras validar el OTP (`/s/{token}`)**
  Una vez verificado el código OTP, la interfaz habilita el botón de descarga, ejecuta la petición autenticada con el `download_grant` temporal, descarga el archivo al navegador y deja registrado el evento `DOCUMENT_ACCESSED` en el historial de auditoría.

---

## 4. Flujos Principales del Sistema

### 4.1 Flujo Operativo y de Descarga Autorizada (`UC-01` a `UC-07`, `UC-10` a `UC-14`)

```mermaid
flowchart TD
    A["Operador autenticado en / (UC-10)"] --> B["Consulta catálogo o document_id en sistema origen (UC-01)"]
    B --> C["Crea share indicando recipient_email y canal EMAIL o SECURE_LINK (UC-02 / UC-11)"]
    C --> D["Guarda HMAC-SHA256(token), vigencia 48h y audita DOCUMENT_SHARED"]
    D --> E{"Canal elegido"}
    E -->|"EMAIL"| F["Registra correo simulado de invitación con enlace /s/{token} (UC-12)"]
    E -->|"SECURE_LINK"| G["Devuelve enlace /s/{token} directo al operador"]
    F --> H["Destinatario abre /s/{token} (UC-05 / UC-13)"]
    G --> H
    H --> I["Solicita OTP -> envía código de 6 dígitos al Mock Email y audita OTP_SENT (UC-05 / UC-12)"]
    I --> J["Ingresa OTP -> invalida OTP (uso único), emite download_grant y audita OTP_VERIFIED (UC-06 / UC-13)"]
    J --> K["Descarga archivo desde API origen y audita DOCUMENT_ACCESSED (UC-07 / UC-14)"]
```

### 4.2 Flujo de Excepciones, Revocación y Seguridad (`UC-03`, `UC-08`, `UC-09`)

```mermaid
flowchart TD
    R1["Intento de crear share o descargar archivo"] --> R2{"¿Sistema origen responde y documento existe?"}
    R2 -->|"No (404 / Timeout / 5xx)"| R3["Confirma UPSTREAM_ERROR en audit_events y retorna error sanitizado (UC-09)"]
    R2 -->|"Sí"| R4["Continúa operación"]

    V1["Visitante accede a /api/v1/public/shares/{token}/*"] --> V2{"¿Token existe, < 48h y sin revocar (UC-03)?"}
    V2 -->|"No"| V3["Confirma ACCESS_DENIED en audit_events y retorna 404 / 410 (UC-08)"]
    V2 -->|"Sí"| V4{"¿OTP o download_grant válido y dentro de intentos?"}
    V4 -->|"No"| V5["Confirma OTP_FAILED o ACCESS_DENIED en audit_events y retorna 401 / 403 / 429 (UC-08)"]
    V4 -->|"Sí"| V6["Autoriza paso siguiente"]
```
