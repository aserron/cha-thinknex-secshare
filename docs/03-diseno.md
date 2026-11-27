# Entregable 2: Diseño de Arquitectura y Componentes

## 1. Visión General de la Arquitectura

La solución implementa una arquitectura de dos servicios HTTP contenerizados a partir de una misma imagen base (`Dockerfile`), comunicados por red interna en Docker Compose:

1. **`secureshare-api` (puerto `8000`)**: servicio principal responsable de autenticar operadores internos, emitir enlaces seguros con expiración de 48 horas por los medios `EMAIL` o `SECURE_LINK`, verificar a los destinatarios mediante códigos OTP de un solo uso, retransmitir documentos autorizados, registrar la auditoría inmutable en SQLite (`WAL`) y servir la interfaz HTML mínima de evaluación.
2. **`mock-upstream-dms` (puerto interno `8001`)**: servicio independiente que simula el sistema documental existente de ThinkNex mediante una API REST consultable por `document_id`, precargada con siete documentos iniciales de dominio público y libre distribución (`DOC-001` a `DOC-007`).

```mermaid
flowchart LR
    subgraph ExternalZone["Clientes y Evaluador"]
        Op["Operador Interno\n(HTTPBasic: / y /api/v1/*)"]
        Rec["Destinatario Externo o Interno\n(Enlace + OTP: /s/{token})"]
    end

    subgraph ComposeNet["Red Interna Docker Compose"]
        subgraph APIBox["secureshare-api (:8000)"]
            Auth["Autenticación HTTPBasic\n+ Seguridad HMAC/OTP"]
            Routers["Routers Internos, Públicos\ny Bandeja Mock Email"]
            AuditSvc["Servicio de Auditoría\n(Confirmación explícita)"]
            MailSvc["Servicio de Correo Simulado"]
            UpClient["Cliente HTTP Asíncrono\n(httpx)"]
        end

        subgraph DMSBox["mock-upstream-dms (:8001)"]
            DMSApi["API REST Documental\n(X-Upstream-Api-Key)"]
        end
    end

    DB[("SQLite (WAL)\nshares | simulated_emails\naudit_events (Triggers)")]
    Seed[("seed_docs/\nDOC-001..DOC-007")]

    Op --> Auth
    Rec --> Routers
    Auth --> Routers
    Routers --> AuditSvc
    Routers --> MailSvc
    Routers --> UpClient
    AuditSvc --> DB
    MailSvc --> DB
    Routers --> DB
    UpClient -->|"HTTP GET /documents/{id}"| DMSApi
    DMSApi --> Seed
```

---

## 2. Responsabilidades por Módulo (`src/secureshare/`)

| Módulo | Responsabilidad única |
| :--- | :--- |
| `config.py` | Carga y valida variables de entorno mediante `pydantic-settings` sin secretos por defecto en código. |
| `db.py` | Inicializa el motor SQLite (`PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`), crea tablas e instala los triggers que impiden `UPDATE` y `DELETE` en `audit_events`. |
| `models.py` | Define las entidades persistentes (`Share`, `AuditEvent`, `SimulatedEmail`) e índices de consulta. |
| `schemas.py` | Define contratos de entrada y salida Pydantic v2, validaciones de correo, canales permitidos (`EMAIL`, `SECURE_LINK`) y filtros de auditoría. |
| `security.py` | Implementa verificación `HTTPBasic` en tiempo constante, generación de tokens de 256 bits, códigos OTP de 6 dígitos, cálculo `HMAC-SHA256` con `TOKEN_PEPPER`, enmascaramiento de correos y firma/validación de `download_grant` temporales. |
| `audit.py` | Registra eventos en `audit_events` asegurando `commit` inmediato incluso antes de retornar excepciones HTTP en rechazos (`UC-08`, `UC-09`). |
| `email_service.py` | Genera y persiste correos simulados (`SHARE_INVITATION` y `OTP_CODE`) para su inspección autónoma cuando `ENABLE_DEV_OUTBOX=true`. |
| `upstream_client.py` | Consume `mock-upstream-dms` con timeouts acotados, traduciendo respuestas `404` y fallos de red/5xx en excepciones tipadas sin filtrar detalles internos. |
| `routers/internal.py` | Expone operaciones autenticadas para operadores: consulta documental, creación de shares, listado, revocación y consulta filtrada de auditoría (`UC-01` a `UC-04`). |
| `routers/public.py` | Expone el ciclo público del destinatario: estado del enlace, solicitud de OTP, verificación de OTP y descarga vía pasarela al sistema origen, sin copia persistente (`UC-05` a `UC-08`). |
| `routers/dev_outbox.py` | Expone `GET /api/v1/dev/outbox` únicamente si `ENABLE_DEV_OUTBOX=true` (`UC-12`). |
| `static/index.html` | Interfaz HTML5 semántica sin dependencias externas para ejecutar en navegador los flujos de operador, *Mock Email* y destinatario (`UC-10` a `UC-14`). |
| `upstream_mock/app.py` | Simulación desacoplada de la API REST del sistema existente protegida con `X-Upstream-Api-Key`. |

