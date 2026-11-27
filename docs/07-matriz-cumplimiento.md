# Matriz de Cumplimiento de Requerimientos y Entregables

Este documento verifica de forma individual el cumplimiento de cada sección del enunciado original ([`docs/problem/README.md`](problem/README.md)), las definiciones confirmadas con negocio y la cobertura de código y pruebas automatizadas.

---

## 1. Cumplimiento del Contexto de Negocio (`§1`)

| Premisa del enunciado | Estado | Implementación y evidencia verificable |
| :--- | :--- | :--- |
| Obtener documentos desde un sistema existente de la organización | Cumple | Servicio REST simulado desacoplado [`src/secureshare/upstream_mock/app.py`](../src/secureshare/upstream_mock/app.py) y cliente HTTP [`src/secureshare/upstream_client.py`](../src/secureshare/upstream_client.py) con catálogo inicial `DOC-001` a `DOC-007`. |
| Compartir documentos de manera segura con personas autorizadas | Cumple | Tokens de capacidad de 256 bits almacenados solo como `HMAC-SHA256`, vigencia inicial de 48 horas, revocación inmediata y verificación de destinatario mediante código OTP de 6 dígitos de un solo uso ([`src/secureshare/security.py`](../src/secureshare/security.py), [`src/secureshare/routers/public.py`](../src/secureshare/routers/public.py)). |
| Mantener registro de **quién** realizó la acción | Cumple | Columna `actor_id` + `actor_type` en `audit_events`, extraída desde la credencial `HTTPBasic` autenticada para operadores (`OPERATOR`) o desde el correo verificado por OTP para receptores (`RECIPIENT`). |
| Mantener registro de **cuándo** se realizó | Cumple | Columna `occurred_at` en UTC (`ISO-8601`) generada en el servidor para cada evento de compartición, envío/validación de OTP, descarga, revocación o rechazo. |
| Mantener registro de **a través de qué medio** fue compartido | Cumple | Columna `channel` restringida a los dos canales habilitados (`EMAIL` y `SECURE_LINK`), persistida tanto en `shares` como en `audit_events` y filtrable en `GET /api/v1/audit`. |

---

## 2. Cumplimiento de Instrucciones y Condiciones (`§2`)

| Condición establecida | Estado | Evidencia en el repositorio |
| :--- | :--- | :--- |
| Formular supuestos explícitos y debidamente justificados ante información abierta | Cumple | [`docs/02-analisis.md`](02-analisis.md) (`SUP-01` a `SUP-06`), [`docs/adr/`](adr/README.md) (`ADR-001` a `ADR-005`) y [`docs/08-limitaciones-y-vectores-seguridad.md`](08-limitaciones-y-vectores-seguridad.md). |
| Priorizar una solución proporcional al problema planteado | Cumple | Dos servicios FastAPI ligeros sobre una misma imagen Docker, 3 tablas SQLite sin infraestructura superflua y exclusión explícita de componentes fuera del foco de compartición auditada. |
| No desarrollar un frontend elaborado | Cumple | Un único archivo HTML5 semántico sin frameworks ni toolchain de compilación ([`src/secureshare/static/index.html`](../src/secureshare/static/index.html)). |
| Se aceptan integraciones simuladas | Cumple | API REST origen simulada en contenedor independiente (`mock-upstream-dms`) y despacho de correos simulado en tabla `simulated_emails` con visibilidad controlada por `ENABLE_DEV_OUTBOX`. |
| Utilizar datos ficticios / dominio público | Cumple | Operadores ficticios bajo dominio reservado `.test` (RFC 2606) y catálogo [`seed_docs/`](../seed_docs/catalog.json) con documentos de dominio público y plantillas abiertas. |
| Evitar incluir credenciales o secretos en el código fuente | Cumple | [`src/secureshare/config.py`](../src/secureshare/config.py) exige inyección por entorno para `TOKEN_PEPPER`, `UPSTREAM_API_KEY` e `INTERNAL_USERS` sin valores secretos embebidos en `src/`. |

---

## 3. Cumplimiento de Entregables Esperados (`§3`)

