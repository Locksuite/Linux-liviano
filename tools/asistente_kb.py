#!/usr/bin/env python3
"""Base de conocimiento, léxico español/rioplatense y catálogo de apps para el Asistente Local.

Separado de `asistente_core.py` para mantener el código modular, legible y de 0 MB en reposo
(solo biblioteca estándar de Python).
"""

from __future__ import annotations

from typing import Any

WINDOWS_SHORTCUTS_TEXT = "\n".join(
    [
        "Win / Ctrl+Esc  → Abrir Menú Inicio con buscador",
        "Win + A         → Abrir este Asistente Local",
        "Win + U         → Abrir Centro de Utilidades (todas las apps)",
        "Win + E         → Explorador de archivos (Thunar)",
        "Win + I         → Configuración del sistema",
        "Win + F         → Buscador instantáneo por nombre (FSearch)",
        "Win + S         → Buscador dentro de archivos y duplicados",
        "Win + V         → Historial del portapapeles",
        "Win + .         → Selector de emojis y símbolos (✓ → ₪ €)",
        "Win + Shift + T → Extraer texto de la pantalla (OCR)",
        "Win + Alt + T   → Activar o desactivar Touchpad",
        "Win + L         → Bloquear pantalla",
        "Win + D         → Mostrar u ocultar escritorio",
        "Win + Flechas   → Acoplar ventana (Aero Snap)",
        "Win + +         → Lupa de pantalla (xzoom)",
        "Impr Pant       → Captura de pantalla (Shift para zona)",
        "Alt + Espacio   → Lanzador rápido de aplicaciones",
        "Ctrl+Shift+Esc  → Administrador de tareas (ver o cerrar apps)",
    ]
)

# Extensiones de archivo comunes para NO confundir nombres de archivo con dominios web
FILE_EXTENSIONS_NOT_DOMAINS: frozenset[str] = frozenset(
    {
        "pdf",
        "txt",
        "doc",
        "docx",
        "odt",
        "rtf",
        "xls",
        "xlsx",
        "ods",
        "csv",
        "ppt",
        "pptx",
        "odp",
        "epub",
        "djvu",
        "png",
        "jpg",
        "jpeg",
        "webp",
        "gif",
        "bmp",
        "svg",
        "tiff",
        "heic",
        "mp4",
        "mkv",
        "avi",
        "mov",
        "webm",
        "flv",
        "wmv",
        "mp3",
        "wav",
        "flac",
        "ogg",
        "m4a",
        "aac",
        "opus",
        "zip",
        "rar",
        "7z",
        "tar",
        "gz",
        "xz",
        "bz2",
        "deb",
        "iso",
        "img",
        "exe",
        "msi",
        "py",
        "sh",
        "js",
        "ts",
        "css",
        "json",
        "xml",
        "yaml",
        "yml",
        "sql",
        "md",
        "log",
        "ini",
        "conf",
        "cfg",
        "html",
        "htm",
        "part",
        "tmp",
        "bak",
        "db",
        "sqlite",
    }
)

# Normalización de voseo argentino, imperativos y pronombres enclíticos a forma canónica
ENCLITIC_VERBS: dict[str, str] = {
    "abri": "abrir",
    "abre": "abrir",
    "abrime": "abrir",
    "abrile": "abrir",
    "abrilo": "abrir",
    "abrila": "abrir",
    "busca": "buscar",
    "busco": "buscar",
    "buscame": "buscar",
    "buscale": "buscar",
    "buscalo": "buscar",
    "buscala": "buscar",
    "pone": "poner",
    "pon": "poner",
    "poneme": "poner",
    "ponele": "poner",
    "ponelo": "poner",
    "ponela": "poner",
    "cambia": "cambiar",
    "cambiame": "cambiar",
    "cambiale": "cambiar",
    "cambialo": "cambiar",
    "subi": "subir",
    "sube": "subir",
    "subime": "subir",
    "subile": "subir",
    "subilo": "subir",
    "baja": "bajar",
    "bajame": "bajar",
    "bajale": "bajar",
    "bajalo": "bajar",
    "prende": "encender",
    "prendeme": "encender",
    "prendelo": "encender",
    "enciende": "encender",
    "enciendeme": "encender",
    "encende": "encender",
    "activa": "activar",
    "activame": "activar",
    "activalo": "activar",
    "apaga": "apagar",
    "apagame": "apagar",
    "apagalo": "apagar",
    "desactiva": "desactivar",
    "desactivame": "desactivar",
    "desactivalo": "desactivar",
    "saca": "sacar",
    "sacame": "sacar",
    "sacale": "sacar",
    "sacalo": "sacar",
    "quita": "quitar",
    "quitame": "quitar",
    "quitale": "quitar",
    "pasa": "pasar",
    "pasame": "pasar",
    "pasale": "pasar",
    "pasalo": "pasar",
    "ordena": "ordenar",
    "ordename": "ordenar",
    "ordenalo": "ordenar",
    "ordenalos": "ordenar",
    "ordenamela": "ordenar",
    "ordenamelas": "ordenar",
    "organiza": "organizar",
    "organizame": "organizar",
    "organizalo": "organizar",
    "borra": "borrar",
    "borrame": "borrar",
    "borralo": "borrar",
    "elimina": "eliminar",
    "eliminame": "eliminar",
    "mostra": "mostrar",
    "mostrame": "mostrar",
    "muestra": "mostrar",
    "muestrame": "mostrar",
    "deci": "decir",
    "decime": "decir",
    "dime": "decir",
    "cerra": "cerrar",
    "cerrame": "cerrar",
    "cerralo": "cerrar",
    "cierra": "cerrar",
    "mata": "matar",
    "matame": "matar",
    "guarda": "guardar",
    "guardame": "guardar",
    "guardalo": "guardar",
    "anota": "anotar",
    "anotame": "anotar",
    "anotalo": "anotar",
    "resumi": "resumir",
    "resumime": "resumir",
    "resumilo": "resumir",
    "converti": "convertir",
    "convertime": "convertir",
    "convertilo": "convertir",
    "achica": "achicar",
    "achicame": "achicar",
    "achicalo": "achicar",
    "comprimi": "comprimir",
    "comprimime": "comprimir",
    "comprimilo": "comprimir",
    "uni": "unir",
    "unime": "unir",
    "unilos": "unir",
    "junta": "juntar",
    "juntame": "juntar",
    "juntalos": "juntar",
    "limpia": "limpiar",
    "limpiame": "limpiar",
    "limpialo": "limpiar",
    "copia": "copiar",
    "copiame": "copiar",
    "copialo": "copiar",
    "arregla": "arreglar",
    "arreglame": "arreglar",
    "arreglalo": "arreglar",
    "repara": "reparar",
    "reparame": "reparar",
    "revisa": "revisar",
    "revisame": "revisar",
    "fijate": "revisar",
    "chequea": "revisar",
    "chequeame": "revisar",
    "recupera": "recuperar",
    "recuperame": "recuperar",
    "instala": "instalar",
    "instalame": "instalar",
    "instalarme": "instalar",
    "formatea": "formatear",
    "formateame": "formatear",
    "descomprimi": "descomprimir",
    "descomprimime": "descomprimir",
    "extrae": "extraer",
    "extraeme": "extraer",
    "expulsa": "expulsar",
    "expulsame": "expulsar",
    "crea": "crear",
    "creame": "crear",
    "genera": "generar",
    "generame": "generar",
    "avisa": "avisar",
    "avisame": "avisar",
    "recorda": "recordar",
    "recordame": "recordar",
    "acordate": "recordar",
    "conecta": "conectar",
    "conectame": "conectar",
    "desconecta": "desconectar",
    "desconectame": "desconectar",
    "silencia": "silenciar",
    "silenciame": "silenciar",
    "mutea": "silenciar",
    "muteame": "silenciar",
    "bloquea": "bloquear",
    "bloqueame": "bloquear",
    "desbloquea": "desbloquear",
    "desbloqueame": "desbloquear",
    "habilita": "habilitar",
    "habilitame": "habilitar",
    "permiti": "permitir",
    "permitime": "permitir",
    "escanea": "escanear",
    "escaneame": "escanear",
    "imprimi": "imprimir",
    "imprimime": "imprimir",
    "graba": "grabar",
    "grabame": "grabar",
    "firma": "firmar",
    "firmame": "firmar",
    "rota": "rotar",
    "rotame": "rotar",
    "dividi": "dividir",
    "dividime": "dividir",
    "compara": "comparar",
    "comparame": "comparar",
    "renombra": "renombrar",
    "renombrame": "renombrar",
    "escribi": "escribir",
    "escribime": "escribir",
    "ejecuta": "ejecutar",
    "ejecutame": "ejecutar",
    "inicia": "iniciar",
    "lanza": "lanzar",
    "proba": "probar",
    "probame": "probar",
    "verifica": "verificar",
    "verificame": "verificar",
    "conta": "contar",
    "contame": "contar",
    "encontra": "encontrar",
    "encontrame": "encontrar",
    "volve": "volver",
}

