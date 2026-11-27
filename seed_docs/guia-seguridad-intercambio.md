# Guía de Seguridad para Intercambio Documental con Terceros

Documento de libre distribución para pruebas del sistema de compartición controlada.

## 1. Principios Generales
1. Todo documento compartido hacia entidades externas debe tener una vigencia explícita (48 horas por defecto).
2. Se prohíbe adjuntar archivos sensibles directamente en correos sin mecanismos de expiración y revocación.
3. Toda operación de compartición y descarga debe quedar registrada con identificación de autor, fecha UTC y canal utilizado.

## 2. Verificación del Receptor
- El destinatario autorizado valida posesión de su correo electrónico mediante un código de verificación de un solo uso antes de iniciar la descarga.
- Ante errores de destinatario o término anticipado de una gestión comercial, el operador interno debe revocar de inmediato el enlace emitido.
