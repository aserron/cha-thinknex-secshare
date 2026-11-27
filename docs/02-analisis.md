# Entregable 1: Análisis de Negocio, Supuestos, Riesgos y Alcance

## 1. Necesidad de Negocio

ThinkNex dispone actualmente de un sistema interno que provee documentos requeridos en procesos operativos y comerciales. La organización necesita habilitar un mecanismo controlado para compartir estos documentos con otras personas (principalmente terceros externos autorizados y también colaboradores internos cuando corresponda) cumpliendo dos objetivos inseparables:

1. **Seguridad en la distribución**: impedir el acceso anónimo, indefinido o fuera de control una vez que el documento es compartido.
2. **Trazabilidad auditable**: conservar evidencia íntegra y consultable de **quién** ejecutó la acción, **cuándo** ocurrió y **a través de qué medio** se compartió el documento, además del rastro de acceso y eventuales rechazos de seguridad.

---

## 2. Levantamiento con Contraparte de Negocio

Siguiendo las instrucciones de la evaluación, se realizaron consultas de descubrimiento a la contraparte de negocio de ThinkNex. A continuación se documentan las preguntas formuladas y las respuestas recibidas el `2026-11-26`:

| # | Consulta realizada | Respuesta de ThinkNex | Impacto directo en la solución |
| :--- | :--- | :--- | :--- |
| 1 | **Destinatarios**: ¿Los documentos se comparten solo con usuarios internos de la organización, con terceros externos (clientes/proveedores sin cuenta), o ambos? | `con externos autorizados` | No se exige cuenta corporativa al receptor; se autoriza por correo electrónico y se verifica posesión de esa casilla mediante OTP antes de descargar (soportando por extensión cualquier correo interno o externo). |
| 2 | **Medios de envío**: ¿Cuáles son los canales principales a contemplar para compartir los documentos (correo electrónico, enlaces con expiración, etc.)? | `correo electronico o link seguro` | Se habilitan exclusivamente los canales `EMAIL` y `SECURE_LINK`, descartando cualquier otro canal no requerido. |
| 3 | **Controles y seguridad**: ¿Requieren expiración de enlaces, límite de usos/descargas, revocación o algún tipo de validación extra al abrir el documento? | `48 horas inicialmente` | Todo share nace con `TTL = 48 horas` por defecto, complementado con revocación manual anticipada y verificación OTP. |
| 4 | **Origen y sensibilidad**: ¿Los archivos ya viven en algún repositorio/storage y manejan información sensible o confidencial? | `sistema existente con API rest por identificador de documento (no existe el contrato, por lo que se puede simular el que sea)` | Se diseña un contrato HTTP REST limpio por `document_id` en un servicio simulado independiente (`mock-upstream-dms`) y se transmite el contenido bajo demanda sin duplicar almacenamiento. |
| 5 | **Auditoría**: ¿Hay algún requisito particular de retención o formato de consulta/exportación para el historial de quién, cuándo y por qué medio se compartió? | `si, existe auditoria de quien, cuando y por que medio se compartio el documento` | Se implementa un registro *append-only* consultable con filtros por documento, actor, medio, acción y rango de fechas. |
| 6 | **Datos semilla**: ¿Agrego algunos documentos de libre distribución para el estado inicial? | `si, esta bien` | El servicio origen simulado inicia precargado con siete documentos de dominio público y libre distribución (`DOC-001` a `DOC-007`) en formatos de texto manejables (`.txt`, `.md`, `.csv`, `.json`). |

---

## 3. Supuestos Explícitos y Justificación

Para los aspectos técnicos no prescritos por el negocio, se establecen los siguientes supuestos explícitos:

| ID | Supuesto explícito | Justificación técnica y de negocio |
| :--- | :--- | :--- |
| `SUP-01` | **El canal `EMAIL` envía un enlace seguro de 48h y no el archivo adjunto.** | Adjuntar el archivo binario directamente en un correo impide aplicar el vencimiento de 48 horas confirmado por el negocio, imposibilita revocar el acceso ante errores y elimina la visibilidad de descarga. |
| `SUP-02` | **La autorización del destinatario se valida mediante código OTP de un solo uso enviado a su correo.** | Como los externos autorizados no poseen usuario en un directorio interno (IdP), validar un OTP de 6 dígitos (`TTL = 10 min`, máximo 5 intentos) demuestra control efectivo sobre `recipient_email` sin obligarlos a registrarse. |
| `SUP-03` | **Los operadores internos se autentican mediante credenciales verificadas en el backend (`HTTPBasic` por variables de entorno en el prototipo).** | Para que el campo "quién realizó la acción" sea fidedigno, la identidad del operador debe provenir de una credencial autenticada y no de un parámetro editable en el payload. En producción esta capa se delega a OIDC/SSO corporativo (ver [ADR-003](adr/ADR-003-autenticacion-operadores-http-basic.md)). |
| `SUP-04` | **El servicio de compartición no almacena copias de los documentos; los transmite (*streaming*) desde la API REST existente.** | Evita duplicar información sensible en múltiples repositorios, reduce superficie de exposición y garantiza que la entrega respete la fuente única de verdad del sistema documental existente. |
| `SUP-05` | **Todas las marcas temporales se registran y consultan en UTC (`ISO-8601`).** | Evita ambigüedades horarias o cambios de horario de verano al auditar eventos o calcular el vencimiento exacto de 48 horas. |
| `SUP-06` | **El despacho de correos se simula mediante una bandeja local inspeccionable cuando `ENABLE_DEV_OUTBOX=true`.** | Permite al equipo evaluador verificar invitaciones y códigos OTP de forma 100% autónoma sin requerir claves de proveedores SMTP externos. En un entorno productivo esta bandera permanece deshabilitada (`false`). |

