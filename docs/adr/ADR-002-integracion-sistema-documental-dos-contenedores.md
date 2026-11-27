# ADR-002: Simulación desacoplada del sistema documental vía API REST y transmisión sin duplicar archivos

- **Estado**: Aceptado
- **Fecha**: 2026-11-26
- **Relacionado con**: `REQ-EXP-01`, `REQ-EXP-02`, `SUP-04`, `UC-01`, `UC-07`, `UC-09`

## Contexto

La contraparte de ThinkNex indicó que los documentos provienen de un "sistema existente con API REST por identificador de documento" cuyo contrato aún no está cerrado y puede simularse libremente, aceptando además un conjunto inicial de documentos de libre distribución.

## Alternativas Evaluadas

1. **Leer archivos directamente del disco dentro del mismo proceso de la API de compartición**:
   - *Descartada*: oculta la frontera de red real (serialización HTTP, latencia, manejo de timeouts, códigos `404`/`502` y autenticación entre servicios).
2. **Copiar cada documento compartido a un almacenamiento propio de `secureshare-api`**:
   - *Descartada*: duplica datos potencialmente confidenciales, encarece almacenamiento y genera problemas de sincronización con el sistema origen.
3. **Servicio HTTP independiente (`mock-upstream-dms`) en `docker-compose.yml` reutilizando el mismo `Dockerfile`, consumido bajo demanda por HTTP**:
   - *Seleccionada*: demuestra una integración REST real por red sin añadir complejidad de construcción (una sola imagen Docker para ambos contenedores).

## Decisión

1. Definir un contrato REST mínimo y explícito en `mock-upstream-dms` autenticado mediante cabecera `X-Upstream-Api-Key`:
   - `GET /documents`: lista el catálogo semilla disponible (`DOC-001` a `DOC-007`).
   - `GET /documents/{document_id}`: entrega metadatos (`id`, `title`, `filename`, `content_type`, `size_bytes`, `sha256`).
   - `GET /documents/{document_id}/content`: transmite el contenido binario del documento.
2. Al crear un share (`UC-02`), `secureshare-api` consulta únicamente los metadatos por `document_id` para verificar existencia y registrar el `sha256` del documento compartido.
3. Al descargar (`UC-07`), `secureshare-api` obtiene y retransmite los bytes desde `mock-upstream-dms` sin persistir copias locales en disco.

## Consecuencias

- **Positivas**: separación clara de responsabilidades; prueba real de resiliencia ante fallos del servicio origen (`UC-09`); cero duplicación de documentos; construcción rápida con un único `Dockerfile`.
- **Compromisos**: requiere que el sistema origen esté disponible al momento de la descarga, comportamiento coherente con un modelo de fuente única de verdad y control de integridad.
