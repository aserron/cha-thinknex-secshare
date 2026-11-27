# Registro de Decisiones de Arquitectura (ADR) y Supuestos

Este directorio reúne las decisiones de arquitectura y los supuestos técnicos que explican por qué cada pieza del sistema fue diseñada de esta manera y qué alternativas fueron descartadas por seguridad o proporcionalidad.

## Índice de Decisiones

| ADR | Título | Estado | Requerimientos / Supuestos vinculados |
| :--- | :--- | :--- | :--- |
| [ADR-001](ADR-001-enlaces-capacidad-y-otp.md) | Enlaces de capacidad de 48h (`HMAC-SHA256`) y verificación OTP frente a archivos adjuntos | Aceptado | `REQ-EXP-03`, `REQ-EXP-04`, `REQ-EXP-05`, `SUP-01`, `SUP-02` |
| [ADR-002](ADR-002-integracion-sistema-documental-dos-contenedores.md) | Simulación desacoplada del sistema documental vía API REST y transmisión sin duplicar archivos | Aceptado | `REQ-EXP-01`, `REQ-EXP-02`, `SUP-04` |
| [ADR-003](ADR-003-autenticacion-operadores-http-basic.md) | Autenticación de operadores internos vía `HTTPBasic` parametrizado por entorno | Aceptado | `REQ-EXP-06`, `REQ-EXP-08`, `SUP-03` |
| [ADR-004](ADR-004-auditoria-inmutable-append-only.md) | Registro de auditoría *append-only* mediante triggers SQLite | Aceptado | `REQ-EXP-06`, `REQ-EXP-07`, `REQ-IMP-05` |
| [ADR-005](ADR-005-interfaz-minima-y-bandeja-correo-simulada.md) | Interfaz HTML semántica sin frameworks y aislamiento de *Mock Email* (`ENABLE_DEV_OUTBOX`) | Aceptado | `REQ-EXP-07`, `REQ-EXP-08`, `REQ-EXP-09`, `SUP-06` |

## Mapa Rápido de Supuestos (`SUP-01` a `SUP-06`)

1. **`SUP-01` (Canal correo entrega enlace y no adjunto)**: documentado y justificado en [ADR-001](ADR-001-enlaces-capacidad-y-otp.md).
2. **`SUP-02` (Verificación de externo autorizado vía OTP al correo)**: documentado en [ADR-001](ADR-001-enlaces-capacidad-y-otp.md).
3. **`SUP-03` (Identidad interna autenticada sin OAuth2 en prototipo)**: documentado en [ADR-003](ADR-003-autenticacion-operadores-http-basic.md).
4. **`SUP-04` (Obtención bajo demanda desde API origen sin copiar documentos)**: documentado en [ADR-002](ADR-002-integracion-sistema-documental-dos-contenedores.md).
5. **`SUP-05` (Estandarización temporal en UTC ISO-8601)**: aplicado de forma transversal en `shares`, `audit_events` y `simulated_emails`.
6. **`SUP-06` (Bandeja de correo simulada controlada por `ENABLE_DEV_OUTBOX`)**: documentado en [ADR-005](ADR-005-interfaz-minima-y-bandeja-correo-simulada.md).
