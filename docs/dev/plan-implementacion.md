# Plan de Implementación de Ingeniería

Este documento registra la hoja de ruta técnica seguida para construir la solución de compartición segura y auditada de documentos para ThinkNex, priorizando proporcionalidad estricta, trazabilidad de requerimientos y commits atómicos por funcionalidad.

---

## 1. Principios de Ejecución

1. **Trazabilidad 1 a 1**: ningún módulo, tabla o endpoint se implementa sin estar respaldado por un requerimiento explícito (`REQ-EXP-*`), un requerimiento implícito justificado (`REQ-IMP-*`) o un caso de uso (`UC-01` a `UC-14`).
2. **Cero secretos en código fuente**: todas las claves (`TOKEN_PEPPER`, `UPSTREAM_API_KEY`, `INTERNAL_USERS`) se inyectan por variables de entorno; `src/` no contiene credenciales por defecto.
3. **Separación real de servicios con mínima infraestructura**: un único `Dockerfile` ejecuta dos contenedores en `docker-compose.yml` (`mock-upstream-dms` y `secureshare-api`).
4. **Hitos verificables en Git**: commits agrupados por funcionalidad con mensajes descriptivos en inglés; toda la documentación funcional, operativa y de interfaz en español.

---

## 2. Etapas e Hitos de Construcción

### Etapa 0: Infraestructura Base y Repositorio
- **Objetivo**: preparar control de versiones, licencia MIT, normalización de saltos de línea Windows/Linux (`LF`/`CRLF`), exclusión de archivos locales y secretos, empaquetado con `uv` y orquestación Docker.
- **Archivos**: `LICENSE`, `.gitignore`, `.dockerignore`, `.gitattributes`, `.env.example`, `pyproject.toml`, `Dockerfile`, `docker-compose.yml`.
- **Commit hito 1**: `chore(infra): bootstrap repository, MIT license, ignores, and docker setup`.

### Etapa 1: Desglose de Requerimientos, Análisis, Casos de Uso y ADRs
- **Objetivo**: formalizar las respuestas de la contraparte de negocio, descomponer requerimientos explícitos e implícitos, detallar `UC-01` a `UC-14` y registrar cada decisión en `docs/adr/`.
- **Archivos**: `docs/01-requerimientos-y-casos-de-uso.md`, `docs/02-analisis.md`, `docs/adr/README.md`, `docs/adr/ADR-001..005.md`, `docs/dev/plan-implementacion.md`.
- **Commit hito 2**: `docs(analysis): add requirement breakdown, UC-01..14 flows, ADRs, and dev plan`.

### Etapa 2: Diseño de Arquitectura y Modelo de Datos
- **Objetivo**: especificar componentes, contrato HTTP REST del sistema origen simulado, flujos de secuencia, esquema relacional (`shares`, `audit_events`, `simulated_emails`), índices y triggers de inmutabilidad.
- **Archivos**: `docs/03-diseno.md`, `docs/04-modelo-datos.md`.
- **Commit hito 3**: `docs(design): add system architecture and append-only data model specs`.

### Etapa 3: Servicio Simulado del Sistema Documental Existente (`mock-upstream-dms`)
- **Objetivo**: implementar la API REST simulada por `document_id` junto con documentos iniciales de libre distribución y su cliente HTTP asíncrono con manejo de errores (`UC-01`, `UC-09`).
- **Archivos**: `seed_docs/*`, `src/secureshare/upstream_mock/app.py`, `src/secureshare/upstream_client.py`.
- **Commit hito 4**: `feat(upstream): add simulated upstream document REST API and seed files`.

### Etapa 4: Núcleo de Compartición Segura, OTP y Auditoría *Append-Only* (`secureshare-api`)
- **Objetivo**: implementar autenticación `HTTPBasic` de operadores, generación de shares de 48h (`EMAIL` y `SECURE_LINK`), revocación, flujo público de OTP de un solo uso, pase temporal de descarga y persistencia de auditoría protegida por triggers (`UC-02` a `UC-09`).
- **Archivos**: `src/secureshare/config.py`, `db.py`, `models.py`, `schemas.py`, `security.py`, `audit.py`, `email_service.py`, `routers/*`, `main.py`.
- **Commit hito 5**: `feat(api): implement 48h capability sharing, OTP verification, and immutable audit`.

### Etapa 5: Interfaz Mínima de Evaluación (`/` y `/s/{token}`)
- **Objetivo**: habilitar la interfaz HTML semántica sin frameworks para operadores (catálogo, compartición a usuarios internos y externos, revocación, auditoría), bandeja *Mock Email* y vista del destinatario para solicitud/envío de OTP y descarga (`UC-10` a `UC-14`).
- **Archivos**: `src/secureshare/static/index.html`, rutas HTML en `src/secureshare/main.py`.
- **Commit hito 6**: `feat(ui): add minimal HTML harness for sharing, mock email, and OTP download`.

### Etapa 6: Suite de Pruebas, Script de Demostración y Documentación Operativa
- **Objetivo**: verificar de extremo a extremo `UC-01` a `UC-14` más la inmutabilidad SQL de `audit_events`, proveer un recorrido automatizado por consola y documentar la guía autónoma para el evaluador.
- **Archivos**: `tests/conftest.py`, `tests/test_secureshare.py`, `scripts/demo.py`, `docs/05-documentacion-operativa.md`, `README.md`, `uv.lock`.
- **Commit hito 7**: `test(e2e): add UC-01..14 test suite, CLI demo, and operational docs`.

---

## 3. Comandos de Verificación Final

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest -v
docker compose up -d --build
uv run python scripts/demo.py --base-url http://localhost:8000
```
