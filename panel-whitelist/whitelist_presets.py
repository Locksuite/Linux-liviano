#!/usr/bin/env python3
"""Catálogo de paquetes preconfigurados y notas de ayuda (portado de LockSuite Windows)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PresetDefinition:
    """Definición de un paquete preconfigurado (servicio o infraestructura/bloqueo)."""

    id: str
    name: str
    domains: tuple[str, ...]
    blocks: bool = False
    enabled_by_default: bool = True
    enabled_on_upgrade: bool = False
    is_service: bool = False
    title: str = ""
    icon: str = ""
    description: str = ""
    notice: str = ""
    open_url: str = ""
    legacy_domains: tuple[str, ...] = ()


CUSTOM_PACK_NAME = "Personalizados"
CUSTOM_BLOCKED_PACK_NAME = "Bloqueados personalizados"

ID_SYSTEM = "system"
ID_KOSHER_BLOCK = "kosher-block"
ID_FIREFOX_CERTS = "firefox-certs"
ID_WEB_COMMONS = "web-commons"
ID_CAPTCHA = "captcha"

ID_GMAIL = "gmail"
ID_GOOGLE_CHAT = "google-chat"
ID_GOOGLE_DRIVE = "google-drive"
ID_GOOGLE_DOCS = "google-docs"
ID_GOOGLE_PHOTOS = "google-photos"
ID_GOOGLE_KEEP = "google-keep"
ID_GOOGLE_CALENDAR = "google-calendar"
ID_GOOGLE_CONTACTS = "google-contacts"
ID_GOOGLE_MEET = "google-meet"
ID_GOOGLE_TRANSLATE = "google-translate"
ID_ZOOM = "zoom"
ID_SEFARIA = "sefaria"
ID_HEBREWBOOKS = "hebrewbooks"
ID_ALHATORAH = "alhatorah"
ID_KOLHALASHON = "kolhalashon"
ID_OTZAR = "otzar"
ID_HEBCAL = "hebcal"
ID_MYZMANIM = "myzmanim"
ID_PROG = "prog"
ID_MITMACHIM = "mitmachim"
ID_KORE = "kore"
ID_JDN = "jdn"
ID_EMESS = "emess"
ID_MERCADOPAGO = "mercadopago"
ID_ARCA = "arca"
ID_MI_ARGENTINA = "mi-argentina"


def _combine(*lists: tuple[str, ...]) -> tuple[str, ...]:
    seen: set[str] = set()
    result: list[str] = []
    for lst in lists:
        for domain in lst:
            key = domain.lower()
            if key not in seen:
                seen.add(key)
                result.append(domain)
    return tuple(result)


SYSTEM_DOMAINS: tuple[str, ...] = (
    "ntp.org",
    # Validación de certificados (OCSP / CRL / AIA de las CAs más usadas)
    "ocsp.digicert.com",
    "crl3.digicert.com",
    "crl4.digicert.com",
    "cacerts.digicert.com",
    "ocsp.globalsign.com",
    "ocsp2.globalsign.com",
    "crl.globalsign.com",
    "secure.globalsign.com",
    "lencr.org",
    "amazontrust.com",
    "ocsp.sectigo.com",
    "crl.sectigo.com",
    "crt.sectigo.com",
    "ocsp.comodoca.com",
    "crl.comodoca.com",
    "crt.comodoca.com",
    "ocsp.usertrust.com",
    "crl.usertrust.com",
    "crt.usertrust.com",
    "ocsps.ssl.com",
    "crls.ssl.com",
    "cert.ssl.com",
    "repository.certum.pl",
    "crl.certum.pl",
    "ocsp-certum.com",
    "apps.identrust.com",
    "ocsp.entrust.net",
    "crl.entrust.net",
    "aia.entrust.net",
    "status.geotrust.com",
    "crl.geotrust.com",
    "ocsp.thawte.com",
    "crl.thawte.com",
    "status.rapidssl.com",
    "ocsp.quovadisglobal.com",
    "crl.quovadisglobal.com",
    "trust.quovadisglobal.com",
    "crl.verisign.com",
    "ocsp.verisign.com",
    "ocsp.godaddy.com",
    "crl.godaddy.com",
    "certificates.godaddy.com",
    "ocsp.starfieldtech.com",
    "crl.starfieldtech.com",
    "certificates.starfieldtech.com",
    "msocsp.com",
    "oneocsp.microsoft.com",
    "crl.microsoft.com",
    "mscrl.microsoft.com",
    "pki.goog",
)

FIREFOX_CERTS_DOMAINS: tuple[str, ...] = (
    "firefox.settings.services.mozilla.com",
    "firefox-settings-attachments.cdn.mozilla.net",
    "content-signature-2.cdn.mozilla.net",
)

WEB_COMMONS_DOMAINS: tuple[str, ...] = (
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "cdnjs.cloudflare.com",
    "ajax.googleapis.com",
    "code.jquery.com",
    "stackpath.bootstrapcdn.com",
    "maxcdn.bootstrapcdn.com",
    "use.fontawesome.com",
    "kit.fontawesome.com",
    "ka-f.fontawesome.com",
)

CAPTCHA_DOMAINS: tuple[str, ...] = (
    "challenges.cloudflare.com",
    "hcaptcha.com",
    "recaptcha.net",
)

GOOGLE_CORE: tuple[str, ...] = (
    "accounts.google.com",
    "accounts.google.com.ar",
    "accounts.google.co.il",
    "accounts.youtube.com",
    "myaccount.google.com",
    "gds.google.com",
    "policies.google.com",
    "ogs.google.com",
    "apis.google.com",
    "clients1.google.com",
    "clients2.google.com",
    "clients3.google.com",
    "clients4.google.com",
    "clients5.google.com",
    "clients6.google.com",
    "www.googleapis.com",
    "content.googleapis.com",
    "oauth2.googleapis.com",
    "oauthaccountmanager.googleapis.com",
    "www.gstatic.com",
    "ssl.gstatic.com",
    "fonts.gstatic.com",
    "fonts.googleapis.com",
    "lh*.googleusercontent.com",
)

GMAIL_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "mail.google.com",
        "gmail.com",
        "googlemail.com",
        "mail-attachment.google.com",
        "mail-attachment.googleusercontent.com",
        "ci*.googleusercontent.com",
        "drive-thirdparty.googleusercontent.com",
        "lh*.google.com",
        "client-channel.google.com",
        "contacts.google.com",
        "calendar.google.com",
        "tasks.google.com",
        "keep.google.com",
    ),
)

CHAT_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "chat.google.com",
        "chat.usercontent.google.com",
        "client-channel.google.com",
        "contacts.google.com",
        "ci*.googleusercontent.com",
        "drive-thirdparty.googleusercontent.com",
        "lh*.google.com",
        "video-downloads.googleusercontent.com",
    ),
)

DRIVE_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "drive.google.com",
        "drive.usercontent.google.com",
        "docs.google.com",
        "sheets.google.com",
        "slides.google.com",
        "forms.google.com",
        "spreadsheets.google.com",
        "drivefrontend-pa.googleapis.com",
        "drivelabels.googleapis.com",
        "fcmconnection.googleapis.com",
        "signaler-pa.googleapis.com",
        "drive-thirdparty.googleusercontent.com",
        "*-docs.googleusercontent.com",
        "*-apidata.googleusercontent.com",
        "lh*.google.com",
        "inputtools.google.com",
        "contacts.google.com",
    ),
)

DOCS_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "docs.google.com",
        "sheets.google.com",
        "slides.google.com",
        "forms.google.com",
        "spreadsheets.google.com",
        "drive.usercontent.google.com",
        "drivefrontend-pa.googleapis.com",
        "drive-thirdparty.googleusercontent.com",
        "*-docs.googleusercontent.com",
        "*-apidata.googleusercontent.com",
        "lh*.google.com",
        "inputtools.google.com",
        "contacts.google.com",
    ),
)

PHOTOS_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "photos.google.com",
        "photos.app.goo.gl",
        "fife.usercontent.google.com",
        "photosdata-pa.googleapis.com",
        "photos.googleapis.com",
        "photosfirstparty-pa.googleapis.com",
        "photoslibrary.googleapis.com",
        "video-downloads.googleusercontent.com",
        "ap*.googleusercontent.com",
        "lh*.google.com",
    ),
)

KEEP_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "keep.google.com",
        "notes-pa.googleapis.com",
        "content-keep.googleapis.com",
        "client-channel.google.com",
        "contacts.google.com",
        "lh*.google.com",
    ),
)

CALENDAR_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "calendar.google.com",
        "calendar-pa.googleapis.com",
        "calendarsync-pa.googleapis.com",
        "tasks.google.com",
        "tasks-pa.googleapis.com",
        "contacts.google.com",
        "client-channel.google.com",
        "lh*.google.com",
    ),
)

CONTACTS_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "contacts.google.com",
        "contacts.googleapis.com",
        "people.googleapis.com",
        "lh*.google.com",
    ),
)

MEET_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "meet.google.com",
        "meetings.googleapis.com",
        "meet.turns.goog",
        "workspace.turns.goog",
        "stun*.l.google.com",
        "client-channel.google.com",
        "calendar.google.com",
        "contacts.google.com",
    ),
)

TRANSLATE_DOMAINS = _combine(
    GOOGLE_CORE,
    (
        "translate.google.com",
        "translate.googleapis.com",
        "translate-pa.googleapis.com",
        "lh*.google.com",
    ),
)

KOSHER_BLOCK_DOMAINS: tuple[str, ...] = (
    "=google.com",
    "www.google.com",
    "ipv4.google.com",
    "ipv6.google.com",
    "encrypted.google.com",
    "images.google.com",
    "lens.google.com",
    "news.google.com",
    "books.google.com",
    "=google.com.ar",
    "www.google.com.ar",
    "=google.co.il",
    "www.google.co.il",
    "cse.google.com",
    "search.google.com",
    "m.google.com",
    "scholar.google.com",
    "videos.google.com",
    "shopping.google.com",
    "translate.goog",
    "translate.googleusercontent.com",
    "colab.research.google.com",
    "webcache.googleusercontent.com",
    "play.google.com",
    "maps.google.com",
    "script.google.com",
    "sites.google.com",
    "storage.googleapis.com",
    "play.mercadolibre.com.ar",
    "play.mercadolibre.com",
    "gemini.google.com",
    "bard.google.com",
    "gemini.google",
    "aistudio.google.com",
    "notebooklm.google.com",
    "notebooklm.google",
    "labs.google",
    "labs.google.com",
    "assistant.google.com",
    "jules.google.com",
    "opal.withgoogle.com",
    "gemini.gstatic.com",
    "generativelanguage.googleapis.com",
    "aiplatform.googleapis.com",
    "*-aiplatform.googleapis.com",
    "robinfrontend-pa.googleapis.com",
    "robinfrontend-pa.clients6.google.com",
    "geminiweb-pa.googleapis.com",
    "geminiweb-pa.clients6.google.com",
    "opa-pa.googleapis.com",
    "opa-pa.clients6.google.com",
    "aisandbox-pa.googleapis.com",
    "alkalicore-pa.googleapis.com",
    "alkalicore-pa.clients6.google.com",
    "alkalimakersuite-pa.clients6.google.com",
    "appsgenaiserver-pa.clients6.google.com",
    "ogads-pa.clients6.google.com",
    # Defensa en profundidad: YouTube, storage público, GIFs y miniaturas de búsqueda
    # (sin bloquear accounts.youtube.com, ssl.gstatic.com, www.gstatic.com ni fonts.gstatic.com)
    "youtubei.googleapis.com",
    "youtube.googleapis.com",
    "firebasestorage.googleapis.com",
    "tenor.googleapis.com",
    "encrypted-tbn*.gstatic.com",
    "t0.gstatic.com",
    "t1.gstatic.com",
    "t2.gstatic.com",
    "t3.gstatic.com",
    "play-lh.googleusercontent.com",
    "yt3.googleusercontent.com",
    "blogger.googleusercontent.com",
    "=youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "googlevideo.com",
    "i.ytimg.com",
    "yt3.ggpht.com",
    "youtube-nocookie.com",
)

PROG_DOMAINS: tuple[str, ...] = (
    "prog.co.il",
    "prod-progsite-s3.s3.eu-central-1.wasabisys.com",
    "s3.eu-central-003.backblazeb2.com",
    "challenges.cloudflare.com",
    "recaptcha.net",
    "code.jquery.com",
    "cdnjs.cloudflare.com",
    "cdn.jsdelivr.net",
    "www.hebcal.com",
    "cdn.userway.org",
    "api.userway.org",
    "accounts.google.com",
    "accounts.youtube.com",
    "ssl.gstatic.com",
    "www.gstatic.com",
    "fonts.gstatic.com",
)

MITMACHIM_DOMAINS: tuple[str, ...] = (
    "mitmachim.top",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "accounts.google.com",
    "accounts.youtube.com",
    "ssl.gstatic.com",
    "www.gstatic.com",
)

ZOOM_DOMAINS: tuple[str, ...] = (
    "zoom.us",
    "zoomapp.cloud",
    "hcaptcha.com",
    "challenges.cloudflare.com",
)

SEFARIA_DOMAINS: tuple[str, ...] = (
    "=sefaria.org",
    "www.sefaria.org",
    "=sefaria.org.il",
    "www.sefaria.org.il",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "use.typekit.net",
    "p.typekit.net",
    "www.gstatic.com",
)

HEBREWBOOKS_DOMAINS: tuple[str, ...] = ("hebrewbooks.org",)

ALHATORAH_DOMAINS: tuple[str, ...] = ("alhatorah.org",)

KOLHALASHON_DOMAINS: tuple[str, ...] = (
    "kolhalashon.com",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "js.nagich.co.il",
)

OTZAR_DOMAINS: tuple[str, ...] = ("otzar.org",)

HEBCAL_DOMAINS: tuple[str, ...] = (
    "hebcal.com",
    "fonts.gstatic.com",
    "cdn.jsdelivr.net",
)

MYZMANIM_DOMAINS: tuple[str, ...] = (
    "myzmanim.com",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
)

KORE_DOMAINS: tuple[str, ...] = (
    "=kore.co.il",
    "www.kore.co.il",
    "media.kore.co.il",
    "video.kore.co.il",
    "colbass.com",
    "cdn.plyr.io",
    "cdn.jsdelivr.net",
    "challenges.cloudflare.com",
)

JDN_DOMAINS: tuple[str, ...] = (
    "=jdn.co.il",
    "www.jdn.co.il",
    "cdn.jsdelivr.net",
    "challenges.cloudflare.com",
)

EMESS_DOMAINS: tuple[str, ...] = (
    "=emess.co.il",
    "www.emess.co.il",
    "media.emess.co.il",
    "media.kcm.fm",
    "live.kcm.fm",
    "=kcm.fm",
    "challenges.cloudflare.com",
)

MERCADOPAGO_DOMAINS: tuple[str, ...] = (
    "mercadopago.com.ar",
    "mercadopago.com",
    "=www.mercadolibre.com",
    "api.mercadolibre.com",
    "mlstatic.com",
)

ARCA_DOMAINS: tuple[str, ...] = (
    "auth.afip.gob.ar",
    "auth.arca.gob.ar",
    "serviciosweb.afip.gob.ar",
    "serviciosweb2.afip.gob.ar",
    "servicioscf.afip.gob.ar",
    "serviciosjava.afip.gob.ar",
    "serviciosjava2.afip.gob.ar",
    "portalcf.cloud.afip.gob.ar",
    "portalcf.cloud.arca.gob.ar",
    "fe.afip.gob.ar",
    "monotributo.afip.gob.ar",
    "servicios1.afip.gob.ar",
    "seti.afip.gob.ar",
    "servicios.arca.gob.ar",
)

MI_ARGENTINA_DOMAINS: tuple[str, ...] = (
    "mi.argentina.gob.ar",
    "id.argentina.gob.ar",
    "api.argentina.gob.ar",
    "cdn.argentina.gob.ar",
    "mapa-ign.argentina.gob.ar",
)


CATALOG: tuple[PresetDefinition, ...] = (
    PresetDefinition(
        id=ID_SYSTEM,
        name="Esenciales del sistema",
        domains=SYSTEM_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=True,
        title="Esenciales del sistema",
        icon="⚙️",
        description=(
            "Validación de certificados (OCSP/CRL) y sincronización horaria NTP para "
            "evitar errores SSL en sitios permitidos."
        ),
    ),
    PresetDefinition(
        id=ID_KOSHER_BLOCK,
        name="Bloqueo fijo: buscador de Google y Gemini",
        blocks=True,
        domains=KOSHER_BLOCK_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=True,
        legacy_domains=("translate.google.com",),
        title="Bloqueo fijo: buscador de Google y Gemini",
        icon="🚫",
        description=(
            "Mantiene bloqueados el buscador de Google, Gemini, el proxy web de Traductor "
            "(*.translate.goog) y Mercado Play aunque se permitan otros servicios."
        ),
    ),
    PresetDefinition(
        id=ID_FIREFOX_CERTS,
        name="Certificados y ajustes de Firefox",
        domains=FIREFOX_CERTS_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=True,
        title="Certificados de Firefox",
        icon="🔐",
        description=(
            "Permite a Firefox ESR descargar certificados intermedios y listas de revocación "
            "(CRLite/Remote Settings) para evitar errores de certificado."
        ),
    ),
    PresetDefinition(
        id=ID_GMAIL,
        name="Gmail",
        domains=GMAIL_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=False,
        legacy_domains=("usercontent.google.com",),
        is_service=True,
        title="Gmail",
        icon="✉️",
        description="Correo, adjuntos, contactos y el panel lateral (Calendario, Tareas, Keep).",
        notice=(
            "Las imágenes de los correos se ven por el proxy de Gmail. "
            "Para previsualizar adjuntos de Office, permití también Google Drive."
        ),
        open_url="https://mail.google.com/mail/",
    ),
    PresetDefinition(
        id=ID_GOOGLE_CHAT,
        name="Google Chat",
        domains=CHAT_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=False,
        legacy_domains=("usercontent.google.com",),
        is_service=True,
        title="Google Chat",
        icon="💬",
        description="Mensajes y espacios de Google Chat (chat.google.com).",
        notice=(
            "Sin GIFs animados (Tenor) ni videollamadas (Meet). "
            "Si un video no reproduce en vista previa por usar el reproductor de YouTube, se puede descargar directo. "
            "El chat dentro de Gmail necesita también el botón de Gmail."
        ),
        open_url="https://chat.google.com/u/0/",
    ),
    PresetDefinition(
        id=ID_GOOGLE_DRIVE,
        name="Google Drive",
        domains=DRIVE_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=False,
        legacy_domains=("usercontent.google.com",),
        is_service=True,
        title="Google Drive",
        icon="📁",
        description="Drive, Documentos, Hojas de cálculo, Presentaciones y Formularios.",
        notice=(
            "Permite ver todo lo que le compartan. Si un video no se reproduce en la vista previa, "
            "se puede descargar. Las funciones de búsqueda web dentro de Documentos o Hojas "
            "siguen bloqueadas si requieren buscador o sitios externos."
        ),
        open_url="https://drive.google.com/drive/my-drive",
    ),
    PresetDefinition(
        id=ID_GOOGLE_DOCS,
        name="Google Docs",
        domains=DOCS_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Google Docs",
        icon="📄",
        description="Documentos, Hojas de cálculo, Presentaciones y Formularios sin abrir todo Drive.",
        notice=(
            "Las miniaturas de «Insertar imagen → Buscar en la web» y Gemini en Docs "
            "siguen bloqueados a propósito."
        ),
        open_url="https://docs.google.com/document/u/0/",
    ),
    PresetDefinition(
        id=ID_GOOGLE_PHOTOS,
        name="Google Fotos",
        domains=PHOTOS_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=False,
        legacy_domains=("usercontent.google.com",),
        is_service=True,
        title="Google Fotos",
        icon="🖼️",
        description="Fotos y álbumes de Google Fotos.",
        notice=(
            "Permite ver todo lo que le compartan. Sin mapas ni búsqueda con Lens. "
            "Sin sesión iniciada, entrá con «Abrir» para evitar la redirección a www.google.com."
        ),
        open_url="https://photos.google.com/login",
    ),
    PresetDefinition(
        id=ID_GOOGLE_KEEP,
        name="Google Keep",
        domains=KEEP_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Google Keep",
        icon="📝",
        description="Notas, listas y recordatorios de Google Keep (keep.google.com).",
        open_url="https://keep.google.com/u/0/",
    ),
    PresetDefinition(
        id=ID_GOOGLE_CALENDAR,
        name="Google Calendar",
        domains=CALENDAR_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Google Calendar",
        icon="📅",
        description="Agenda, recordatorios y tareas de Google Calendar.",
        open_url="https://calendar.google.com/calendar/u/0/r",
    ),
    PresetDefinition(
        id=ID_GOOGLE_CONTACTS,
        name="Google Contacts",
        domains=CONTACTS_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Google Contacts",
        icon="👤",
        description="Libreta de contactos de Google (contacts.google.com).",
        open_url="https://contacts.google.com/u/0/",
    ),
    PresetDefinition(
        id=ID_GOOGLE_MEET,
        name="Google Meet",
        domains=MEET_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Google Meet",
        icon="🎥",
        description="Videollamadas y reuniones en Google Meet.",
        notice=(
            "Sin sesión iniciada entrá con «Abrir» (meet.google.com/landing), porque "
            "meet.google.com redirige a workspace.google.com (bloqueado). En Linux el proxy "
            "cubre señalización HTTPS; los medios UDP directos dependen de TCP/443 fallback."
        ),
        open_url="https://meet.google.com/landing",
    ),
    PresetDefinition(
        id=ID_GOOGLE_TRANSLATE,
        name="Google Traductor",
        domains=TRANSLATE_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Google Traductor",
        icon="🌐",
        description="Traductor de texto, diccionario y audio de Google (translate.google.com).",
        notice=(
            "La pestaña «Sitios web» (*.translate.goog) sigue bloqueada a propósito "
            "para que no funcione como proxy."
        ),
        open_url="https://translate.google.com/",
    ),
    PresetDefinition(
        id=ID_ZOOM,
        name="Zoom",
        domains=ZOOM_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Zoom",
        icon="📹",
        description="Videollamadas y clases por Zoom (app de escritorio y cliente web app.zoom.us).",
        notice=(
            "Entrá con «Abrir» (app.zoom.us/wc) o desde la app de Zoom; la portada publicitaria "
            "www.zoom.com queda bloqueada a propósito. En Linux la señalización y medios vía "
            "HTTPS pasan por el proxy Squid."
        ),
        open_url="https://app.zoom.us/wc",
    ),
    PresetDefinition(
        id=ID_SEFARIA,
        name="Sefaria",
        domains=SEFARIA_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Sefaria",
        icon="📖",
        description="Biblioteca de Torá, Talmud, Halajá y comentarios (100% texto).",
        notice="Sin asistente de IA (chat.sefaria.org) ni rastreadores.",
        open_url="https://www.sefaria.org/texts",
    ),
    PresetDefinition(
        id=ID_HEBREWBOOKS,
        name="HebrewBooks",
        domains=HEBREWBOOKS_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="HebrewBooks",
        icon="📚",
        description="Biblioteca gratuita de sefarim en PDF (visor online y descargas).",
        open_url="https://hebrewbooks.org/",
    ),
    PresetDefinition(
        id=ID_ALHATORAH,
        name="AlHaTorah",
        domains=ALHATORAH_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="AlHaTorah",
        icon="📜",
        description="Mikraot Gedolot, mefarshim y concordancia (solo texto).",
        open_url="https://alhatorah.org/",
    ),
    PresetDefinition(
        id=ID_KOLHALASHON,
        name="Kol Halashon",
        domains=KOLHALASHON_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Kol Halashon",
        icon="🎧",
        description="Shiurim de Torá en audio y video (kolhalashon.com).",
        open_url="https://www.kolhalashon.com/",
    ),
    PresetDefinition(
        id=ID_OTZAR,
        name="Otzar HaHochma",
        domains=OTZAR_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Otzar HaHochma",
        icon="🏛️",
        description="Biblioteca digital Otzar HaHochma Online (tablet.otzar.org).",
        open_url="https://tablet.otzar.org/",
    ),
    PresetDefinition(
        id=ID_HEBCAL,
        name="Hebcal",
        domains=HEBCAL_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Hebcal",
        icon="🗓️",
        description="Calendario hebreo, parashá y zmanim (cero fotos, sin publicidad).",
        open_url="https://www.hebcal.com/",
    ),
    PresetDefinition(
        id=ID_MYZMANIM,
        name="MyZmanim",
        domains=MYZMANIM_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="MyZmanim",
        icon="🌅",
        description="Horarios halájicos exactos por ciudad (cero fotos).",
        open_url="https://www.myzmanim.com/",
    ),
    PresetDefinition(
        id=ID_PROG,
        name="prog.co.il",
        domains=PROG_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=False,
        is_service=True,
        title="prog.co.il",
        icon="🗨️",
        description="Foro y comunidad Prog, con sus imágenes y la verificación de Cloudflare.",
        notice="Sin publicidad ni estadísticas de terceros, ni videos de YouTube incrustados.",
        open_url="https://www.prog.co.il/",
    ),
    PresetDefinition(
        id=ID_MITMACHIM,
        name="mitmachim.top",
        domains=MITMACHIM_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=False,
        is_service=True,
        title="mitmachim.top",
        icon="💻",
        description="Foro Mitmachim Top, con sus fuentes hebreas.",
        notice=(
            "Crear una cuenta nueva usa reCAPTCHA de www.google.com (bloqueado): "
            "registrarse con «Ingresar con Google» o desde otro equipo. Entrar con una cuenta "
            "existente funciona."
        ),
        open_url="https://mitmachim.top/",
    ),
    PresetDefinition(
        id=ID_KORE,
        name="kore.co.il",
        domains=KORE_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="kore.co.il",
        icon="📰",
        description="Noticias haredíes Kol Rega (kore.co.il), con sus fotos y audio de notas.",
        notice="Sin redes de publicidad (Clicka/Wizzo) ni seguimiento.",
        open_url="https://www.kore.co.il/",
    ),
    PresetDefinition(
        id=ID_JDN,
        name="jdn.co.il",
        domains=JDN_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="jdn.co.il",
        icon="🗞️",
        description="Noticias haredíes JDN (jdn.co.il), con sus fotos propias.",
        notice="Sin redes de publicidad (advertising.jdn.co.il / Clicka) ni incrustados de redes sociales.",
        open_url="https://www.jdn.co.il/",
    ),
    PresetDefinition(
        id=ID_EMESS,
        name="Emess (אמס)",
        domains=EMESS_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="אמס — Emess",
        icon="📻",
        description="Portal haredí de noticias, radio en vivo y videos Emess / Kol Jai (emess.co.il).",
        notice="Sin redes de publicidad (Clicka/Adswizz), estadísticas (Clarity/Cloudflare Insights) ni incrustados de YouTube o redes sociales.",
        open_url="https://www.emess.co.il/",
    ),
    PresetDefinition(
        id=ID_WEB_COMMONS,
        name="Recursos web comunes (fuentes y librerías)",
        domains=WEB_COMMONS_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=True,
        title="Recursos web comunes",
        icon="🧩",
        description=(
            "Fuentes y librerías que usan muchísimos sitios para verse bien (Google Fonts, "
            "cdnjs, jQuery, Bootstrap, Font Awesome). No sirven contenido por sí solos."
        ),
    ),
    PresetDefinition(
        id=ID_CAPTCHA,
        name="Verificación «no soy un robot»",
        domains=CAPTCHA_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=True,
        title="Verificación «no soy un robot»",
        icon="✅",
        description=(
            "Cloudflare Turnstile, hCaptcha y reCAPTCHA (por recaptcha.net), para poder iniciar "
            "sesión o enviar formularios en sitios permitidos. El reCAPTCHA servido desde "
            "www.google.com sigue bloqueado (es el buscador)."
        ),
    ),
    PresetDefinition(
        id=ID_MERCADOPAGO,
        name="Mercado Pago",
        domains=MERCADOPAGO_DOMAINS,
        enabled_by_default=True,
        enabled_on_upgrade=True,
        legacy_domains=(
            "*.mercadopago.com.ar",
            "*.mercadolibre.com.ar",
            "*.mlstatic.com",
            "*.mercadopago.com",
            "mercadolibre.com.ar",
            "www.mercadolibre.com",
        ),
        is_service=True,
        title="Mercado Pago",
        icon="💳",
        description="Pagos y cuenta de Mercado Pago (Argentina), sin abrir Mercado Libre.",
        notice=(
            "Mercado Libre (mercadolibre.com.ar) y Mercado Play quedan cerrados a propósito; "
            "solo se permite el endpoint de inicio de sesión (=www.mercadolibre.com) y API."
        ),
        open_url="https://www.mercadopago.com.ar/",
    ),
    PresetDefinition(
        id=ID_ARCA,
        name="ARCA (Clave Fiscal)",
        domains=ARCA_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="ARCA (Clave Fiscal)",
        icon="🧾",
        description="Ingreso con Clave Fiscal, monotributo y facturación electrónica (ARCA/AFIP).",
        notice=(
            "No abre la portada de noticias www.arca.gob.ar (para evitar banners con fotos). "
            "Si algún servicio específico falta, podés verlo en «Últimos Dominios Bloqueados»."
        ),
        open_url="https://auth.afip.gob.ar/contribuyente_/login.xhtml",
    ),
    PresetDefinition(
        id=ID_MI_ARGENTINA,
        name="Mi Argentina (trámites)",
        domains=MI_ARGENTINA_DOMAINS,
        enabled_by_default=False,
        enabled_on_upgrade=False,
        is_service=True,
        title="Mi Argentina",
        icon="🪪",
        description="Portal personal de trámites y credenciales digitales (mi.argentina.gob.ar).",
        notice=(
            "No abre www.argentina.gob.ar (portada estatal con noticias y fotos de personas): "
            "solo el login y el panel personal."
        ),
        open_url="https://mi.argentina.gob.ar/",
    ),
)

CATALOG_BY_ID: dict[str, PresetDefinition] = {p.id: p for p in CATALOG}
SERVICE_PRESETS: tuple[PresetDefinition, ...] = tuple(p for p in CATALOG if p.is_service)

_BROAD_KOSHER_FORBIDDEN_PROBES: tuple[str, ...] = (
    "googleapis.com",
    "gstatic.com",
    "googleusercontent.com",
    "youtube.com",
    "youtu.be",
    "googlevideo.com",
    "rr1.googlevideo.com",
    "encrypted-tbn0.gstatic.com",
    "youtubei.googleapis.com",
    "play-lh.googleusercontent.com",
    "translate.goog",
    "example-com.translate.goog",
    "play.google.com",
    "aistudio.google.com",
    "notebooklm.google.com",
)


def _to_concrete_probe_host(pattern: str) -> str | None:
    p = pattern.strip().lower().rstrip(".")
    if not p:
        return None
    if p.startswith("="):
        p = p[1:]
    elif p.startswith("*."):
        p = "probe." + p[2:]
    elif p.startswith("."):
        p = p[1:]
    if "*" in p:
        p = p.replace("*", "0")
    return p or None


def _build_kosher_probe_hosts() -> tuple[str, ...]:
    seen: set[str] = set()
    items: list[str] = []

    def _add(host: str | None) -> None:
        if not host:
            return
        h = host.strip().lower().rstrip(".")
        if h and h not in seen:
            seen.add(h)
            items.append(h)

    for base in (
        "google.com",
        "www.google.com",
        "gemini.google.com",
        "www.google.com.ar",
        "www.google.co.il",
        "appsgenaiserver-pa.clients6.google.com",
    ):
        _add(base)
    for pat in KOSHER_BLOCK_DOMAINS:
        _add(_to_concrete_probe_host(pat))
    for broad in _BROAD_KOSHER_FORBIDDEN_PROBES:
        _add(broad)
    return tuple(items)


KOSHER_PROBE_HOSTS: tuple[str, ...] = _build_kosher_probe_hosts()

BLOCKED_NOTES: tuple[tuple[str, str], ...] = (
    ("play.google.com", "Google Play (tienda) y estadísticas de uso: no hace falta para Gmail, Drive, Chat ni Fotos."),
    ("mail-ads.google.com", "Publicidad de Gmail: no hace falta."),
    ("csp.withgoogle.com", "Reportes técnicos de Google: no hace falta."),
    ("workspace.google.com", "Página publicitaria de Google: para entrar usá los botones «Abrir» de Lista Blanca."),
    ("support.google.com", "Centro de ayuda y foros de Google: no hace falta."),
    ("meet.google.com", "Videollamadas (Meet): si las necesitás, activá la tarjeta «Google Meet» en Lista Blanca."),
    (
        "translate.google.com",
        "Google Traductor: si lo necesitás, activá la tarjeta «Google Traductor» en Lista Blanca "
        "(mantiene bloqueado el proxy web *.translate.goog).",
    ),
    ("clicka1.co.il", "Publicidad de kore.co.il (Clicka): no hace falta."),
    ("ads.kore.co.il", "Publicidad de kore.co.il: no hace falta."),
    ("ext.kore.co.il", "Seguimiento de kore.co.il: no hace falta."),
    ("wizzo.media", "Seguimiento de kore.co.il (Wizzo): no hace falta."),
    ("wizzo.co.il", "Promociones/seguimiento de kore.co.il (Wizzo): no hace falta."),
    ("ramzi.co.il", "Seguimiento en kore.co.il: no hace falta."),
    ("advertising.jdn.co.il", "Publicidad de jdn.co.il: no hace falta."),
    (
        "mercadolibre.com.ar",
        "Mercado Libre (marketplace con fotos de productos): cerrado a propósito. "
        "Mercado Pago funciona sin abrir Mercado Libre.",
    ),
    (
        "www.zoom.com",
        "Portada publicitaria de Zoom (con muchas fotos): no hace falta. "
        "Usá el botón «Abrir» de Zoom (app.zoom.us/wc) o la app.",
    ),
    ("chat.sefaria.org", "Asistente de IA de Sefaria: excluido a propósito (Sefaria textos funciona sin esto)."),
    (
        "www.argentina.gob.ar",
        "Portada estatal con noticias y fotos de personas: excluida a propósito. "
        "Mi Argentina (trámites) entra por mi.argentina.gob.ar.",
    ),
    (
        "www.arca.gob.ar",
        "Portada de ARCA con banners: excluida a propósito. Entrá directo con Clave Fiscal (auth.afip.gob.ar).",
    ),
    ("maps.google.com", "Google Maps: no está incluido."),
    ("maps.googleapis.com", "Mapas y Street View: no está incluido."),
    ("maps.gstatic.com", "Mapas: no está incluido."),
    ("streetviewpixels-pa.googleapis.com", "Street View: no está incluido."),
    ("encrypted-tbn*.gstatic.com", "Miniaturas del buscador de imágenes de Google: bloqueado a propósito."),
    ("storage.googleapis.com", "Almacenamiento público de Google Cloud (contenido de cualquiera): no recomendado."),
    ("firebasestorage.googleapis.com", "Archivos públicos de Firebase (contenido de cualquiera): no recomendado."),
    (
        "accounts.youtube.com",
        "Chequeo de sesión del inicio de sesión de Google: lo incluyen los botones de Google (no habilita YouTube).",
    ),
    ("youtube.com", "YouTube: bloqueado a propósito."),
    ("youtube-nocookie.com", "Videos de YouTube incrustados: bloqueado a propósito."),
    ("youtubei.googleapis.com", "YouTube: bloqueado a propósito."),
    ("youtube.googleapis.com", "Reproductor de YouTube: bloqueado a propósito."),
    ("ytimg.com", "Imágenes de YouTube: bloqueado a propósito."),
    ("googlevideo.com", "Videos de YouTube: bloqueado a propósito."),
    ("ggpht.com", "Imágenes de YouTube: bloqueado a propósito."),
    ("youtu.be", "YouTube: bloqueado a propósito."),
    ("tenor.com", "GIFs animados (Tenor): se bloquean a propósito."),
    ("tenor.googleapis.com", "GIFs animados (Tenor): se bloquean a propósito."),
    ("google-analytics.com", "Estadísticas: no hace falta."),
    ("analytics.google.com", "Estadísticas: no hace falta."),
    ("googletagmanager.com", "Estadísticas y publicidad: no hace falta."),
    ("doubleclick.net", "Publicidad: no hace falta."),
    ("googlesyndication.com", "Publicidad: no hace falta."),
    ("googleadservices.com", "Publicidad: no hace falta."),
    ("facebook.net", "Seguimiento de Facebook: no hace falta."),
    ("facebook.com", "Facebook: no hace falta."),
    ("cloudflareinsights.com", "Estadísticas: no hace falta."),
    ("weather2day.co.il", "Widget del clima de prog.co.il: opcional, no incluido."),
    (
        "www.microsoft.com",
        "Sitio de Microsoft. Solo hace falta si un sitio alojado en Azure falla por certificado "
        "(usa www.microsoft.com/pkiops).",
    ),
    (
        "cdn.jsdelivr.net",
        "CDN que sirve archivos de cualquiera (npm/GitHub): permitir solo si un sitio permitido no funciona sin esto.",
    ),
    ("unpkg.com", "CDN que sirve archivos de cualquiera (npm): permitir solo si un sitio permitido no funciona sin esto."),
    (
        "cloudflare-dns.com",
        "«DNS seguro» del navegador (Cloudflare): no hace falta, Squid controla la navegación. No permitir.",
    ),
    (
        "dns.google",
        "«DNS seguro» del navegador (Google): no hace falta, Squid controla la navegación. No permitir.",
    ),
    (
        "use-application-dns.net",
        "Prueba de Firefox para su «DNS seguro»: que quede bloqueada hace que Firefox use el proxy del sistema. No permitir.",
    ),
    ("bing.com", "Bing (buscador de Microsoft): bloqueado a propósito."),
    ("msn.com", "MSN (noticias): bloqueado a propósito."),
    ("copilot.microsoft.com", "Copilot (IA de Microsoft): bloqueado a propósito."),
    ("github.com", "Permitir solo si necesitás acceder a repositorios en GitHub."),
    ("api.github.com", "Permitir solo si necesitás usar la API de GitHub."),
    ("githubusercontent.com", "Permitir solo si necesitás descargar archivos raw de GitHub."),
)


def find_preset(preset_id: str | None) -> PresetDefinition | None:
    if not preset_id:
        return None
    return CATALOG_BY_ID.get(preset_id.strip().lower())


def _starts_with_then_digits(label: str, prefix: str) -> bool:
    if not label.startswith(prefix):
        return False
    return label[len(prefix) :].isdigit() or len(label) == len(prefix)


def looks_like_certificate_infrastructure(host: str | None) -> bool:
    if not host:
        return False
    h = host.strip().lower().rstrip(".")
    parts = h.split(".")
    if len(parts) < 3:
        return False
    first = parts[0]
    return _starts_with_then_digits(first, "ocsp") or _starts_with_then_digits(first, "crl")


def is_kosher_blocked(host: str | None) -> bool:
    from whitelist_core import matches_any  # noqa: E402

    return matches_any(KOSHER_BLOCK_DOMAINS, host)


def covers_kosher_blocked_sites(pattern: str | None) -> bool:
    from whitelist_core import pattern_matches  # noqa: E402

    if not pattern or not pattern.strip():
        return False
    return any(pattern_matches(pattern, probe) for probe in KOSHER_PROBE_HOSTS)


def explain_blocked(host: str | None) -> str | None:
    from whitelist_core import pattern_matches  # noqa: E402

    if not host or not host.strip():
        return None
    if is_kosher_blocked(host):
        return (
            "Bloqueo fijo (buscador de Google, Gemini, proxy de Traductor o Mercado Play): "
            "queda bloqueado aunque se permitan otros servicios."
        )
    for pattern, note in BLOCKED_NOTES:
        if pattern_matches(pattern, host):
            return note
    if looks_like_certificate_infrastructure(host):
        return (
            "Parece un servidor de validación de certificados (OCSP/CRL) de una autoridad certificante: "
            "no es contenido. Conviene permitirlo si un sitio permitido muestra «La conexión no es privada»."
        )
    return None