# Correcciones de errores de tipeo frecuentes y sinónimos coloquiales
TYPO_AND_SYNONYM_MAP: dict[str, str] = {
    # Red / Wi-Fi / Bluetooth
    "wiffi": "wifi",
    "wyfi": "wifi",
    "wi-fi": "wifi",
    "wif": "wifi",
    "inet": "internet",
    "internt": "internet",
    "bluethoot": "bluetooth",
    "blutooth": "bluetooth",
    "blutut": "bluetooth",
    "blutud": "bluetooth",
    "bluetoth": "bluetooth",
    "bluetoo": "bluetooth",
    "bt": "bluetooth",
    "hotspot": "wifi",
    "auris": "auriculares",
    "auricular": "auriculares",
    # Office / Archivos / Apps
    "exel": "excel",
    "ecsel": "excel",
    "excell": "excel",
    "guord": "word",
    "wrod": "word",
    "pwpt": "powerpoint",
    "pwp": "powerpoint",
    "powerpnt": "powerpoint",
    "pfd": "pdf",
    "pdfs": "pdf",
    "pdff": "pdf",
    "archibo": "archivo",
    "archibos": "archivos",
    "archvo": "archivo",
    "archvos": "archivos",
    "imajen": "imagen",
    "imajenes": "imagenes",
    "fotografia": "foto",
    "fotografias": "fotos",
    "capturas": "captura",
    "pantallazo": "captura",
    "screenshot": "captura",
    "firefok": "firefox",
    "firefo": "firefox",
    "mozila": "firefox",
    "mozilla": "firefox",
    "explorador": "thunar",
    "carpeta": "carpeta",
    "carpetas": "carpetas",
    "watsap": "whatsapp",
    "wasap": "whatsapp",
    "wsp": "whatsapp",
    "calc": "calculadora",
    "calcu": "calculadora",
    "calculador": "calculadora",
    "notepad": "mousepad",
    "bloc": "mousepad",
    "paint": "mtpaint",
    "dibujar": "dibujo",
    "gamil": "gmail",
    "gmal": "gmail",
    "corre": "correo",
    "merca": "mercadopago",
    "mp": "mercadopago",
    "ml": "mercadolibre",
    "afip": "arca",
    "gdocs": "docs",
    "gdrive": "drive",
    "gfotos": "fotos",
    "gkeep": "keep",
    "gmeet": "meet",
    "gcal": "calendar",
    # Hardware / Pantalla / Periféricos
    "pantaya": "pantalla",
    "pantala": "pantalla",
    "teclao": "teclado",
    "tecldo": "teclado",
    "maus": "mouse",
    "mause": "mouse",
    "raton": "mouse",
    "ratonsito": "mouse",
    "imprecsora": "impresora",
    "inpresora": "impresora",
    "impresra": "impresora",
    "impresor": "impresora",
    "scaner": "escaner",
    "scanner": "escaner",
    "escanerr": "escaner",
    "webcam": "camara",
    "web-cam": "camara",
    "cam": "camara",
    "pendraiv": "usb",
    "pendrive": "usb",
    "pendrives": "usb",
    "pen": "usb",
    "flashdrive": "usb",
    "dvd": "dvd",
    "bluray": "dvd",
    "compu": "pc",
    "computadora": "pc",
    "computador": "pc",
    "notebook": "pc",
    "laptop": "pc",
    "netbook": "pc",
    "maquina": "pc",
    "equipo": "pc",
    "ordenador": "pc",
    "touch": "touchpad",
    "trackpad": "touchpad",
    "pad": "touchpad",
    "bat": "bateria",
    "pila": "bateria",
    "baterya": "bateria",
    "temp": "temperatura",
    "caliente": "temperatura",
    "calienta": "temperatura",
    "hirviendo": "temperatura",
    # Rendimiento / Estado
    "tildo": "lenta",
    "tildada": "lenta",
    "tildado": "lenta",
    "colgo": "lenta",
    "colgada": "lenta",
    "colgado": "lenta",
    "trabo": "lenta",
    "trabada": "lenta",
    "trabado": "lenta",
    "laguea": "lenta",
    "lag": "lenta",
    "congelada": "lenta",
    "congelado": "lenta",
    "lentisima": "lenta",
    "lentisimo": "lenta",
    "despacio": "lenta",
    "pesada": "pesado",
    # Audio
    "mudo": "silenciar",
    "mute": "silenciar",
    "mutear": "silenciar",
    "callar": "silenciar",
    "parlante": "sonido",
    "parlantes": "sonido",
    "altavoz": "sonido",
    "altavoces": "sonido",
    "bocina": "sonido",
    "bocinas": "sonido",
    "vol": "volumen",
    # Archivos / Basura / Claves / Apariencia
    "basura": "papelera",
    "tacho": "papelera",
    "cesto": "papelera",
    "contrasenas": "contrasena",
    "clave": "contrasena",
    "claves": "contrasena",
    "pasword": "contrasena",
    "password": "contrasena",
    "pass": "contrasena",
    "pwd": "contrasena",
    "chiquita": "chica",
    "chiquito": "chico",
    "diminuta": "chica",
    "pequena": "chica",
    "pequeno": "chico",
    "oscura": "oscuro",
    "nocturno": "oscuro",
    "negro": "oscuro",
    "blanca": "blanco",
    "diurno": "claro",
    "descargaz": "descargas",
    "bajada": "descargas",
    "bajadas": "descargas",
    "downloads": "descargas",
    "escritorios": "escritorio",
    "desktop": "escritorio",
    "document": "documentos",
    "documents": "documentos",
    "imágenes": "imagenes",
    "timer": "temporizador",
    "cronometro": "temporizador",
    "alarma": "temporizador",
    # Judío / Hebreo / Zmanim
    "shabbat": "shabat",
    "shabbes": "shabat",
    "sabado": "shabat",
    "shkiya": "shkia",
    "shkiah": "shkia",
    "shkía": "shkia",
    "atardecer": "shkia",
    "ocaso": "shkia",
    "hanetz": "netz",
    "amanecer": "netz",
    "tzet": "tzeit",
    "tset": "tzeit",
    "havdala": "havdala",
    "habdala": "havdala",
    "pesach": "pesaj",
    "pessaj": "pesaj",
    "januka": "januca",
    "chanukah": "januca",
    "hanukkah": "januca",
    "janukkah": "januca",
    "chanuca": "januca",
    "sukkot": "sucot",
    "sukot": "sucot",
    "succot": "sucot",
    "kippur": "kipur",
    "yomkippur": "kipur",
    "hashanah": "hashana",
    "parashat": "parasha",
    "perasha": "parasha",
    "parsha": "parasha",
    "parashah": "parasha",
    "ivrit": "hebreo",
    "zman": "zmanim",
    "jabad": "hebreo",
    "hebcal": "hebcal",
    # Misc
    "win": "windows",
    "wndows": "windows",
    "windos": "windows",
    "atajo": "atajos",
    "tecla": "teclas",
    "shortcut": "atajos",
    "shortcuts": "atajos",
    "wlist": "whitelist",
    "withelist": "whitelist",
    "locksuit": "locksuite",
    "loksuite": "locksuite",
    "qr": "qr",
    "codigos": "codigo",
    "deshacer": "deshacer",
    "deshace": "deshacer",
    "revertir": "deshacer",
    "revierte": "deshacer",
}

