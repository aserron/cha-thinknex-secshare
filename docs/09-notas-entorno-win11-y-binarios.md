# Notas Técnicas de Entorno: Windows 11, Control de Aplicaciones y Binarios SQLite / Cython

Este documento registra los hallazgos de compatibilidad y manejo de binarios nativos al ejecutar la solución directamente sobre **Windows 11**, junto con las soluciones de ingeniería adoptadas sin alterar políticas de seguridad del sistema operativo.

---

## 1. Bloqueo de Extensiones Cython por Windows Application Control (Smart App Control / WDAC)

### 1.1 Síntoma Observado

Al ejecutar `uv run pytest -v` de forma nativa sobre Windows 11 en un entorno virtual local (`.venv`), la colección de pruebas fallaba al importar SQLAlchemy con el siguiente error del cargador de DLL de Windows:

```text
.venv\Lib\site-packages\sqlalchemy\sql\visitors.py:36: in <module>
    from ._util_cy import anon_map as anon_map
ImportError: DLL load failed while importing _util_cy: An Application Control policy has blocked this file.
```

### 1.2 Diagnóstico: Binarios de SQLite vs. Extensiones Cython de SQLAlchemy

Un punto clave del diagnóstico fue distinguir qué binarios nativos intervienen en la pila de persistencia:

1. **Binarios del motor SQLite (`_sqlite3.pyd` y `sqlite3.dll`)**:
   - Python **no** instala SQLite desde paquetes externos de PyPI; utiliza el módulo estándar `sqlite3` compilado y **firmado digitalmente con Authenticode por la Python Software Foundation** dentro de la distribución oficial de CPython `3.13`.
   - Gracias a dicha firma oficial, Windows 11 Smart App Control / WDAC permite cargar `_sqlite3.pyd` y `sqlite3.dll` sin restricciones, habilitando soporte nativo completo para `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON` y triggers `BEFORE UPDATE` / `BEFORE DELETE`.
2. **Extensiones opcionales Cython de `sqlalchemy` (`_util_cy.*.pyd`, `_processors_cy.*.pyd`, etc.)**:
   - Los paquetes binarios precompilados (`win_amd64.whl`) de `sqlalchemy` (`2.1.x`) incluyen aceleradores opcionales en C generados con Cython.
   - Estos archivos `.pyd` (que en Windows son bibliotecas dinámicas DLL) carecen de firma Authenticode reconocida por la política de reputación de Smart App Control en carpetas de trabajo no exentas, por lo que el kernel de Windows bloquea `LoadLibraryEx` antes siquiera de abrir la conexión SQLite.

### 1.3 Solución Sancionada en `pyproject.toml` (Cero Cambios en Seguridad del Host)

Modificar o desactivar políticas de Windows Application Control / Smart App Control en la máquina del desarrollador o evaluador es intrusivo e irreversible en el caso de Smart App Control. En su lugar, SQLAlchemy mantiene soporte oficial 100% funcional en **Python puro** cuando sus extensiones C opcionales no se instalan.

Se configuró [`pyproject.toml`](../pyproject.toml) con dos directivas nativas de `uv`:

```toml
[tool.uv]
no-binary-package = ["sqlalchemy"]

[tool.uv.extra-build-variables]
sqlalchemy = { DISABLE_SQLALCHEMY_CEXT = "1" }
```

- **`no-binary-package = ["sqlalchemy"]`**: indica a `uv` que descargue la distribución fuente oficial (`sdist`) de `sqlalchemy` en lugar del *wheel* `win_amd64` que contiene los `.pyd` sin firma.
- **`DISABLE_SQLALCHEMY_CEXT = "1"`**: variable oficial del script de construcción de SQLAlchemy que garantiza que no se compilen archivos `.pyd` locales aunque la estación Windows 11 tenga instalado MSVC (`cl.exe`), asegurando un paquete 100% Python puro reproducible incluso con caché limpia (`uv sync --no-cache`).

---

## 2. Manejo de Bloqueo de Archivos SQLite en Windows (`WinError 32`)

### 2.1 Diferencia de Comportamiento entre Linux y Windows

- En sistemas POSIX/Linux (como los contenedores Docker de la solución), un proceso puede eliminar un archivo temporal mientras otro descriptor aún lo mantiene abierto.
- En el sistema de archivos NTFS de Windows 11, cualquier conexión activa en el pool de SQLAlchemy mantiene bloqueados los archivos `*.db`, `*.db-wal` y `*.db-shm`. Al finalizar una prueba o demostración con `tempfile.TemporaryDirectory()`, intentar limpiar la carpeta temporal sin liberar el pool produce:
  `PermissionError: [WinError 32] The process cannot access the file because it is being used by another process`.

### 2.2 Solución Implementada

Se incorporó el cierre explícito de descriptores (`engine.dispose()`) en los tres puntos de ciclo de vida de la aplicación:

1. **Servidor FastAPI (`src/secureshare/main.py`)**: bloque `try / finally` dentro del administrador asíncrono `lifespan` que ejecuta `engine.dispose()` al apagar la aplicación.
2. **Fixtures de pruebas (`tests/conftest.py`)**: fixture generador `app` que ejecuta `application.state.engine.dispose()` al concluir cada caso de prueba.
3. **Script de demostración (`scripts/demo.py`)**: bloque `finally` que libera el motor antes de salir del contexto `tempfile.TemporaryDirectory()`.

---

## 3. Normalización de Saltos de Línea entre Windows 11 y Contenedores Linux

Para evitar errores al construir imágenes Docker Linux desde un checkout en Windows 11 (donde Git suele convertir archivos a `CRLF`), el archivo [`.gitattributes`](../.gitattributes) fija explícitamente:

- `LF` para `Dockerfile`, archivos Python (`*.py`), configuraciones (`*.toml`, `*.yml`, `*.json`), documentación (`*.md`) y plantillas web (`*.html`).
- `CRLF` únicamente para scripts nativos de Windows (`*.ps1`, `*.bat`, `*.cmd`).