---

## 3. Contrato REST Simulado del Sistema Existente (`mock-upstream-dms`)

Ante la ausencia de un contrato cerrado en el sistema origen actual, se establece el siguiente contrato HTTP REST mínimo autenticado con la cabecera `X-Upstream-Api-Key`:

| Método y Ruta | Descripción | Respuestas |
| :--- | :--- | :--- |
| `GET /health` | Sonda de salud para orquestación de contenedores. | `200 OK {"status": "ok"}` |
| `GET /documents` | Lista los metadatos de los documentos disponibles en el catálogo inicial. | `200 OK`, `401 Unauthorized` |
| `GET /documents/{document_id}` | Obtiene metadatos verificados de un documento (`id`, `title`, `filename`, `content_type`, `size_bytes`, `sha256`). | `200 OK`, `401 Unauthorized`, `404 Not Found` |
| `GET /documents/{document_id}/content` | Transmite el archivo binario con su cabecera `Content-Type` original. | `200 OK (stream)`, `401 Unauthorized`, `404 Not Found` |

---

## 4. Superficie de API y Trazabilidad de Casos de Uso (`secureshare-api`)

| Endpoint | Autenticación | Casos de Uso | Evento(s) de Auditoría |
| :--- | :--- | :--- | :--- |
| `GET /` | Pública (carga UI) | `UC-10`, `UC-11`, `UC-12` | Ninguno |
| `GET /s/{token}` | Pública (carga UI receptor) | `UC-05`, `UC-13`, `UC-14` | Ninguno (la validación ocurre al invocar la API pública) |
| `GET /api/v1/health` | Pública | Monitoreo Docker | Ninguno |
| `GET /api/v1/documents` | `HTTPBasic` | `UC-01`, `UC-09`, `UC-10` | `UPSTREAM_ERROR` si falla el sistema origen |
| `GET /api/v1/documents/{document_id}` | `HTTPBasic` | `UC-01`, `UC-09`, `UC-10` | `UPSTREAM_ERROR` si no existe (`404`) o falla origen |
| `POST /api/v1/shares` | `HTTPBasic` | `UC-02`, `UC-09`, `UC-11` | `DOCUMENT_SHARED` o `UPSTREAM_ERROR` |
| `GET /api/v1/shares` | `HTTPBasic` | `UC-11` | Ninguno |
| `POST /api/v1/shares/{share_id}/revoke` | `HTTPBasic` | `UC-03`, `UC-11` | `SHARE_REVOKED` |
| `GET /api/v1/audit` | `HTTPBasic` | `UC-04`, `UC-11` | Ninguno |
| `GET /api/v1/dev/outbox` | Flag `ENABLE_DEV_OUTBOX` | `UC-12` | Ninguno (`404` si la bandera está desactivada) |
| `GET /api/v1/public/shares/{token}` | Token de capacidad | `UC-05`, `UC-08`, `UC-13` | `ACCESS_DENIED` si es inválido, vencido o revocado |
| `POST /api/v1/public/shares/{token}/request-otp` | Token de capacidad | `UC-05`, `UC-08`, `UC-13` | `OTP_SENT` o `ACCESS_DENIED` |
| `POST /api/v1/public/shares/{token}/verify-otp` | Token + OTP | `UC-06`, `UC-08`, `UC-13` | `OTP_VERIFIED`, `OTP_FAILED` o `ACCESS_DENIED` |
| `GET /api/v1/public/shares/{token}/download` | Token + Bearer Grant | `UC-07`, `UC-08`, `UC-09`, `UC-14` | `DOCUMENT_ACCESSED`, `ACCESS_DENIED` o `UPSTREAM_ERROR` |

---

## 5. Flujos de Secuencia Detallados