# Expansión semántica para recuperación híbrida en la KB
CONCEPT_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "usb": ("pendrive", "ntfs", "exfat", "fat32", "montar", "expulsar", "udisks2"),
    "windows": ("atajos", "exe", "freeoffice", "thunar", "panel", "equivalencia", "c"),
    "lenta": ("ram", "zram", "earlyoom", "tareas", "bfq", "hdd", "temperatura"),
    "pagina": ("whitelist", "locksuite", "squid", "bloqueada", "cdn"),
    "internet": ("whitelist", "locksuite", "squid", "wifi", "red", "bloqueada"),
    "pdf": ("pdfarranger", "xournalpp", "qpdf", "ocrmypdf", "unir", "comprimir", "firmar"),
    "bateria": ("tlp", "brillo", "wifi", "bluetooth", "ahorro", "energia", "temperatura"),
    "hebreo": ("calendario", "zmanim", "teclado", "il", "cp1255", "hunspell"),
    "disco": ("hdd", "bfq", "smart", "baobab", "limpiar", "espacio", "ntfs", "timeshift"),
    "teclado": ("latam", "il", "hebreo", "atajos", "enie", "arroba"),
    "sonido": ("volumen", "audio", "pipewire", "auriculares", "parlantes", "silenciar"),
    "foto": ("imagen", "achicar", "redimensionar", "ocr", "exif", "metadatos", "mtpaint"),
    "video": ("comprimir", "mp3", "mpv", "celluloid", "ffmpeg", "grabar"),
    "respaldo": ("backup", "timeshift", "grsync", "restaurar", "copia"),
    "seguridad": ("root", "sudo", "pkexec", "grub", "keepassxc", "whitelist", "sha256"),
    "celular": ("android", "iphone", "wifi", "qr", "quickshare", "localsend"),
    "cd": ("dvd", "xfburn", "udf", "audio", "celluloid", "eject", "expulsar"),
}