---

## 4. Análisis de Riesgos

| ID | Riesgo identificado | Impacto | Probabilidad | Mitigación aplicada en la solución |
| :--- | :--- | :--- | :--- | :--- |
| `RSK-01` | **Reenvío o filtración del enlace compartido a terceros no autorizados** | Alto | Media | Token de 256 bits de entropía + verificación OTP obligatoria enviada exclusivamente a `recipient_email` (`UC-05`, `UC-06`) + vigencia de 48 horas + revocación inmediata (`UC-03`). |
| `RSK-02` | **Exposición de la base de datos local compromete enlaces activos** | Alto | Baja | Nunca se persiste el token ni el OTP en texto plano; solo se almacena `HMAC-SHA256(pepper, valor)` (`ADR-001`). |
| `RSK-03` | **Fuerza bruta sobre el código OTP de 6 dígitos** | Alto | Media | Límite estricto de 5 intentos fallidos por OTP, expiración a los 10 minutos, invalidación tras el primer uso exitoso y registro de `OTP_FAILED` en auditoría (`UC-06`, `UC-08`). |
| `RSK-04` | **Alteración o borrado de registros de auditoría** | Alto | Baja | Ausencia de endpoints de edición/borrado y triggers SQLite `BEFORE UPDATE` y `BEFORE DELETE` que abortan cualquier mutación sobre `audit_events` (`ADR-004`). |
| `RSK-05` | **Suplantación del operador interno en la auditoría** | Medio | Media | Extracción obligatoria de `actor_id` desde la credencial `HTTPBasic` validada con comparación en tiempo constante (`secrets.compare_digest`). |
| `RSK-06` | **Indisponibilidad o error en la API REST del sistema documental existente** | Medio | Media | Timeouts explícitos en el cliente HTTP, manejo controlado de `404` y errores de red/5xx, registro de `UPSTREAM_ERROR` y mensajes de error sanitizados al cliente (`UC-09`). |

---

## 5. Alcance y Prioridades (MoSCoW)

Para cumplir con la instrucción de entregar una solución proporcional, se define la siguiente priorización:

### Must Have (Implementado en el Prototipo)
- Integración HTTP REST con el sistema documental existente simulado en contenedor separado (`UC-01`, `UC-09`).
- Creación de shares con expiración de 48 horas por canales `EMAIL` y `SECURE_LINK` para destinatarios externos o internos (`UC-02`).
- Verificación de destinatario mediante OTP de un solo uso y pase temporal de descarga (`UC-05`, `UC-06`, `UC-07`).
- Revocación manual inmediata de shares activos (`UC-03`).
- Registro de auditoría inmutable (*append-only*) de comparticiones, accesos, revocaciones y rechazos, con consulta filtrada (`UC-04`, `UC-08`, `UC-09`).
- Interfaz web mínima sin frameworks (`/` y `/s/{token}`) y bandeja *Mock Email* para evaluación autónoma (`UC-10` a `UC-14`).

### Should Have (Documentado para Evolución a Producción)
- Autenticación federada corporativa (OIDC / Entra ID / Google Workspace) en reemplazo de `HTTPBasic`.
- Integración con proveedor transaccional de correo real (SES, SendGrid o SMTP corporativo) con firma DKIM/SPF.
- Migración de SQLite a PostgreSQL con rol de base de datos restringido (`GRANT INSERT, SELECT ON audit_events`) y exportación a SIEM/almacenamiento WORM.
- Control de tasas (*rate limiting*) distribuido por IP y destinatario en el API Gateway.

### Won't Have en esta Iteración (Excluido Deliberadamente por Proporcionalidad)
- Canales adicionales distintos de correo electrónico (`EMAIL`) y enlace seguro (`SECURE_LINK`).
- Almacenamiento duplicado de archivos o carga directa de documentos (el negocio ya posee su sistema origen).
- Motores de búsqueda semántica/IA sobre documentos o portales SPA complejos no requeridos para resolver la compartición segura y auditada.
