# ADR-005: Interfaz HTML semántica sin frameworks y aislamiento de *Mock Email* (`ENABLE_DEV_OUTBOX`)

- **Estado**: Aceptado
- **Fecha**: 2026-11-26
- **Relacionado con**: `REQ-EXP-07`, `REQ-EXP-08`, `REQ-EXP-09`, `SUP-06`, `UC-10` a `UC-14`

## Contexto

Las instrucciones establecen que no es necesario desarrollar un frontend elaborado, que se aceptan integraciones simuladas y que el evaluador debe poder revisar y probar la propuesta de manera autónoma con claridad.

## Alternativas Evaluadas

1. **Aplicación SPA con toolchain Node/React/Vite**:
   - *Descartada*: añade dependencias de compilación frontend, cientos de paquetes npm y complejidad desproporcionada frente a las instrucciones del desafío.
2. **Exclusivamente API REST sin ninguna vista para el enlace compartido**:
   - *Limitación*: obliga al evaluador a encadenar manualmente peticiones `curl` o Swagger para simular la apertura del enlace en navegador (`/s/{token}`), leer el correo simulado e ingresar el OTP.
3. **Documento único HTML5 semántico con CSS nativo y `fetch()` estándar (`static/index.html`) + endpoint `/api/v1/dev/outbox` controlado por `ENABLE_DEV_OUTBOX`**:
   - *Seleccionada*: cero pasos de compilación frontend, ~200 líneas autocontenidas y cobertura directa de los casos `UC-10` a `UC-14`.

## Decisión

1. Servir un único archivo estático `src/secureshare/static/index.html` tanto en `/` (modo operador: listado de documentos, creación de shares hacia usuarios internos o externos por `EMAIL` o `SECURE_LINK`, revocación y consulta de auditoría) como en `/s/{token}` (modo destinatario: validación del enlace, solicitud/envío de OTP y descarga).
2. Persistir los correos simulados (`SHARE_INVITATION` y `OTP_CODE`) en la tabla `simulated_emails` y exponerlos en `GET /api/v1/dev/outbox` **únicamente** cuando `ENABLE_DEV_OUTBOX=true`. Si `ENABLE_DEV_OUTBOX=false`, el endpoint devuelve `404 Not Found`.

## Consecuencias

- **Positivas**: el evaluador puede recorrer en el navegador el ciclo completo (operador -> *Mock Email* -> destinatario con OTP -> descarga -> tabla de auditoría) en menos de dos minutos, manteniendo a la vez Swagger UI (`/docs`) y el script `scripts/demo.py` disponibles.
- **Seguridad hacia producción**: la frontera entre herramienta de simulación (`ENABLE_DEV_OUTBOX=true`) y despliegue productivo (`ENABLE_DEV_OUTBOX=false` + proveedor SMTP real) queda explícita en código y configuración.
