# ThinkNex SecureShare: Compartición Segura y Auditada de Documentos

Propuesta técnica y prototipo ejecutable para compartir documentos obtenidos desde el sistema existente de ThinkNex hacia terceros externos autorizados (y usuarios internos) a través de correo electrónico (`EMAIL`) o enlace seguro (`SECURE_LINK`), aplicando expiración inicial de 48 horas, verificación de destinatario por código OTP de un solo uso y registro inmutable de auditoría (**quién**, **cuándo** y **por qué medio**).

## Video de Presentación para el Equipo Evaluador

- **Recorrido guiado de la propuesta y demostración en vivo (Loom)**: [https://www.loom.com/share/b37f35cfd59d40bea8d904a9ed724c7b](https://www.loom.com/share/b37f35cfd59d40bea8d904a9ed724c7b)

---

## Mapa de Navegación para el Equipo Evaluador

Todos los entregables solicitados en la prueba técnica están organizados para revisión autónoma directa:

| Entregable Solicitado | Documento / Recurso Principal | Contenido Clave |
| :--- | :--- | :--- |
| **Video de Presentación (Loom)** | [Ver demostración en Loom](https://www.loom.com/share/b37f35cfd59d40bea8d904a9ed724c7b) | Explicación ejecutiva del diseño, decisiones de arquitectura y prueba funcional del prototipo. |
| **Desglose de Premisa y Casos de Uso** | [`docs/01-requerimientos-y-casos-de-uso.md`](docs/01-requerimientos-y-casos-de-uso.md) | Descomposición en requerimientos explícitos (`REQ-EXP`) e implícitos (`REQ-IMP`), catálogo `UC-01` a `UC-14` y diagramas de flujo. |
| **1. Análisis** | [`docs/02-analisis.md`](docs/02-analisis.md) | Necesidad de negocio, preguntas y respuestas textuales con contraparte de ThinkNex, supuestos justificados (`SUP-01..06`), riesgos y alcance MoSCoW. |
| **2. Diseño** | [`docs/03-diseno.md`](docs/03-diseno.md) y [`docs/adr/`](docs/adr/README.md) | Arquitectura de dos contenedores, contrato REST simulado, trazabilidad de endpoints, secuencias y decisiones `ADR-001` a `ADR-005`. |
| **3. Modelo de Datos** | [`docs/04-modelo-datos.md`](docs/04-modelo-datos.md) | Diagrama ER (`shares`, `audit_events`, `simulated_emails`), justificación de nulabilidad en auditoría de rechazos, índices y triggers *append-only*. |
| **4. Prototipo Ejecutable** | [`src/secureshare/`](src/secureshare/), [`tests/`](tests/) y [`scripts/demo.py`](scripts/demo.py) | Servicio principal (`secureshare-api`), sistema origen simulado (`mock-upstream-dms`), interfaz HTML mínima (`/` y `/s/{token}`) y pruebas automatizadas. |
| **5. Documentación** | [`docs/05-documentacion-operativa.md`](docs/05-documentacion-operativa.md) y [`docs/dev/plan-implementacion.md`](docs/dev/plan-implementacion.md) | Instrucciones de ejecución con Docker y `uv`, credenciales ficticias de prueba, decisiones tomadas, limitaciones y hoja de ruta a producción. |
| **Manual de Usuario (Pruebas Manuales)** | [`docs/06-manual-usuario-pruebas-manuales.md`](docs/06-manual-usuario-pruebas-manuales.md) | Guía paso a paso para probar manualmente cada funcionalidad (`UC-01` a `UC-14`), flujo a dos clientes, OTP, revocación, filtros y fallos. |
| **Matriz de Cumplimiento** | [`docs/07-matriz-cumplimiento.md`](docs/07-matriz-cumplimiento.md) | Verificación punto por punto del enunciado (`§1` a `§4`) y trazabilidad `UC-01..14` hacia código y tests. |
| **Limitaciones y Vectores de Seguridad** | [`docs/08-limitaciones-y-vectores-seguridad.md`](docs/08-limitaciones-y-vectores-seguridad.md) | Análisis de defectos de seguridad aceptados en el prototipo (*spoofing*, *OTP flooding*, `ENABLE_DEV_OUTBOX`, SQLite) y remediación productiva. |
| **Notas Técnicas Windows 11 y SQLite** | [`docs/09-notas-entorno-win11-y-binarios.md`](docs/09-notas-entorno-win11-y-binarios.md) | Detalle del bloqueo Smart App Control sobre Cython `.pyd`, acceso a binarios firmados de SQLite y liberación de descriptores `WinError 32`. |

---

## Inicio Rápido en 60 Segundos (Docker Compose)

Levanta el sistema documental existente simulado (`mock-upstream-dms`) y el servicio de compartición (`secureshare-api`) sin requerir configuración manual previa:

```powershell
docker compose up --build -d
```

Una vez iniciados los contenedores:

1. **Interfaz mínima de prueba (Operador, Mock Email y Auditoría)**: [`http://localhost:8000/`](http://localhost:8000/)
2. **Especificación interactiva OpenAPI (Swagger UI)**: [`http://localhost:8000/docs`](http://localhost:8000/docs)
3. **Verificación de salud**: [`http://localhost:8000/api/v1/health`](http://localhost:8000/api/v1/health)

### Cuentas Ficticias de Operador para Pruebas Locales
- `ana.morales@thinknex.test` / `demo-ana-2026`
- `carlos.silva@thinknex.test` / `demo-carlos-2026`

*(Nota: estas cuentas son datos ficticios definidos únicamente en `.env.example` y `docker-compose.yml`; el código fuente en `src/` no contiene credenciales ni secretos embebidos).*

---

## Ejecución de Demostración por Consola y Suite de Pruebas (`uv`)

Si dispone de Python `3.12+` y `uv`, puede ejecutar la demostración completa y las pruebas automatizadas sin depender de Docker:

```powershell
uv sync
uv run pytest -v
uv run python scripts/demo.py
```

`scripts/demo.py` ejecuta de punta a punta la consulta al catálogo origen, la compartición por `EMAIL` y `SECURE_LINK`, la lectura del código OTP en el correo simulado, la descarga autorizada, la revocación anticipada, los rechazos auditados y la impresión de la tabla de auditoría resultante.

---

## Estructura del Repositorio

```text
.
├── docs/
│   ├── problem/README.md                       # Enunciado original de la prueba
│   ├── 01-requerimientos-y-casos-de-uso.md     # Requerimientos explícitos/implícitos y UC-01..UC-14
│   ├── 02-analisis.md                          # Entregable 1: Análisis, consultas, supuestos y riesgos
│   ├── 03-diseno.md                            # Entregable 2: Arquitectura, flujos y contratos REST
│   ├── 04-modelo-datos.md                      # Entregable 3: Modelo relacional y triggers inmutables
│   ├── 05-documentacion-operativa.md           # Entregable 5: Ejecución, limitaciones y pendientes
│   ├── 06-manual-usuario-pruebas-manuales.md   # Manual paso a paso de pruebas manuales por función
│   ├── 07-matriz-cumplimiento.md               # Matriz dedicada de cumplimiento del enunciado y casos de uso
│   ├── 08-limitaciones-y-vectores-seguridad.md # Supuestos de frontera, spoofing, abusos conocidos y mitigación
│   ├── 09-notas-entorno-win11-y-binarios.md    # Compatibilidad Windows 11 Smart App Control y binarios SQLite
│   ├── adr/                                    # Decisiones de arquitectura (ADR-001 a ADR-005)
│   └── dev/plan-implementacion.md              # Plan de implementación por etapas e hitos Git
├── seed_docs/                                  # Documentos iniciales de dominio público y prueba (DOC-001..007)
├── scripts/
│   └── demo.py                                 # Recorrido CLI automatizado de extremo a extremo
├── src/secureshare/
│   ├── main.py                                 # Punto de entrada FastAPI (secureshare-api)
│   ├── config.py, db.py, models.py, schemas.py # Configuración, SQLite WAL + triggers y modelos
│   ├── security.py, audit.py, email_service.py # HMAC-SHA256, OTP de uso único, grants y auditoría
│   ├── upstream_client.py                      # Cliente HTTP hacia el sistema documental existente
│   ├── upstream_mock/app.py                    # API REST simulada del sistema documental existente
│   ├── routers/                                # Endpoints internos, públicos y bandeja Mock Email
│   └── static/index.html                       # Interfaz HTML5 mínima para operador y destinatario
├── tests/                                      # Suite pytest (UC-01..UC-14 e inmutabilidad SQL)
├── Dockerfile                                  # Imagen única multi-servicio no-root (Python 3.13)
├── docker-compose.yml                          # Orquestación de secureshare-api + mock-upstream-dms
├── pyproject.toml                              # Dependencias mínimas y configuración de ruff/pytest
└── LICENSE                                     # Licencia MIT
```

---

## Licencia

Distribuido bajo licencia [MIT](LICENSE).