| Entregable | Rubro exigido | Estado | Documento / Recurso exacto |
| :--- | :--- | :--- | :--- |
| **Análisis** | Necesidad de negocio | Cumple | [`docs/02-analisis.md`](02-analisis.md) (§1) y [`docs/01-requerimientos-y-casos-de-uso.md`](01-requerimientos-y-casos-de-uso.md) (§1 y §2). |
| | Preguntas realizadas | Cumple | [`docs/02-analisis.md`](02-analisis.md) (§2: consultas a contraparte y respuestas recibidas). |
| | Supuestos explícitos | Cumple | [`docs/02-analisis.md`](02-analisis.md) (§3: `SUP-01` a `SUP-06`). |
| | Riesgos | Cumple | [`docs/02-analisis.md`](02-analisis.md) (§4: `RSK-01` a `RSK-06`) y [`docs/08-limitaciones-y-vectores-seguridad.md`](08-limitaciones-y-vectores-seguridad.md). |
| | Alcance y prioridades | Cumple | [`docs/02-analisis.md`](02-analisis.md) (§5: priorización MoSCoW). |
| **Diseño** | Arquitectura | Cumple | [`docs/03-diseno.md`](03-diseno.md) (§1: topología de contenedores y almacenamiento). |
| | Componentes y responsabilidades | Cumple | [`docs/03-diseno.md`](03-diseno.md) (§2, §3 y §4: responsabilidad única por módulo y contratos HTTP). |
| | Flujos | Cumple | [`docs/03-diseno.md`](03-diseno.md) (§5: diagramas de secuencia) y [`docs/01-requerimientos-y-casos-de-uso.md`](01-requerimientos-y-casos-de-uso.md) (§3 y §4). |
| | Justificación de las decisiones | Cumple | [`docs/03-diseno.md`](03-diseno.md) (§6) y registros individuales [`docs/adr/ADR-001`](adr/ADR-001-enlaces-capacidad-y-otp.md) a [`ADR-005`](adr/ADR-005-interfaz-minima-y-bandeja-correo-simulada.md). |
| **Modelo de datos** | Entidades, relaciones y datos necesarios | Cumple | [`docs/04-modelo-datos.md`](04-modelo-datos.md) (diagrama ER, tablas `shares`, `audit_events` y `simulated_emails`, nulabilidad, índices y triggers `append-only`). |
| **Prototipo** | Código ejecutable de un flujo relevante | Cumple | [`src/secureshare/`](../src/secureshare/), [`scripts/demo.py`](../scripts/demo.py) y suite [`tests/test_secureshare.py`](../tests/test_secureshare.py). |
| | Selección y justificación del flujo | Cumple | [`docs/05-documentacion-operativa.md`](05-documentacion-operativa.md) (§0: justificación del corte vertical implementado). |
| **Documentación** | Instrucciones de ejecución | Cumple | [`README.md`](../README.md), [`docs/05-documentacion-operativa.md`](05-documentacion-operativa.md) (§1 a §4), [`docs/06-manual-usuario-pruebas-manuales.md`](06-manual-usuario-pruebas-manuales.md) y [`docs/09-notas-entorno-win11-y-binarios.md`](09-notas-entorno-win11-y-binarios.md). |
| | Decisiones tomadas | Cumple | [`docs/05-documentacion-operativa.md`](05-documentacion-operativa.md) (§5) y [`docs/adr/README.md`](adr/README.md). |
| | Limitaciones y funcionalidades pendientes | Cumple | [`docs/05-documentacion-operativa.md`](05-documentacion-operativa.md) (§6) y análisis profundo en [`docs/08-limitaciones-y-vectores-seguridad.md`](08-limitaciones-y-vectores-seguridad.md). |

---

## 4. Cumplimiento de Formato de Entrega (`§4`)

| Criterio de entrega | Estado | Evidencia |
| :--- | :--- | :--- |
| Explicación clara de cómo acceder, navegar y consumir los entregables de forma autónoma | Cumple | Tabla de navegación principal en [`README.md`](../README.md) con acceso directo a cada entregable, guía de inicio en 60 segundos y manual paso a paso ([`docs/06-manual-usuario-pruebas-manuales.md`](06-manual-usuario-pruebas-manuales.md)). |
| Disponibilidad mediante repositorio accesible | Cumple | Repositorio público con historial de commits atómicos por funcionalidad y licencia MIT ([`LICENSE`](../LICENSE)). |

---

## 5. Matriz de Trazabilidad Funcional (`UC-01` a `UC-14` -> Código -> Pruebas)

| Caso de Uso | Resumen | Implementación principal | Prueba automatizada en [`tests/test_secureshare.py`](../tests/test_secureshare.py) |
| :--- | :--- | :--- | :--- |
| `UC-01` | Consultar catálogo o `document_id` en origen | `routers/internal.py` (`list_upstream_documents`, `get_upstream_document`) | `test_uc01_list_and_get_upstream_documents_and_require_auth` |
| `UC-02` | Compartir por `EMAIL` o `SECURE_LINK` (48h) | `routers/internal.py` (`create_share`) | `test_uc02_share_via_email_and_secure_link_for_external_and_internal_recipients` |
| `UC-03` | Revocar un share activo anticipadamente | `routers/internal.py` (`revoke_share`) | `test_uc03_revocation_blocks_link_and_existing_download_grant` |
| `UC-04` | Consultar historial de auditoría con filtros | `routers/internal.py` (`query_audit_events`) | `test_uc04_audit_filtering` |
| `UC-05` | Validar enlace público y solicitar OTP | `routers/public.py` (`inspect_public_share`, `request_share_otp`) | `test_uc05_uc06_uc07_single_use_otp_and_authorized_download` |
| `UC-06` | Verificar OTP de uso único y emitir grant | `routers/public.py` (`verify_share_otp`) | `test_uc05_uc06_uc07_single_use_otp_and_authorized_download` |
| `UC-07` | Descargar documento autorizado vía pasarela al sistema origen (sin copia persistente; en memoria, ver `LIM-08`) | `routers/public.py` (`download_shared_document`) | `test_uc05_uc06_uc07_single_use_otp_and_authorized_download` |
| `UC-08` | Bloquear y auditar rechazos/intentos fallidos | `routers/public.py` + `audit.py` | `test_uc08_audit_invalid_token_expired_share_bad_grant_and_otp_lockout` |
| `UC-09` | Manejar `404` o caída del sistema origen | `upstream_client.py` + `routers/internal.py` + `routers/public.py` | `test_uc09_missing_document_and_upstream_outage_are_sanitized_and_audited` |
| `UC-10`..`14` | Flujos en interfaz mínima y *Mock Email* | `main.py` + `routers/dev_outbox.py` + `static/index.html` | `test_uc10_to_uc14_ui_routes_and_dev_outbox_flag` |
| Inmutabilidad | Impedir `UPDATE` y `DELETE` en auditoría | `db.py` (`AUDIT_IMMUTABILITY_TRIGGERS`) | `test_audit_events_sqlite_immutability_triggers` |
