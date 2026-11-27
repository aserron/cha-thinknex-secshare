# Entregable 3: Modelo de Datos

## 1. Diagrama Entidad-Relación

El modelo relacional en SQLite (`WAL`) está compuesto exclusivamente por las tres tablas necesarias para satisfacer los flujos de compartición controlada, simulación de correo y auditoría inmutable. La identidad de los operadores internos (`created_by`, `revoked_by`, `actor_id`) se referencia por su identificador autenticado sin duplicar una tabla de usuarios corporativos dentro del servicio (ver [ADR-003](adr/ADR-003-autenticacion-operadores-http-basic.md)):

```mermaid
erDiagram
    SHARES ||--o{ AUDIT_EVENTS : "referenciado en"
    SHARES ||--o{ SIMULATED_EMAILS : "emite"

    SHARES {
        string id PK "UUID v4"
        string document_id "ID en sistema origen (ej. DOC-001)"
        string document_title "Título del documento al momento de compartir"
        string document_filename "Nombre de archivo para descarga"
        string document_content_type "Tipo MIME (ej. text/markdown, application/pdf)"
        string document_sha256 "Resumen SHA-256 reportado por sistema origen"
        string created_by "Correo del operador interno autenticado"
        string recipient_email "Correo del destinatario autorizado (externo o interno)"
        string channel "EMAIL | SECURE_LINK"
        string token_hash UK "HMAC-SHA256(pepper, raw_token)"
        string otp_hash "Nullable: HMAC-SHA256(pepper, share_id:otp)"
        datetime otp_expires_at "Nullable: vencimiento UTC del OTP actual"
        int otp_attempts "Intentos fallidos acumulados sobre el OTP actual"
        datetime created_at "Fecha de creación en UTC"
        datetime expires_at "Fecha de expiración en UTC (+48h por defecto)"
        datetime revoked_at "Nullable: fecha de revocación manual en UTC"
        string revoked_by "Nullable: operador interno que ejecutó la revocación"
        int access_count "Cantidad de descargas completadas"
    }

    AUDIT_EVENTS {
        int id PK "Autoincremental"
        datetime occurred_at "Marca temporal UTC ISO-8601 (cuándo)"
        string actor_type "OPERATOR | RECIPIENT | VISITOR"
        string actor_id "Identificador del actor (quién)"
        string action "DOCUMENT_SHARED | SHARE_REVOKED | OTP_SENT | OTP_VERIFIED | OTP_FAILED | DOCUMENT_ACCESSED | ACCESS_DENIED | UPSTREAM_ERROR"
        string document_id "Nullable: ID del documento involucrado"
        string share_id FK "Nullable: UUID del share asociado"
        string channel "Nullable: EMAIL | SECURE_LINK (por qué medio)"
        string recipient_email "Nullable: destinatario objetivo"
        string ip_address "Nullable: IP origen de la solicitud"
        string detail_json "Contexto estructurado sanitizado en JSON"
    }

    SIMULATED_EMAILS {
        int id PK "Autoincremental"
        string share_id FK "UUID del share asociado"
        string recipient_email "Casilla destinataria"
        string kind "SHARE_INVITATION | OTP_CODE"
        string subject "Asunto del correo simulado"
        text body "Cuerpo del mensaje (incluye enlace o código OTP en prototipo)"
        datetime sent_at "Fecha de emisión en UTC"
    }
```

---

## 2. Especificación Detallada de Entidades

### 2.1 Tabla `shares`

Representa una autorización temporal para acceder a un documento específico del sistema origen.

- **Seguridad de credenciales**:
  - `token_hash` almacena `HMAC-SHA256(TOKEN_PEPPER, raw_token)` con restricción `UNIQUE`. El token en claro solo se devuelve en la creación (`201 Created`) y en el cuerpo del correo simulado cuando `channel == EMAIL`.
  - `otp_hash` almacena `HMAC-SHA256(TOKEN_PEPPER, f"{share_id}:{otp_code}")`. Al completarse `UC-06` (`verify-otp`), `otp_hash` y `otp_expires_at` se limpian a `NULL` para impedir la reutilización del mismo código.
