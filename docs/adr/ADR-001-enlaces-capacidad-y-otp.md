# ADR-001: Enlaces de capacidad de 48h (`HMAC-SHA256`) y verificación OTP frente a archivos adjuntos

- **Estado**: Aceptado
- **Fecha**: 2026-11-26
- **Relacionado con**: `REQ-EXP-03`, `REQ-EXP-04`, `REQ-EXP-05`, `SUP-01`, `SUP-02`, `UC-02`, `UC-05`, `UC-06`, `UC-07`

## Contexto

El negocio requiere compartir documentos con terceros externos autorizados (y eventualmente destinatarios internos) a través de correo electrónico (`EMAIL`) o enlace seguro (`SECURE_LINK`), aplicando una expiración inicial de 48 horas y manteniendo trazabilidad completa. Los destinatarios externos no cuentan con credenciales en sistemas internos de ThinkNex.

## Alternativas Evaluadas

1. **Enviar el archivo adjunto directamente por correo electrónico**:
   - *Descartada*: una vez despachado el adjunto por SMTP, es imposible hacer cumplir el vencimiento de 48 horas, imposible revocarlo y no queda registro de quién ni cuándo abrió el archivo.
2. **Enlace público al portador (*bearer link*) con expiración de 48 horas sin validación adicional**:
   - *Descartada*: aunque cumple el vencimiento de 48 horas, si el enlace se reenvía o filtra en un hilo de correo, cualquier persona con la URL descarga el documento sin ser el externo autorizado.
3. **Enlace de capacidad de alta entropía (48h) + código OTP de un solo uso al correo autorizado (`recipient_email`)**:
   - *Seleccionada*: combina control temporal, revocabilidad inmediata y verificación efectiva de posesión del correo autorizado sin exigir creación de cuentas externas.

## Decisión

1. Ambos canales (`EMAIL` y `SECURE_LINK`) generan un token aleatorio criptográfico de 256 bits (`secrets.token_urlsafe(32)`). En `EMAIL`, el sistema despacha un correo con dicho enlace; en `SECURE_LINK`, devuelve el enlace al operador autenticado.
2. En base de datos solo se persiste `HMAC-SHA256(TOKEN_PEPPER, raw_token)`. El token en claro jamás se almacena en SQLite ni en logs.
3. Para descargar el archivo, el destinatario solicita un código OTP numérico de 6 dígitos enviado a `recipient_email` (`TTL = 10 minutos`, máximo 5 intentos fallidos, almacenado también como `HMAC-SHA256`).
4. Al validar el OTP, el hash del OTP se limpia de inmediato (garantizando un único uso) y se emite un `download_grant` firmado de 15 minutos ligado criptográficamente al `share_id`.

## Consecuencias

- **Positivas**: cumplimiento real de las 48 horas y de la revocación en ambos canales; mitigación frente a reenvío accidental del enlace; protección ante lecturas no autorizadas del archivo SQLite.
- **Compromisos**: incorpora un paso breve de verificación OTP antes de la descarga, compensado en el prototipo con la bandeja *Mock Email* para pruebas inmediatas.