# Catálogo curado de 50+ recetas / guías (mantiene intactos los 21 IDs originales)
CURATED_RECIPES: list[dict[str, Any]] = [
    # --- 21 recetas originales (IDs preservados) ---
    {
        "id": "mouse_config",
        "title": "Mejorar mouse, sensibilidad, velocidad, rueda o doble clic",
        "keywords": "mouse raton puntero cursor sensibilidad velocidad rapidez rueda scroll doble clic touchpad",
        "body": (
            "Abrí 'Configurar Mouse y Touchpad' (Inicio o Centro de Utilidades) para elegir "
            "perfiles rápidos (Windows Clásico, Más Rápido, Extra Rápido, Precisión), ajustar "
            "velocidad libinput, perfil sin aceleración, rueda, doble clic y tamaño del cursor."
        ),
        "actions": [("Abrir Configurar Mouse", "run_cmd", {"cmd": ["config-mouse"]})],
    },
    {
        "id": "usb_optical",
        "title": "Usar pendrives USB y discos CD/DVD sin problemas",
        "keywords": "pendrive usb cd dvd lector expulsar montar exfat fat32 ntfs disco externo",
        "body": (
            "• Pendrives USB (FAT32, NTFS, exFAT): se montan y abren automáticamente al conectarlos. "
            "Para quitarlos de forma segura usá clic derecho → Expulsar en Thunar o el escritorio.\n"
            "• CD/DVD de datos, audio o video: se reconocen con udisks2/gvfs y se reproducen con Celluloid "
            "(cdda:// o dvd://). Los DVDs comerciales cifrados con CSS requieren instalar libdvdcss2 por separado."
        ),
        "actions": [
            ("Abrir Rescate y Discos", "run_cmd", {"cmd": ["rescate-discos"]}),
            ("Abrir Explorador (Thunar)", "run_cmd", {"cmd": ["thunar"]}),
        ],
    },
    {
        "id": "ocr",
        "title": "Extraer texto de una imagen o pantalla (OCR offline)",
        "keywords": "ocr foto imagen captura texto copiar pantalla tesseract",
        "body": (
            "Presioná Win + Shift + T y seleccioná el área de la pantalla: el texto se "
            "copia automáticamente al portapapeles sin internet.\n"
            "También podés hacer clic derecho sobre una imagen o PDF en Thunar → Extraer texto (OCR)."
        ),
        "actions": [("Ejecutar OCR ahora", "run_cmd", {"cmd": ["ocr-captura", "--region"]})],
    },
    {
        "id": "whitelist",
        "title": "Permitir un sitio web o reparar una página que carga rota",
        "keywords": "internet pagina bloqueada lista blanca locksuite whitelist cdn fotos estilos squid",
        "body": (
            "1. Abrí Inicio → LockSuite — Gestor de Lista Blanca (pedirá la contraseña root).\n"
            "2. En Configuración → Aplicaciones y Dominios podés activar 26 servicios en 1 clic (Gmail, Drive, Docs, Zoom, Emess, Mercado Pago, etc.).\n"
            "3. Si un sitio aprobado carga sin fotos o roto, entrá a Configuración → Últimos Dominios Bloqueados, "
            "filtrá por 'Últimos 30 seg' y permití el dominio CDN faltante."
        ),
        "actions": [("Abrir Gestor de Lista Blanca", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/whitelist-manager"]})],
    },
    {
        "id": "wifi_share",
        "title": "Pasar archivos al celular o a otra PC sin cables",
        "keywords": "celular android iphone pasar archivos wifi qr quickshare localsend sftp cable",
        "body": (
            "Tenés 3 opciones sin gastar RAM en reposo:\n"
            "• Compartir por Wi-Fi (QR): genera un enlace y código QR en la red local sin instalar nada en el celular.\n"
            "• Open QuickShare / LocalSend: desde Inicio o clic derecho en Thunar.\n"
            "• SSH/SFTP en LAN: copiá el comando sftp usuario@IP desde Estado del Sistema."
        ),
        "actions": [
            ("Abrir Compartir por Wi-Fi (QR)", "run_cmd", {"cmd": ["compartir-wifi"]}),
            ("Ver mi IP y SFTP", "prefill_query", {"query": "mi ip"}),
        ],
    },
    {
        "id": "pdf_tools",
        "title": "Unir, dividir, rotar o comprimir PDFs offline",
        "keywords": "pdf unir juntar dividir rotar comprimir liviano achicar paginas pdfarranger",
        "body": (
            "• Para reordenar, rotar o quitar páginas: abrí PDF Arranger desde Inicio.\n"
            "• Para unir varios PDFs o comprimir uno pesado: seleccionalos en Thunar → clic derecho → "
            "'Unir PDFs seleccionados' o 'Comprimir PDF (liviano)'."
        ),
        "actions": [("Abrir PDF Arranger", "run_cmd", {"cmd": ["pdfarranger"]})],
    },
    {
        "id": "media_tools",
        "title": "Achicar fotos, extraer MP3 o comprimir videos",
        "keywords": "imagen foto achicar redimensionar video comprimir audio mp3 ffmpeg thunar",
        "body": (
            "Hacé clic derecho sobre cualquier imagen o video en el explorador Thunar:\n"
            "• Imágenes: Redimensionar o convertir formato (JPG/PNG/WebP).\n"
            "• Videos: Extraer audio (MP3) o Comprimir video para enviar."
        ),
        "actions": [("Abrir carpeta personal en Thunar", "open_folder", {"path": "~"})],
    },
    {
        "id": "shortcuts",
        "title": "Atajos de teclado estilo Windows",
        "keywords": "atajos teclado windows teclas rapido win snap captura lupa emojis",
        "body": WINDOWS_SHORTCUTS_TEXT,
        "actions": [("Abrir Selector de Emojis/Símbolos", "run_cmd", {"cmd": ["selector-simbolos"]})],
    },
    {
        "id": "backup",
        "title": "Crear un punto de restauración manual (Timeshift) o revisar disco",
        "keywords": "respaldo backup restaurar timeshift smart disco salud limpiar espacio",
        "body": (
            "Antes de un cambio grande en el sistema abrí Timeshift desde Inicio (pide clave root) "
            "y tocá Crear. No hace copias automáticas para no consumir RAM ni llenar el disco.\n"
            "Para ver salud S.M.A.R.T. o liberar caché del sistema abrí Estado del Sistema."
        ),
        "actions": [
            ("Abrir Estado del Sistema", "run_cmd", {"cmd": ["estado-sistema"]}),
            ("Ver archivos más pesados", "prefill_query", {"query": "archivos mas pesados"}),
        ],
    },
    {
        "id": "custom_apps",
        "title": "Crear tus propios programas livianos en ~/mis-apps/",
        "keywords": "programar app propia crear python tkinter ia mis-apps",
        "body": (
            "Podés crear apps livianas en Python Tkinter o web local (127.0.0.1) sin usar root ni Electron:\n"
            "Ejecutá en terminal: ~/mis-apps/crear-app.sh mi-programa\n"
            "Consultá ~/mis-apps/GUIA_IA.md para ver las plantillas recomendadas."
        ),
        "actions": [("Abrir carpeta ~/mis-apps", "open_folder", {"path": "~/mis-apps"})],
    },
    {
        "id": "compare_convert",
        "title": "Comparar archivos (Meld) y convertir documentos (Pandoc)",
        "keywords": "comparar diferencias meld convertir word docx odt epub markdown html pandoc codificacion hebreo",
        "body": (
            "• Comparar 2 archivos o carpetas lado a lado: abrí Meld (o clic derecho en Thunar → Comparar con Meld).\n"
            "• Convertir entre Word (.docx), LibreOffice (.odt), EPUB, HTML y Markdown: abrí Conversor y Herramientas de Archivos."
        ),
        "actions": [
            ("Abrir Conversor de Archivos", "run_cmd", {"cmd": ["herramientas-archivos"]}),
            ("Abrir Meld", "run_cmd", {"cmd": ["meld"]}),
        ],
    },
    {
        "id": "pdf_sign_ocr",
        "title": "Firmar, anotar o hacer buscable un PDF escaneado",
        "keywords": "firmar anotar dibujar pdf xournalpp buscable ocrmypdf proteger contrasena qpdf",
        "body": (
            "• Firmar o escribir encima de un PDF: abrí Xournal++ (o clic derecho en Thunar → Herramientas PDF).\n"
            "• Hacer que un PDF escaneado permita buscar y copiar texto: clic derecho → Hacer PDF buscable (OCRmyPDF).\n"
            "• Proteger con clave o reparar un PDF: Herramientas de Archivos → pestaña PDF."
        ),
        "actions": [
            ("Abrir Xournal++ (Firmar/Anotar)", "run_cmd", {"cmd": ["xournalpp"]}),
            ("Herramientas PDF", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "1"]}),
        ],
    },
    {
        "id": "privacy_mat2",
        "title": "Borrar metadatos ocultos (ubicación/autor) de fotos y PDFs",
        "keywords": "privacidad metadatos exif gps autor limpiar mat2 exiftool",
        "body": (
            "Antes de compartir fotos o documentos podés quitar datos ocultos (GPS, modelo de cámara, autor) con MAT2.\n"
            "En Thunar hacé clic derecho → Convertir y Limpiar → Limpiar metadatos privados."
        ),
        "actions": [("Abrir Limpiador de Metadatos", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "3"]})],
    },
    {
        "id": "hebrew_zmanim",
        "title": "Calendario Hebreo, Parashá y Zmanim 100% offline",
        "keywords": "calendario hebreo fecha hebrea zmanim shabat velas parasha jabad hebcal hdate",
        "body": (
            "Abrí Calendario Hebreo y Zmanim para ver la fecha hebrea del día, festividades, parashá de la semana, "
            "horarios solares (Netz, Shemá, Chatzot, Shkiá, encendido de velas) y conversor de fechas sin internet."
        ),
        "actions": [("Abrir Calendario Hebreo", "run_cmd", {"cmd": ["calendario-hebreo"]})],
    },
    {
        "id": "screen_record",
        "title": "Grabar la pantalla en video offline",
        "keywords": "grabar pantalla video tutorial captura simplescreenrecorder",
        "body": "Usá SimpleScreenRecorder desde Inicio o Centro de Utilidades para grabar pantalla/ventana y audio en MP4 sin internet.",
        "actions": [("Abrir SimpleScreenRecorder", "run_cmd", {"cmd": ["simplescreenrecorder"]})],
    },
    {
        "id": "rescue_disks",
        "title": "Discos, respaldos externos y recuperar archivos borrados",
        "keywords": "recuperar borrados photorec testdisk disco formatear usb booteable grsync respaldo",
        "body": (
            "• Formatear pendrives o grabar ISO: Discos (gnome-disks).\n"
            "• Copiar carpetas a disco externo (solo lo nuevo): Grsync.\n"
            "• Recuperar archivos borrados: abrí Rescate y Discos → PhotoRec."
        ),
        "actions": [("Abrir Centro de Rescate y Discos", "run_cmd", {"cmd": ["rescate-discos"]})],
    },
    {
        "id": "qr_read",
        "title": "Leer códigos QR desde pantalla, foto o cámara",
        "keywords": "leer escanear qr codigo barras zbar camara",
        "body": "Abrí Centro Wi-Fi y QR → pestaña Leer QR para decodificar códigos desde una imagen, recorte de pantalla o cámara web.",
        "actions": [("Abrir Lector de QR", "run_cmd", {"cmd": ["compartir-wifi", "--tab", "2"]})],
    },
    {
        "id": "notes_calc_2fa",
        "title": "Notas tipo OneNote (Zim), Calculadora científica y 2FA offline",
        "keywords": "notas wiki zim onenote calculadora unidades qalculate 2fa totp codigos keepassxc",
        "body": (
            "• Notas organizadas en cuadernos offline: Zim.\n"
            "• Calculadora científica y conversor avanzado: Qalculate!.\n"
            "• Contraseñas y códigos 2FA (TOTP) sin celular: KeePassXC (clic derecho en entrada → TOTP)."
        ),
        "actions": [
            ("Abrir Notas Wiki (Zim)", "run_cmd", {"cmd": ["zim"]}),
            ("Abrir Qalculate!", "run_cmd", {"cmd": ["qalculate-gtk"]}),
            ("Abrir KeePassXC", "run_cmd", {"cmd": ["keepassxc"]}),
        ],
    },
    {
        "id": "offline_debs",
        "title": "Instalar o preparar paquetes .deb sin internet",
        "keywords": "paquetes deb instalar offline apt-offline actualizaciones",
        "body": "Usá Paquetes Sin Internet (.deb) para generar pedidos apt-offline o instalar archivos .deb locales guardados en ~/paquetes-offline/.",
        "actions": [("Abrir Paquetes Offline (.deb)", "run_cmd", {"cmd": ["paquetes-offline"]})],
    },
    {
        "id": "printers_scan",
        "title": "Configurar impresoras, imprimir a PDF o usar el escáner",
        "keywords": "impresora imprimir escaner escanear pdf cups simple-scan wifi",
        "body": (
            "• Impresoras USB o Wi-Fi: abrí Impresoras (system-config-printer).\n"
            "• Guardar cualquier documento como PDF: elegí la impresora virtual 'PDF' al imprimir.\n"
            "• Escanear hojas o fotos: abrí Escáner de Documentos (simple-scan)."
        ),
        "actions": [
            ("Abrir Impresoras", "run_cmd", {"cmd": ["system-config-printer"]}),
            ("Abrir Escáner", "run_cmd", {"cmd": ["simple-scan"]}),
        ],
    },
    {
        "id": "passwords_root",
        "title": "Contraseña de administrador (root) vs bóveda KeePassXC",
        "keywords": "contrasena password clave root admin administrador keepassxc 2fa",
        "body": (
            "• La contraseña secreta de root solo se pide al abrir LockSuite (Lista Blanca), Timeshift o mantenimiento.\n"
            "• Tu usuario diario no tiene sudo para que nadie pueda saltar el filtro de internet.\n"
            "• Para guardar tus claves personales y códigos 2FA sin internet usá KeePassXC."
        ),
        "actions": [("Abrir KeePassXC", "run_cmd", {"cmd": ["keepassxc"]})],
    },
    # --- Equivalencias Windows -> Linux Liviano ---
    {
        "id": "win_c_drive",
        "title": "¿Dónde está el disco C:, Escritorio y Mis Documentos?",
        "keywords": "windows disco c mis documentos explorador carpeta personal home rutas",
        "body": (
            "En Linux no hay letras C: ni D:. Tu carpeta personal (~) reúne Escritorio, Descargas, Documentos, Imágenes, Videos y Música. "
            "Los pendrives y discos externos aparecen en el panel izquierdo de Thunar."
        ),
        "actions": [("Abrir carpeta personal", "open_folder", {"path": "~"})],
    },
    {
        "id": "win_exe_apps",
        "title": "¿Cómo instalar programas? (Sin archivos .exe)",
        "keywords": "exe msi instalar programas aplicaciones windows setup deb apt",
        "body": (
            "Los instaladores .exe de Windows no corren de forma nativa. En Debian usás paquetes .deb seguros "
            "(desde Paquetes Offline o con clave root), y tus propios programas livianos van en ~/mis-apps/ sin usar Electron ni Snap."
        ),
        "actions": [
            ("Abrir Paquetes Offline (.deb)", "run_cmd", {"cmd": ["paquetes-offline"]}),
            ("Ver Centro de Utilidades", "run_cmd", {"cmd": ["centro-utilidades"]}),
        ],
    },
    {
        "id": "win_ctrl_alt_del",
        "title": "Equivalente a Ctrl+Alt+Supr y Administrador de Tareas",
        "keywords": "ctrl alt supr del administrador tareas cerrar programa trabado congelado",
        "body": (
            "Presioná Ctrl + Shift + Esc (o Ctrl + Alt + Supr) para abrir el Administrador de Tareas y ver cuánta RAM o CPU usa cada programa. "
            "Para cerrar a la fuerza una ventana congelada podés usar xkill."
        ),
        "actions": [
            ("Abrir Administrador de Tareas", "run_cmd", {"cmd": ["xfce4-taskmanager"]}),
            ("Cerrar ventana trabada (xkill)", "session_action", {"action": "xkill"}),
        ],
    },
    {
        "id": "win_taskbar_snap",
        "title": "Barra estilo Windows, Aero Snap y mostrar escritorio",
        "keywords": "barra tareas menu inicio acoplar ventanas mitad pantalla aero snap win d",
        "body": (
            "• Win abre el Menú Inicio con buscador inmediato.\n"
            "• Win + Flecha Izquierda/Derecha acopla ventanas lado a lado.\n"
            "• Win + D (o el botón en la esquina derecha de la barra) muestra el escritorio."
        ),
        "actions": [("Ver todos los atajos", "prefill_query", {"query": "ver atajos"})],
    },
    {
        "id": "win_office_compat",
        "title": "Abrir archivos de Word, Excel y PowerPoint (FreeOffice 2024)",
        "keywords": "office word excel powerpoint docx xlsx pptx freeoffice textmaker planmaker gnumeric",
        "body": (
            "SoftMaker FreeOffice 2024 abre y guarda .docx, .xlsx y .pptx con interfaz familiar de Microsoft Office "
            "usando apenas ~150-250 MB de RAM. Para planillas CSV muy grandes también tenés Gnumeric (ultraligero)."
        ),
        "actions": [
            ("Abrir TextMaker (Word)", "run_cmd", {"cmd": ["textmaker24free"], "alts": [["freeoffice-textmaker"], ["mousepad"]]}),
            ("Abrir PlanMaker (Excel)", "run_cmd", {"cmd": ["planmaker24free"], "alts": [["freeoffice-planmaker"], ["gnumeric"]]}),
        ],
    },
    {
        "id": "win_right_click",
        "title": "Menú rápido de clic derecho en Thunar",
        "keywords": "clic derecho menu contextual thunar acciones rapidas pdf fotos qr",
        "body": (
            "Al hacer clic derecho sobre archivos en Thunar tenés acciones listas: Herramientas PDF (firmar, unir, comprimir, OCR), "
            "Convertir y Limpiar (fotos, audio, video, MAT2, SHA-256), Compartir por Wi-Fi (QR), Quick Share y Comparar con Meld."
        ),
        "actions": [("Abrir Thunar", "open_folder", {"path": "~"})],
    },
    # --- Diagnóstico y solución de problemas ---
    {
        "id": "ts_no_internet",
        "title": "No tengo internet o no cargan las páginas",
        "keywords": "sin internet no carga no conecta error red proxy squid offline",
        "body": (
            "1. Revisá si el Wi-Fi está encendido y conectado al router.\n"
            "2. Recordá que solo funcionan los sitios permitidos en LockSuite (el resto muestra página de bloqueo).\n"
            "3. Usá el diagnóstico de red del asistente para verificar IP LAN y estado de Squid."
        ),
        "actions": [
            ("Diagnosticar red ahora", "prefill_query", {"query": "diagnostico de red"}),
            ("Abrir LockSuite (clave root)", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/whitelist-manager"]}),
        ],
    },
    {
        "id": "ts_site_blocked_cdn",
        "title": "Una página permitida carga rota, sin imágenes o en blanco",
        "keywords": "sitio roto carga mal sin fotos estilos cdn bloqueo reciente 30 seg",
        "body": (
            "Cuando un sitio depende de un CDN secundario que aún no está aprobado, se ve roto:\n"
            "1. Abrí LockSuite (clave root) → Configuración → Últimos Dominios Bloqueados.\n"
            "2. Filtrá por 'Últimos 30 seg' justo después de recargar la página.\n"
            "3. Permití el dominio CDN necesario (nunca habilites DNS seguro ni buscadores bloqueados)."
        ),
        "actions": [("Abrir LockSuite (clave root)", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/whitelist-manager"]})],
    },
    {
        "id": "ts_usb_readonly",
        "title": "Un pendrive NTFS abre en solo lectura o no deja borrar",
        "keywords": "pendrive usb solo lectura ntfs no deja copiar borrar windows inicio rapido ntfsfix",
        "body": (
            "Pasa cuando Windows apagó con 'Inicio rápido' o el pendrive no se expulsó bien. "
            "Solución segura: expulsarlo bien en Windows o repararlo como root con: sudo/root → ntfsfix -d /dev/sdX1 "
            "(verificá primero el nombre exacto de la partición en Discos)."
        ),
        "actions": [("Abrir Discos (gnome-disks)", "run_cmd", {"cmd": ["gnome-disks"]})],
    },
    {
        "id": "ts_no_sound",
        "title": "No se escucha audio o el volumen está muy bajo",
        "keywords": "sin sonido no se escucha audio mudo parlantes auriculares pipewire pavucontrol",
        "body": (
            "1. Verificá que no esté silenciado (botón Silenciar/Reactivar).\n"
            "2. Si usás auriculares o HDMI, abrí Control de Volumen (pavucontrol) y elegí el dispositivo de salida correcto.\n"
            "3. Recordá que PipeWire controla el sonido y el mezclador de la barra."
        ),
        "actions": [
            ("Controlar volumen", "prefill_query", {"query": "volumen"}),
            ("Abrir pavucontrol", "run_cmd", {"cmd": ["pavucontrol"]}),
        ],
    },
    {
        "id": "ts_bluetooth",
        "title": "El Bluetooth aparece apagado al encender la notebook",
        "keywords": "bluetooth apagado no conecta auriculares parlante blueman ahorro bateria",
        "body": (
            "Por ahorro de batería y RAM, Bluetooth arranca apagado (AutoEnable=false). "
            "Podés encenderlo cuando lo necesites desde el asistente o abriendo el Administrador Bluetooth (blueman)."
        ),
        "actions": [
            ("Encender Bluetooth", "hardware_action", {"action": "bt_on"}),
            ("Abrir Blueman", "run_cmd", {"cmd": ["blueman-manager"]}),
        ],
    },
    {
        "id": "ts_wifi_connect",
        "title": "Cómo conectarse a una red Wi-Fi nueva o ver la clave",
        "keywords": "conectar wifi red nueva contrasena router nmcli editor redes",
        "body": (
            "Hacé clic en el ícono de red de la barra inferior (junto al reloj) para elegir tu Wi-Fi. "
            "Para administrar redes guardadas o configurar IP fija, abrí el Editor de Conexiones."
        ),
        "actions": [
            ("Configurar redes Wi-Fi", "run_cmd", {"cmd": ["nm-connection-editor"]}),
            ("Ver mi IP y SFTP", "prefill_query", {"query": "mi ip"}),
        ],
    },
    {
        "id": "ts_keyboard_layout",
        "title": "Cambiar teclado entre Español (LatAm/ES), Inglés y Hebreo",
        "keywords": "teclado idioma hebreo il latam espana ingles enie arroba alt shift",
        "body": (
            "Podés cambiar el idioma del teclado al instante desde este asistente (Español LatAm, España, Inglés US, "
            "o Español+Hebreo alternando con Alt + Shift). El atajo de símbolos rápidos es Win + ."
        ),
        "actions": [
            ("Activar Español + Hebreo (Alt+Shift)", "set_keyboard_layout", {"layout": "latam,il"}),
            ("Solo Español Latinoamericano", "set_keyboard_layout", {"layout": "latam"}),
        ],
    },
    {
        "id": "ts_touchpad_stuck",
        "title": "El touchpad no responde o se mueve solo al escribir",
        "keywords": "touchpad no anda bloqueado desactivado panel tactil tapping escribir",
        "body": (
            "Probá presionar Win + Alt + T para reactivar el touchpad. "
            "Además, podés activar/desactivar 'tocar para hacer clic' y desactivación al escribir en Configurar Mouse y Touchpad."
        ),
        "actions": [
            ("Alternar Touchpad", "hardware_action", {"action": "touchpad_toggle"}),
            ("Abrir Configurar Mouse y Touchpad", "run_cmd", {"cmd": ["config-mouse"]}),
        ],
    },
    {
        "id": "ts_battery_hot",
        "title": "Ahorrar batería y bajar la temperatura en notebooks viejas",
        "keywords": "ahorrar bateria dura poco caliente ventilador tlp brillo ahorro energia",
        "body": (
            "TLP ya gestiona CPU y disco automáticamente. Para estirar más la batería: bajá el brillo, "
            "apagá Bluetooth/Wi-Fi cuando no los uses, cerrá pestañas pesadas en Firefox y no tengas videos abiertos."
        ),
        "actions": [
            ("Ver estado de batería", "prefill_query", {"query": "bateria"}),
            ("Bajar brillo -15%", "hardware_action", {"action": "brightness_down"}),
            ("Apagar Bluetooth", "hardware_action", {"action": "bt_off"}),
        ],
    },
    {
        "id": "ts_hdd_slow",
        "title": "Optimización para discos mecánicos (HDD) y limpieza",
        "keywords": "hdd disco mecanico lento ruido bfq commit smart limpiar espacio",
        "body": (
            "En discos HDD rotacionales el sistema activa automáticamente el planificador 'bfq' y 'commit=30' en ext4, "
            "y TLP evita el apagado agresivo del disco en batería. Si notás lentitud al abrir apps, revisá salud S.M.A.R.T. y espacio libre."
        ),
        "actions": [
            ("Abrir Estado del Sistema (SMART)", "run_cmd", {"cmd": ["estado-sistema"]}),
            ("Ver carpetas más pesadas", "prefill_query", {"query": "carpetas mas pesadas"}),
        ],
    },
    {
        "id": "ts_pc_health_crystaldisk",
        "title": "Revisar salud de la PC, horas de uso (CrystalDisk) y carga segura",
        "keywords": "salud pc diagnostico crystaldisk horas uso desgaste bateria cargando mal cargador recalienta temperatura ventilador smart errores",
        "body": (
            "Abrí «Salud de la PC (Diagnóstico)» (0 MB al cerrar) para revisar de un vistazo si la notebook funciona bien, "
            "si la batería/cargador están cargando de forma segura (voltaje, W, temperatura y desgaste), temperaturas y ventiladores, "
            "y con clave admin leer S.M.A.R.T. estilo CrystalDisk (horas de encendido, encendidos, sectores dañados, TBW y logs de hardware)."
        ),
        "actions": [
            ("Abrir Salud de la PC", "run_cmd", {"cmd": ["chequeo-salud"]}),
            ("Abrir Estado del Sistema", "run_cmd", {"cmd": ["estado-sistema"]}),
        ],
    },
    {
        "id": "ts_update_system",
        "title": "Actualizar Linux-liviano sin volver a instalar (GitHub o USB)",
        "keywords": "actualizar update actualizacion sistema mejoras version github usb tar zip parches sin reinstalar",
        "body": (
            "Abrí «Actualizar Linux-liviano» (pide clave root) para recibir mejoras desde GitHub (Locksuite/Linux-liviano) "
            "o desde un paquete .tar.gz/.zip en tu pendrive USB. Actualiza el panel LockSuite, las herramientas y las configuraciones "
            "con respaldo automático y SIN borrar tus archivos, lista blanca ni contraseñas."
        ),
        "actions": [
            ("Abrir Actualizador (pide root)", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/actualizar-sistema"]}),
            ("Abrir Paquetes Offline (.deb)", "run_cmd", {"cmd": ["paquetes-offline"]}),
        ],
    },
    {
        "id": "ts_screen_capture",
        "title": "Cómo sacar captura de pantalla completa o de una zona",
        "keywords": "captura pantalla foto region recorte impr pant screenshooter",
        "body": (
            "Presioná Impr Pant para capturar toda la pantalla o Shift + Impr Pant para seleccionar una zona. "
            "Si además querés copiar el texto que aparece en la imagen, usá Win + Shift + T (OCR)."
        ),
        "actions": [
            ("Abrir Capturador", "run_cmd", {"cmd": ["xfce4-screenshooter"]}),
            ("Extraer texto (OCR)", "run_cmd", {"cmd": ["ocr-captura", "--region"]}),
        ],
    },
    {
        "id": "ts_archive_zip",
        "title": "Descomprimir o crear archivos .zip, .rar y .7z",
        "keywords": "zip rar 7z tar descomprimir comprimir extraer archivo comprimido",
        "body": (
            "Tenés instalados 7zip, 7zip-rar y unrar-free. Hacé clic derecho en Thunar sobre cualquier .zip/.rar/.7z "
            "y elegí 'Extraer aquí' o 'Crear archivo comprimido'."
        ),
        "actions": [("Abrir Thunar", "open_folder", {"path": "~"})],
    },
    {
        "id": "ts_burn_dvd",
        "title": "Grabar CD/DVD de datos o audio (Xfburn) y reproducir discos",
        "keywords": "grabar cd dvd xfburn quemar audio cdda udf expulsar",
        "body": (
            "Usá Xfburn para grabar CDs/DVDs de datos o audio (tu usuario ya pertenece a los grupos cdrom/optical). "
            "Para reproducir CD de audio o DVD de video usá Celluloid (celluloid cdda:// o dvd://)."
        ),
        "actions": [
            ("Abrir Xfburn", "run_cmd", {"cmd": ["xfburn"]}),
            ("Abrir Celluloid", "run_cmd", {"cmd": ["celluloid"]}),
        ],
    },
    {
        "id": "ts_grub_boot",
        "title": "Arreglar el arranque o editar parámetros de GRUB",
        "keywords": "grub arranque boot admin clave e emergencia pantalla negra",
        "body": (
            "El encendido normal inicia directo sin pedir contraseña. Para editar parámetros de arranque en una emergencia, "
            "presioná 'e' en el menú GRUB e ingresá usuario 'admin' + contraseña secreta de administrador."
        ),
        "actions": [],
    },
    {
        "id": "ts_portable_usb",
        "title": "Pendrive portable UEFI Secure Boot + BIOS",
        "keywords": "portable pendrive booteable f12 uefi secure boot bios growroot",
        "body": (
            "La imagen portable arranca tanto en BIOS clásico como en UEFI con Secure Boot activo (por tecla F12/Esc al encender). "
            "En el primer arranque expande la partición raíz automáticamente al tamaño total del pendrive."
        ),
        "actions": [("Abrir Rescate y Discos", "run_cmd", {"cmd": ["rescate-discos"]})],
    },
    {
        "id": "ts_firefox_tips",
        "title": "Consejos para Firefox ESR rápido con 2 GB de RAM",
        "keywords": "firefox navegador lento pestanas ram ublock auto tab discard marcadores",
        "body": (
            "Firefox ESR ya incluye uBlock Origin y Auto Tab Discard (duerme pestañas inactivas para liberar RAM), "
            "desactiva autoplay de video y quita IA/Pocket. Evitá tener más de 5-6 pestañas pesadas abiertas a la vez."
        ),
        "actions": [("Abrir Firefox ESR", "run_cmd", {"cmd": ["firefox-esr"]})],
    },
    {
        "id": "ts_clipboard_history",
        "title": "Historial del portapapeles (Win + V)",
        "keywords": "portapapeles historial copiar pegar clipman win v",
        "body": (
            "Presioná Win + V para ver y reutilizar los últimos textos copiados (similar a Windows 10/11). "
            "También podés hacer clic en el ícono de portapapeles de la bandeja del reloj."
        ),
        "actions": [],
    },
    {
        "id": "ts_magnifier_color",
        "title": "Lupa de pantalla y cuentagotas de color",
        "keywords": "lupa zoom ver mejor acercar xzoom color cuentagotas hex rgb gcolor3",
        "body": (
            "• Lupa liviana: presioná Win + + (o abrí xzoom) para ampliar cualquier zona de la pantalla.\n"
            "• Cuentagotas: abrí gcolor3/xcolor para copiar el código HEX o RGB de un píxel."
        ),
        "actions": [
            ("Abrir Lupa (xzoom)", "run_cmd", {"cmd": ["xzoom"]}),
            ("Abrir Cuentagotas", "run_cmd", {"cmd": ["gcolor3"], "alts": [["xcolor"]]}),
        ],
    },
    {
        "id": "ts_text_editors",
        "title": "Editores de texto y código livianos (Mousepad, Geany, Micro)",
        "keywords": "editor texto codigo notepad mousepad geany micro programar",
        "body": (
            "• Mousepad: bloc de notas rápido y limpio con pestañas.\n"
            "• Geany: editor de código liviano (similar a Notepad++/VS Code ligero) ideal para ~/mis-apps/.\n"
            "• Micro: editor en terminal con atajos Ctrl+S/Ctrl+C/Ctrl+V."
        ),
        "actions": [
            ("Abrir Mousepad", "run_cmd", {"cmd": ["mousepad"]}),
            ("Abrir Geany", "run_cmd", {"cmd": ["geany"]}),
        ],
    },
    {
        "id": "ts_bulk_rename",
        "title": "Renombrar muchos archivos a la vez",
        "keywords": "renombrar lote varios archivos masivo numerar fechas thunar bulk",
        "body": (
            "Abrí el Renombrador Masivo de Thunar (o seleccioná varios archivos en Thunar y presioná F2) "
            "para numerarlos, reemplazar texto o agregar fechas en segundos."
        ),
        "actions": [("Abrir Renombrador Masivo", "run_cmd", {"cmd": ["thunar", "--bulk-rename"]})],
    },
    {
        "id": "ts_encoding_hebrew",
        "title": "Arreglar texto con signos raros o hebreo en Windows-1255",
        "keywords": "codificacion caracteres raros signos hebreo windows-1255 cp1255 cp1252 utf8 dos2unix",
        "body": (
            "Si un archivo .txt viejo de Windows muestra letras raras (especialmente en hebreo o con tildes), "
            "abrí Herramientas de Archivos → pestaña Privacidad y Texto para convertirlo a UTF-8 o arreglar saltos CRLF."
        ),
        "actions": [("Abrir Conversor de Codificación", "run_cmd", {"cmd": ["herramientas-archivos", "--tab", "3"]})],
    },
    {
        "id": "ts_security_architecture",
        "title": "Por qué no hay sudo y cómo funciona la protección anti-evasión",
        "keywords": "seguridad evasion firewall nftables squid polkit sin sudo usuario root",
        "body": (
            "Tu cuenta diaria no tiene sudo ni adm: todo el tráfico HTTP/HTTPS pasa obligatorio por Squid (127.0.0.1:3128) "
            "y nftables bloquea salidas directas. Solo con la contraseña secreta de root vía pkexec se puede editar LockSuite o Timeshift."
        ),
        "actions": [("Abrir LockSuite (clave root)", "run_cmd", {"cmd": ["pkexec", "/usr/local/bin/whitelist-manager"]})],
    },
    {
        "id": "ts_power_lock",
        "title": "Bloquear pantalla, suspender, reiniciar o apagar",
        "keywords": "bloquear suspender apagar reiniciar cerrar sesion win l light-locker",
        "body": (
            "Presioná Win + L para bloquear al instante. También podés suspender, reiniciar o apagar "
            "desde el Menú Inicio o pidiéndolo directo en este asistente (siempre pide confirmación)."
        ),
        "actions": [
            ("Bloquear pantalla", "session_action", {"action": "lock"}),
            ("Opciones de apagado", "session_action", {"action": "logout_dialog"}),
        ],
    },
    {
        "id": "ts_check_integrity",
        "title": "Verificar que un archivo descargado no esté corrupto (SHA-256)",
        "keywords": "sha256 hash huella verificar integridad descarga iso corrupto",
        "body": (
            "Abrí Verificar Huella SHA-256 (o clic derecho en Thunar → Verificar SHA-256) y pegá el código oficial "
            "para comprobar bit por bit si la descarga está íntegra."
        ),
        "actions": [("Abrir Verificador SHA-256", "run_cmd", {"cmd": ["sha256-check"]})],
    },
]

# Catálogo completo de aplicaciones instaladas (36+ aliases)
APP_LAUNCH_ALIASES: list[tuple[tuple[str, ...], str, list[str], list[list[str]]]] = [
    (("lista blanca", "locksuite", "whitelist", "paginas permitidas"), "LockSuite — Gestor de Lista Blanca", ["pkexec", "/usr/local/bin/whitelist-manager"], []),
    (("centro de utilidades", "utilidades", "panel de control", "herramientas"), "Centro de Utilidades", ["centro-utilidades"], []),
    (("calculadora", "qalculate", "galculator"), "Calculadora Científica (Qalculate!)", ["qalculate-gtk"], [["galculator"]]),
    (("firefox", "navegador", "browser"), "Navegador Firefox ESR", ["firefox-esr"], []),
    (("word", "textmaker", "freeoffice"), "SoftMaker TextMaker (Word)", ["textmaker24free"], [["freeoffice-textmaker"], ["mousepad"]]),
    (("excel", "planmaker", "planilla", "gnumeric"), "PlanMaker / Planilla Ligera", ["planmaker24free"], [["freeoffice-planmaker"], ["gnumeric"]]),
    (("powerpoint", "presentations", "diapositivas"), "SoftMaker Presentations", ["presentations24free"], [["freeoffice-presentations"]]),
    (("calendario hebreo", "calendario", "zmanim"), "Calendario Hebreo y Zmanim", ["calendario-hebreo"], []),
    (("impresoras", "impresora", "cups"), "Configuración de Impresoras", ["system-config-printer"], []),
    (("escaner", "escanear", "scanner", "simple-scan"), "Escáner de Documentos", ["simple-scan"], []),
    (("compartir wifi", "qr", "compartir por wifi", "centro qr"), "Centro Wi-Fi y Códigos QR", ["compartir-wifi"], []),
    (("rescate", "photorec", "testdisk", "recuperar"), "Centro de Rescate y Discos", ["rescate-discos"], []),
    (("gnome-disks", "utilidad discos", "formatear"), "Discos (gnome-disks)", ["gnome-disks"], [["rescate-discos"]]),
    (("grsync", "rsync"), "Respaldo Incremental (Grsync)", ["grsync"], []),
    (("timeshift", "restauracion", "snapshot"), "Timeshift (clave root)", ["pkexec", "timeshift-gtk"], []),
    (("camara", "webcam"), "Probar Cámara Web", ["probar-camara"], []),
    (("notas wiki", "zim", "cuaderno", "onenote"), "Cuaderno de Notas Wiki (Zim)", ["zim"], [["mousepad"]]),
    (("contrasena", "keepass", "keepassxc", "2fa", "boveda"), "Gestor de Contraseñas KeePassXC", ["keepassxc"], []),
    (("explorador", "thunar", "archivos", "carpetas"), "Explorador de Archivos (Thunar)", ["thunar"], []),
    (("renombrador", "renombrar lote", "bulk rename"), "Renombrador Masivo (Thunar)", ["thunar", "--bulk-rename"], []),
    (("mouse", "raton", "puntero", "cursor", "sensibilidad"), "Configurar Mouse y Touchpad", ["config-mouse"], []),
    (("salud pc", "salud de la pc", "chequeo salud", "crystaldisk", "horas de uso", "diagnostico pc", "carga segura"), "Salud de la PC (Diagnóstico)", ["chequeo-salud"], [["estado-sistema"]]),
    (("estado del sistema", "estado", "sistema", "smart"), "Estado del Sistema", ["estado-sistema"], []),
    (("terminal", "consola"), "Terminal XFCE", ["xfce4-terminal"], []),
    (("administrador de tareas", "tareas", "taskmanager"), "Administrador de Tareas", ["xfce4-taskmanager"], []),
    (("fsearch", "buscador rapido", "everything"), "Buscador Instantáneo (FSearch)", ["fsearch"], []),
    (("catfish",), "Buscador de Archivos (Catfish)", ["catfish"], []),
    (("buscador avanzado", "buscador contenido", "duplicados"), "Buscador Avanzado y Duplicados", ["buscador-contenido"], []),
    (("conversor", "herramientas de archivos", "pandoc", "qpdf"), "Conversor y Herramientas de Archivos", ["herramientas-archivos"], []),
    (("pdfarranger", "pdf arranger", "ordenar pdf"), "PDF Arranger", ["pdfarranger"], []),
    (("xournal", "xournalpp", "firmar pdf"), "Xournal++ (Firmar / Anotar PDF)", ["xournalpp"], []),
    (("meld", "comparar"), "Meld (Comparar Archivos)", ["meld"], []),
    (("mtpaint", "paint", "dibujo"), "Editor de Imágenes (mtPaint)", ["mtpaint"], [["drawing"]]),
    (("viewnior", "visor fotos"), "Visor de Imágenes (Viewnior)", ["viewnior"], []),
    (("celluloid", "mpv", "reproductor", "video"), "Reproductor Multimedia (Celluloid)", ["celluloid"], [["mpv"]]),
    (("mousepad", "bloc de notas"), "Editor de Texto (Mousepad)", ["mousepad"], []),
    (("geany", "editor codigo", "ide"), "Editor de Código (Geany)", ["geany"], []),
    (("simplescreenrecorder", "grabar pantalla"), "SimpleScreenRecorder", ["simplescreenrecorder"], []),
    (("simbolos", "emojis", "emoji", "selector"), "Selector de Emojis y Símbolos", ["selector-simbolos"], []),
    (("ocr", "extraer texto"), "OCR de Pantalla (Win+Shift+T)", ["ocr-captura", "--region"], []),
    (("sha256", "huella", "hash"), "Verificar Huella SHA-256", ["sha256-check"], []),
    (("paquetes offline", "deb", "apt-offline"), "Paquetes Sin Internet (.deb)", ["paquetes-offline"], []),
    (("actualizar sistema", "actualizar linux liviano", "buscar actualizaciones", "actualizaciones"), "Actualizar Linux-liviano (pide root)", ["pkexec", "/usr/local/bin/actualizar-sistema"], [["paquetes-offline"]]),
    (("hardinfo", "info hardware", "hardware"), "Información de Hardware (Hardinfo2)", ["hardinfo2"], [["hardinfo"]]),
    (("arandr", "proyector", "monitor", "hdmi"), "Proyector y Pantallas (ARandR)", ["arandr"], []),
    (("baobab", "analizador disco"), "Analizador de Disco (Baobab)", ["baobab"], []),
    (("xfburn", "grabar cd", "grabar dvd"), "Grabador de CD/DVD (Xfburn)", ["xfburn"], []),
    (("cuentagotas", "gcolor3", "xcolor", "selector color"), "Cuentagotas de Color", ["gcolor3"], [["xcolor"]]),
    (("lupa", "xzoom"), "Lupa de Pantalla (xzoom)", ["xzoom"], []),
    (("sqlite", "sqlitebrowser", "base de datos"), "Visor SQLite Browser", ["sqlitebrowser"], []),
    (("ghex", "hexadecimal", "editor hex"), "Editor Hexadecimal (GHex)", ["ghex"], []),
    (("quickshare", "open-quickshare", "quick share"), "Open QuickShare", ["rquickshare"], [["open-quickshare"]]),
    (("localsend", "local send"), "LocalSend", ["localsend_app"], [["localsend"]]),
    (("blueman", "configurar bluetooth"), "Administrador Bluetooth (Blueman)", ["blueman-manager"], []),
    (("redes", "editor redes", "nm-connection"), "Editor de Conexiones de Red", ["nm-connection-editor"], []),
    (("configuracion", "ajustes", "settings"), "Configuración del Sistema XFCE", ["xfce4-settings-manager"], []),
    (("energia", "power manager"), "Configuración de Energía", ["xfce4-power-manager-settings"], []),
    (("pavucontrol", "mezclador", "control volumen"), "Control de Volumen (pavucontrol)", ["pavucontrol"], []),
    (("capturador", "screenshooter"), "Capturador de Pantalla", ["xfce4-screenshooter"], []),
]

# Frases útiles para autocompletado instantáneo con <Tab> en asistente_local.py
SUGGESTED_COMMANDS: tuple[str, ...] = (
    "ordenar descargas",
    "ordenar fotos por año y mes",
    "archivar archivos viejos de mas de 60 dias",
    "deshacer ultimo ordenamiento",
    "archivos mas pesados",
    "carpetas mas pesadas",
    "archivos duplicados en descargas",
    "busca pdfs en descargas",
    "busca pdfs de esta semana",
    "busca fotos de hoy",
    "busca donde dice ",
    "modo oscuro",
    "modo claro",
    "letra grande",
    "letra extra grande",
    "luz nocturna",
    "ocultar barra",
    "por que esta lenta la pc",
    "diagnostico de red",
    "mi ip",
    "pendrives conectados",
    "bateria",
    "salud de la pc",
    "crystaldisk horas de uso",
    "limpiar temporales",
    "ver atajos",
    "que fecha hebrea es hoy",
    "cuando es shabat",
    "hora de velas",
    "zmanim hoy",
    "zmanim mañana",
    "que parasha es",
    "cuando es pesaj",
    "cuando es januca",
    "cuando es rosh hashana",
    "cuando es yom kipur",
    "cuando es purim",
    "proximas fiestas judias",
    "que paginas estan permitidas",
    "puedo entrar a sefaria.org",
    "esta permitido zoom",
    "por que se bloquea youtube.com",
    "pagina bloqueada lista blanca",
    "generar contrasena segura",
    "temporizador 10 min",
    "teclado hebreo",
    "teclado español",
    "apagar wifi",
    "encender wifi",
    "apagar bluetooth",
    "encender bluetooth",
    "subir brillo",
    "bajar brillo",
    "volumen al 50",
    "silenciar",
    "alternar touchpad",
    "captura de pantalla",
    "bloquear pantalla",
    "cerrar programa trabado",
    "unir pdfs",
    "comprimir pdf",
    "firmar pdf",
    "borrar metadatos",
    "arreglar texto hebreo",
    "verificar sha256",
    "grabar pantalla",
    "leer qr",
    "abrir calculadora",
    "abrir locksuite",
    "abrir configurar mouse",
    "abrir thunar",
    "ver mis notas",
    "anota ",
    "resumir ",
    "15% de 48000",
    "iva de 10000",
    "120000 en 6 cuotas",
    "1.5 gb a mb",
)
