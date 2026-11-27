# ADR-003: Autenticación de operadores internos vía `HTTPBasic` parametrizado por entorno

- **Estado**: Aceptado
- **Fecha**: 2026-11-26
- **Relacionado con**: `REQ-EXP-06`, `REQ-EXP-07`, `REQ-EXP-08`, `SUP-03`, `UC-01` a `UC-04`

## Contexto

El sistema debe registrar de manera confiable **quién** compartió o revocó un documento (`actor_id`), cumpliendo a la vez dos restricciones explícitas: evitar secretos embebidos en código fuente y mantener una solución proporcional sin construir un subsistema completo de gestión de usuarios, sesiones u OAuth2.

## Alternativas Evaluadas

1. **Recibir `actor_email` como un campo más del JSON sin autenticación**:
   - *Descartada*: invalida la confiabilidad de la auditoría, ya que cualquier cliente podría declarar el correo de otro empleado.
2. **Única cuenta fija `admin` compartida por todos los operadores**:
   - *Descartada*: impide distinguir en la auditoría qué operador concreto ejecutó cada compartición y limita la validación de filtros por `actor_id` (`UC-04`).
3. **Implementar servidor JWT / OAuth2 completo con tablas de usuarios, roles y refresh tokens**:
   - *Descartada*: sobreingeniería ajena al problema central; en una organización real la identidad corporativa reside en un IdP existente (Entra ID, Google Workspace, Okta).
4. **Autenticación `HTTPBasic` sobre un conjunto acotado de operadores cargados desde la variable de entorno `INTERNAL_USERS`**:
   - *Seleccionada*: ~20 líneas de código estándar en FastAPI, sin secretos en el código fuente, con verificación en tiempo constante (`secrets.compare_digest`) y atribución individual real en `audit_events`.

## Decisión

1. `secureshare-api` exige `HTTPBasic` en todos los endpoints de operación interna (`/api/v1/documents*`, `/api/v1/shares*`, `/api/v1/audit`).
2. Las cuentas habilitadas se leen exclusivamente desde `INTERNAL_USERS` en el entorno (`.env.example` provee dos operadores ficticios `ana.morales@thinknex.test` y `carlos.silva@thinknex.test` para pruebas autónomas).
3. El identificador `created_by` / `actor_id` se toma únicamente de la credencial verificada por el servidor.

## Consecuencias

- **Positivas**: trazabilidad real multiusuario en la auditoría, bloqueo de llamadas anónimas (`401 Unauthorized`), cero secretos en `src/` y cero infraestructura superflua.
- **Evolución a producción**: reemplazar la dependencia `require_operator` en FastAPI por validación de token Bearer OIDC emitido por el proveedor de identidad corporativo de ThinkNex, sin modificar la lógica de negocio ni el modelo de datos.
