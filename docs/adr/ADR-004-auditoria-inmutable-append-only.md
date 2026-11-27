# ADR-004: Registro de auditoría *append-only* mediante triggers SQLite

- **Estado**: Aceptado
- **Fecha**: 2026-11-26
- **Relacionado con**: `REQ-EXP-06`, `REQ-EXP-07`, `REQ-IMP-05`, `UC-04`, `UC-08`, `UC-09`

## Contexto

El requerimiento central exige mantener un registro confiable de quién compartió el documento, cuándo y por qué medio, además de permitir auditar accesos y rechazos de seguridad. Al mismo tiempo, el prototipo debe ejecutarse de forma inmediata sin requerir clústeres de bases de datos pesadas ni mecanismos criptográficos no solicitados.

## Alternativas Evaluadas

1. **Tabla SQL convencional sin restricciones de mutación**:
   - *Descartada*: errores de programación o sentencias `UPDATE`/`DELETE` accidentales podrían alterar evidencia histórica.
2. **Cadena criptográfica de hashes tipo ledger (`prev_hash` -> `event_hash`) con bloqueo de escritura serializada**:
   - *Descartada por proporcionalidad*: añade columnas criptográficas, endpoints de verificación forense y restricciones de concurrencia que exceden lo requerido por el negocio.
3. **SQLite en modo `WAL` con triggers `BEFORE UPDATE` y `BEFORE DELETE` sobre `audit_events`, más confirmación explícita en rutas de error**:
   - *Seleccionada*: garantiza inmutabilidad a nivel de motor relacional con 12 líneas de DDL estándar y sin sobrecarga operativa.

## Decisión

1. Configurar SQLite con `PRAGMA journal_mode=WAL` y `PRAGMA foreign_keys=ON`.
2. Crear al inicio de la aplicación dos triggers sobre `audit_events` (`audit_events_no_update` y `audit_events_no_delete`) que ejecutan `RAISE(ABORT, 'audit_events is append-only')`.
3. Definir como anulables (`NULL`) las columnas `share_id`, `document_id`, `channel` y `recipient_email` en `audit_events` para poder registrar sondas con tokens inexistentes (`UC-08`) o errores previos a la creación de un share (`UC-09`) sin violar restricciones relacionales.
4. Ejecutar `session.commit()` en el servicio de auditoría antes de lanzar `HTTPException` en flujos de rechazo, evitando que el manejo de errores deshaga el registro del intento fallido.

## Consecuencias

- **Positivas**: protección efectiva contra modificaciones o borrados desde la aplicación; soporte completo de filtros en `UC-04`; persistencia garantizada de eventos de seguridad `ACCESS_DENIED`, `OTP_FAILED` y `UPSTREAM_ERROR`.
- **Evolución a producción**: migrar a PostgreSQL utilizando un rol de aplicación con permisos exclusivos `GRANT INSERT, SELECT ON audit_events` y reenvío asíncrono de eventos hacia un SIEM o almacenamiento WORM corporativo.