- **Ciclo de vida**:
  - Un share es **activo** si y solo si `revoked_at IS NULL` y `expires_at > now_utc()`.
  - Instantáneas de metadatos (`document_title`, `document_filename`, `document_content_type`, `document_sha256`) permiten mostrar el nombre del archivo en `UC-05` sin golpear repetidamente al servicio origen antes de que el destinatario valide su OTP, además de conservar evidencia del hash exacto vigente cuando se autorizó el envío.

### 2.2 Tabla `audit_events`

Constituye la pista de auditoría inmutable que responde **quién**, **cuándo** y **a través de qué medio** se compartió o intentó consumir un documento.

- **Campos clave del requerimiento de negocio**:
  - **Quién (`actor_id` + `actor_type`)**: correo del operador autenticado (`OPERATOR`), correo verificado por OTP (`RECIPIENT`) o visitante no verificado (`VISITOR` con valor `anonymous`).
  - **Cuándo (`occurred_at`)**: marca UTC con precisión de microsegundos serializada en formato ISO-8601 (`Z`).
  - **Por qué medio (`channel`)**: `EMAIL` o `SECURE_LINK`.
- **Justificación de columnas anulables (`NULL`)**:
  - Cuando un visitante intenta abrir un token inexistente (`UC-08`), no existe fila en `shares`, por lo que `share_id`, `document_id`, `channel` y `recipient_email` son `NULL`, guardándose el motivo en `detail_json` (`{"reason": "INVALID_TOKEN"}`).
  - Cuando un operador intenta compartir un `document_id` que no existe en el sistema origen (`UC-09`), aún no existe `share_id` (`NULL`), pero sí quedan registrados `actor_id`, `document_id`, `channel`, `recipient_email` y `action = UPSTREAM_ERROR`.

### 2.3 Tabla `simulated_emails`

Almacena los correos salientes simulados para reemplazar un proveedor SMTP real durante la evaluación técnica (`SUP-06`, `ADR-005`). En un despliegue productivo esta tabla se sustituye o complementa con el identificador de mensaje devuelto por el proveedor de correo corporativo (`provider_message_id`).

### 2.4 Estructura del Catálogo en el Sistema Existente Simulado (`seed_docs/catalog.json`)

El contenedor `mock-upstream-dms` mantiene su propio catálogo independiente en disco (sin compartir base de datos con `secureshare-api`), exponiendo por REST:

- `id`: identificador único (`DOC-001` a `DOC-007`).
- `title`: nombre descriptivo del documento.
- `filename`: nombre de archivo relativo dentro de `seed_docs/`.
- `content_type`: tipo MIME del documento.
- `size_bytes` y `sha256`: calculados al servir metadatos desde el archivo real.

---

## 3. Índices y Protección de Inmutabilidad

### 3.1 Índices Definidos

- `ix_shares_token_hash` (`UNIQUE`): búsqueda en $O(\log n)$ al abrir enlaces públicos (`UC-05` a `UC-07`).
- `ix_shares_document_id` y `ix_shares_created_by`: listado y gestión operativa de shares.
- `ix_audit_events_occurred_at`, `ix_audit_events_actor_id`, `ix_audit_events_document_id`, `ix_audit_events_channel`, `ix_audit_events_action`: aceleran las combinaciones de filtros requeridas en `UC-04`.

### 3.2 Triggers de Inmutabilidad en SQLite

Al inicializar la conexión en `src/secureshare/db.py`, se ejecutan de forma idempotente los siguientes triggers:

```sql
CREATE TRIGGER IF NOT EXISTS audit_events_no_update
BEFORE UPDATE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit_events is append-only');
END;

CREATE TRIGGER IF NOT EXISTS audit_events_no_delete
BEFORE DELETE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit_events is append-only');
END;
```

Cualquier intento de modificar o eliminar una fila existente en `audit_events` (desde SQLAlchemy o SQL directo) es rechazado por el motor SQLite con `IntegrityError` / `OperationalError`.