### 5.1 Creación de Share (`EMAIL` o `SECURE_LINK`) y Consulta Documental

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operador Interno
    participant API as secureshare-api
    participant DMS as mock-upstream-dms
    participant DB as SQLite

    Op->>API: GET /api/v1/documents/DOC-001 (HTTPBasic)
    API->>DMS: GET /documents/DOC-001 (X-Upstream-Api-Key)
    DMS-->>API: 200 OK {id, filename, content_type, sha256}
    API-->>Op: 200 OK metadatos

    Op->>API: POST /api/v1/shares {document_id, recipient_email, channel}
    API->>DMS: GET /documents/{document_id}
    alt Documento inexistente o fallo de red (UC-09)
        DMS-->>API: 404 / Error de conexión
        API->>DB: INSERT audit_events (UPSTREAM_ERROR) + COMMIT
        API-->>Op: 404 Not Found / 502 Bad Gateway (mensaje sanitizado)
    else Documento válido (UC-02)
        DMS-->>API: 200 OK {filename, content_type, sha256}
        API->>DB: INSERT shares (token_hash=HMAC(token), expires_at=+48h)
        opt channel == EMAIL
            API->>DB: INSERT simulated_emails (SHARE_INVITATION con URL /s/{token})
        end
        API->>DB: INSERT audit_events (DOCUMENT_SHARED: actor=Op, when=UTC, channel) + COMMIT
        API-->>Op: 201 Created {share_id, share_url, channel, expires_at}
    end
```

### 5.2 Verificación OTP de Uso Único, Descarga y Revocación

```mermaid
sequenceDiagram
    autonumber
    actor Rec as Destinatario Autorizado
    participant API as secureshare-api
    participant DB as SQLite
    participant DMS as mock-upstream-dms

    Rec->>API: POST /api/v1/public/shares/{token}/request-otp
    API->>DB: Valida token_hash activo (<48h y revoked_at IS NULL)
    API->>DB: Guarda otp_hash (TTL 10m, attempts=0) + correo OTP_CODE + audit OTP_SENT
    API-->>Rec: 200 OK {masked_recipient, otp_expires_in_seconds}

    Rec->>API: POST /api/v1/public/shares/{token}/verify-otp {otp_code}
    alt Código incorrecto o intentos agotados (UC-08)
        API->>DB: Incrementa otp_attempts + INSERT audit_events (OTP_FAILED) + COMMIT
        API-->>Rec: 401 Unauthorized / 429 Too Many Requests
    else Código válido (UC-06)
        API->>DB: Limpia otp_hash=NULL (uso único) + INSERT audit_events (OTP_VERIFIED) + COMMIT
        API-->>Rec: 200 OK {download_grant, expires_in_seconds: 900}
    end

    Rec->>API: GET /api/v1/public/shares/{token}/download (Authorization: Bearer download_grant)
    API->>DB: Revalida share vigente (<48h y no revocado) y firma de download_grant
    API->>DMS: GET /documents/{document_id}/content
    DMS-->>API: 200 OK bytes del archivo
    API->>DB: Incrementa access_count + INSERT audit_events (DOCUMENT_ACCESSED) + COMMIT
    API-->>Rec: 200 OK archivo descargado
```

---

## 6. Justificación de Decisiones Clave

El detalle exhaustivo de alternativas evaluadas y compromisos asumidos se encuentra en [docs/adr/README.md](adr/README.md):

1. **Control real post-envío ([ADR-001](adr/ADR-001-enlaces-capacidad-y-otp.md))**: usar enlaces con hash `HMAC-SHA256` y OTP permite revocar y expirar documentos incluso cuando se comparten por correo electrónico.
2. **Cero duplicación de archivos ([ADR-002](adr/ADR-002-integracion-sistema-documental-dos-contenedores.md))**: transmitir el archivo desde la API REST existente evita crear un segundo repositorio de documentos sensibles.
3. **Atribución sin sobreingeniería ([ADR-003](adr/ADR-003-autenticacion-operadores-http-basic.md))**: `HTTPBasic` desde entorno garantiza autoría real en la auditoría sin construir un servidor OAuth2 artificial.
4. **Inmutabilidad proporcional ([ADR-004](adr/ADR-004-auditoria-inmutable-append-only.md))**: triggers SQLite impiden ediciones o borrados en `audit_events` con complejidad mínima.
5. **Evaluación autónoma segura ([ADR-005](adr/ADR-005-interfaz-minima-y-bandeja-correo-simulada.md))**: interfaz HTML directa y *Mock Email* aislado mediante variable de configuración.
