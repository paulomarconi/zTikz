# translations.py — Simple dictionary-based UI localization for zTikz
#
# Usage:
#   from translations import tr, set_language
#
#   set_language("Español")       # Switch to Spanish
#   print(tr("File"))             # -> "Archivo"
#   print(tr("New"))              # -> "Nuevo"
#
#   set_language("English")       # Switch back to English
#   print(tr("File"))             # -> "File"
#
# If a key is missing from the active language, the English fallback (the key itself) is returned.

_current_language = "English"

TRANSLATIONS = {
    "English": {},  # English is the fallback — keys ARE the English strings
    "Español": {
        # ── Menu bar ──
        "File": "Archivo",
        "Edit": "Editar",
        "View": "Ver",
        "Compilation": "Compilación",
        "Settings": "Configuración",
        "Help": "Ayuda",

        # ── File menu ──
        "New": "Nuevo",
        "Open": "Abrir",
        "Save": "Guardar",
        "Save As...": "Guardar como...",
        "Export": "Exportar",
        "Exit": "Salir",

        # ── Edit menu ──
        "Undo": "Deshacer",
        "Redo": "Rehacer",
        "Cut": "Cortar",
        "Copy": "Copiar",
        "Paste": "Pegar",
        "Find and Replace": "Buscar y Reemplazar",
        "Find Next": "Buscar siguiente",
        "Comment/Uncomment": "Comentar/Descomentar",

        # ── View menu ──
        "Show PDF in external viewer": "Mostrar PDF en visor externo",
        "Word Wrap": "Ajuste de línea",

        # ── Compilation menu ──
        "Compile": "Compilar",
        "Abort": "Abortar",
        "Auto compilation on code change": "Compilación automática al cambiar código",
        "Re-compile the Snippets thumbnails": "Recompilar miniaturas de Snippets",

        # ── Settings dialog ──
        "General": "General",
        "Path to pdfLaTeX:": "Ruta a pdfLaTeX:",
        "Path to external PDF viewer:": "Ruta al visor de PDF externo:",
        "Browse...": "Examinar...",
        "Reset Default": "Restablecer predeterminado",
        "Check for updates on startup": "Buscar actualizaciones al iniciar",
        "Language:": "Idioma:",
        "OK": "Aceptar",
        "Cancel": "Cancelar",

        # ── Help menu ──
        "Check for Updates": "Buscar actualizaciones",
        "About": "Acerca de",

        # ── About dialog ──
        "About zTikz": "Acerca de zTikz",
        "Version:": "Versión:",
        "Author:": "Autor:",
        "Website:": "Sitio web:",
        "Key Libraries:": "Librerías principales:",
        "GUI framework": "Marco de interfaz gráfica",
        "TikZ code parsing": "Análisis de código TikZ",
        "LaTeX compilation": "Compilación LaTeX",
        "PDF to PNG rendering": "Renderizado de PDF a PNG",
        "Runtime": "Entorno de ejecución",

        # ── Find dialog ──
        "Find:": "Buscar:",
        "Replace:": "Reemplazar:",
        "Next": "Siguiente",
        "Previous": "Anterior",
        "Replace": "Reemplazar",
        "Replace All": "Reemplazar todo",

        # ── Toolbar tooltips ──
        "New": "Nuevo",
        "Open": "Abrir",
        "Save": "Guardar",
        "Export": "Exportar",
        "Compile": "Compilar",
        "Cancel/Abort compilation in case something goes wrong": "Cancelar/Abortar compilación en caso de error",
        "Auto compilation on code change": "Compilación automática al cambiar código",
        "Show PDF in external viewer": "Mostrar PDF en visor externo",
        "Toggle the editable overlay layer on top of the compiled preview": "Activar/desactivar la capa editable sobre la vista previa compilada",
        "Show/hide canvas grid": "Mostrar/ocultar cuadrícula del lienzo",
        "Show/hide reference points": "Mostrar/ocultar puntos de referencia",
        "Edit": "Editar",
        "Path Tool (double-click to finish)": "Herramienta de trazado (doble clic para terminar)",
        "Smooth Curve (double-click to finish)": "Curva suave (doble clic para terminar)",
        "Draw Rectangle": "Dibujar rectángulo",
        "Draw Circle": "Dibujar círculo",
        "Draw Ellipse": "Dibujar elipse",
        "Draw Arc": "Dibujar arco",

        # ── File navigation ──
        "Back": "Atrás",
        "Forward": "Adelante",
        "Up": "Arriba",
        "Refresh": "Actualizar",

        # ── Status / Output messages ──
        "No compiled PDF found. Compile first.": "No se encontró PDF compilado. Compile primero.",
        "Re-compiling snippet thumbnails...": "Recompilando miniaturas de snippets...",
        "zTikz loaded. Ready to compile.": "zTikz cargado. Listo para compilar.",
        "Compiling...": "Compilando...",
        "Compilation successful.": "Compilación exitosa.",
        "Compilation failed.": "Error de compilación.",
        "Could not save the file": "No se pudo guardar el archivo",
        "Your text is still open in zTikz. Use Save As to save it somewhere else.": "Su texto sigue abierto en zTikz. Use Guardar como para guardarlo en otro lugar.",
        "Unexpected error. Your text is still here, but saving it now is a good idea.": "Error inesperado. Su texto sigue aquí, pero conviene guardarlo ahora.",
        "Compilation timed out.": "Tiempo de compilación agotado.",
        "Compilation cancelled by user.": "Compilación cancelada por el usuario.",
        "Temporary files located at:": "Archivos temporales ubicados en:",
        "tex file:": "Archivo tex:",
        "pdf file:": "Archivo pdf:",

        # ── Left Panel ──
        "Files": "Archivos",
        "Snippets": "Snippets",
        "Preamble": "Preámbulo",
        "Filter:": "Filtro:",

        # ── Messages and dialogs ──
        "Canvas overlay: line {line} could not be fully interpreted, so shapes there may not be editable on the canvas.": "Capa editable: la línea {line} no se pudo interpretar por completo, por lo que sus figuras podrían no ser editables en el lienzo.",
        "(+{count} more)": "(+{count} más)",
        "Compiled with errors (showing partial output).": "Compilado con errores (se muestra el resultado parcial).",
        "Could not open the PDF:": "No se pudo abrir el PDF:",
        "Could not open the file:": "No se pudo abrir el archivo:",
        "Could not precompile the preamble; compiling without the format cache.": "No se pudo precompilar el preámbulo; se compila sin la caché de formato.",
        "Could not read the default preamble:": "No se pudo leer el preámbulo predeterminado:",
        "Could not save the preamble:": "No se pudo guardar el preámbulo:",
        "Could not start pdflatex:": "No se pudo iniciar pdflatex:",
        "Could not start the PDF viewer set in Settings; using the system default:": "No se pudo iniciar el visor de PDF elegido en Configuración; se usa el predeterminado del sistema:",
        "Could not write the temporary file:": "No se pudo escribir el archivo temporal:",
        "Error parsing TikZ:": "Error al analizar el código TikZ:",
        "Log file:": "Archivo de registro:",
        "Export failed:": "Error al exportar:",
        "Exported to:": "Exportado a:",
        "No image to export. Compile first.": "No hay imagen para exportar. Compile primero.",
        "Snippet thumbnails can only be regenerated when running from source.": "Las miniaturas de snippets solo se pueden regenerar al ejecutar desde el código fuente.",
        "pdflatex was not found at the path set in Settings:": "No se encontró pdflatex en la ruta indicada en Configuración:",
        "pdflatex was not found. Install a TeX distribution (TeX Live, MiKTeX or MacTeX) or set the path to pdflatex in Settings.": "No se encontró pdflatex. Instale una distribución de TeX (TeX Live, MiKTeX o MacTeX) o indique la ruta a pdflatex en Configuración.",
        "Preview will appear here": "La vista previa aparecerá aquí",
        "Failed to load image.": "No se pudo cargar la imagen.",
        "New TikZ file": "Nuevo archivo TikZ",
        "Save Changes?": "¿Guardar los cambios?",
        "Do you want to save the current document before continuing?": "¿Desea guardar el documento actual antes de continuar?",
        "Open File": "Abrir archivo",
        "Save File As": "Guardar archivo como",
        "Save Image": "Guardar imagen",
        "TikZ/TeX Files": "Archivos TikZ/TeX",
        "All Files": "Todos los archivos",
        "Select the pdfLaTeX program": "Seleccione el programa pdfLaTeX",
        "Select the PDF viewer program": "Seleccione el visor de PDF",
        "Search...": "Buscar...",
        "Replace with...": "Reemplazar con...",
        "Empty = system default viewer": "Vacío = visor predeterminado del sistema",
        "Theme": "Tema",
        "Light mode": "Modo claro",
        "Dark mode": "Modo oscuro",
        "Theme Changed": "Tema cambiado",
        "The theme has been changed. Please restart the application for all icons to update.": "Se cambió el tema. Reinicie la aplicación para actualizar todos los iconos.",
        "Save Preamble": "Guardar preámbulo",
        "Restore Preamble": "Restaurar preámbulo",
        "Cartesian grid": "Cuadrícula cartesiana",
        "Polar grid angle": "Ángulo de cuadrícula polar",
        "Zoom": "Zoom",
        "You have the latest version ({version}).": "Tiene la última versión ({version}).",
        "No version has been published yet. You have version {version}.": "Todavía no se publicó ninguna versión. Tiene la versión {version}.",
        "Could not check for updates:": "No se pudo buscar actualizaciones:",
        "zTikz {latest} is available. You have version {version}.": "zTikz {latest} está disponible. Tiene la versión {version}.",
        "Open download page": "Abrir página de descarga",
        "Skip this version": "Omitir esta versión",
        "Later": "Más tarde",

        # ── Snippet categories ──
        "Arrow Styles": "Estilos de flecha",
        "Colors": "Colores",
        "Line Styles": "Estilos de línea",
        "Shapes and Nodes": "Formas y nodos",
        "Circuit Diagrams (circuitikz)": "Circuitos (circuitikz)",
        "Paths and Coordinates": "Trazados y coordenadas",
        "Trees": "Árboles",
        "Matrices": "Matrices",
        "Graphs": "Grafos",
        "Plotting": "Gráficas",
        "Decorations": "Decoraciones",
        "Scopes and Transformations": "Ámbitos y transformaciones",
        "Layers": "Capas",
        "Effects": "Efectos",
        "Mindmaps": "Mapas mentales",
        "pgfplots": "pgfplots",
        "Automata": "Autómatas",
        "Entity-Relationship (ER)": "Entidad-relación (ER)",
        "Edge Labels": "Etiquetas de aristas",
        "Control Systems": "Sistemas de control",
    },
}


def set_language(lang: str):
    """Set the active UI language."""
    global _current_language
    _current_language = lang


def get_language() -> str:
    """Return the current UI language."""
    return _current_language


def tr(key: str) -> str:
    """Translate *key* to the active language. Returns *key* unchanged if no translation exists."""
    if _current_language == "English":
        return key
    return TRANSLATIONS.get(_current_language, {}).get(key, key)


_qt_translator = None


def translate_qt(app):
    """Put Qt's own texts (the buttons of message boxes, for instance) in the active language."""
    global _qt_translator
    from PyQt6.QtCore import QLibraryInfo, QTranslator
    if app is None:
        return
    if _qt_translator is not None:
        app.removeTranslator(_qt_translator)
        _qt_translator = None
    if _current_language == "Español":
        translator = QTranslator()
        if translator.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(translator)
            _qt_translator = translator
