"""Empireo design v2, phase 5: the surfaces and states the first pass left out.

`screens.sets()` pulls these in. Copy comes from `apps/web/messages/es.json`; data from the fixtures. Whatever no
fixture backs (a second member, a stored credential, a fresh token, an open proposal) carries the `ejemplo` chip.
"""

from __future__ import annotations

import brand
import build as b
import plate
import screens as s
from build import HANDLE, HEAD, PROJECT, chip, e, icon

REGISTRY = "empireo.studio"
NS = f"{REGISTRY}/{HANDLE}"
EXAMPLE = chip("ejemplo")


def field(label: str, control: str, desc: str = "", error: str = "", cls: str = "") -> str:
    extra = (f'<span class="desc">{desc}</span>' if desc else "") + (f'<span class="error">{icon("x", 13)}{error}</span>' if error else "")
    return f'<label class="field {cls}"><span>{e(label)}</span>{control}{extra}</label>'


def text(value: str = "", placeholder: str = "", attrs: str = "", cls: str = "") -> str:
    return f'<input type="text" class="{cls}" value="{e(value)}" placeholder="{e(placeholder)}" {attrs}>'


def choices(name: str, first: tuple[str, str, str], second: tuple[str, str, str]) -> str:
    def one(ic: str, label: str, note: str, checked: bool) -> str:
        return f'<label class="choice"><input type="radio" name="{name}"{" checked" if checked else ""}><span>{icon(ic, 16)}<b>{label}</b><small>{note}</small></span></label>'

    return f'<fieldset class="field"><legend>Visibilidad</legend><div class="choices">{one(*first, True)}{one(*second, False)}</div></fieldset>'


def primary(label: str, busy: bool = False) -> str:
    if busy:
        return f'<button class="btn primary" type="submit" aria-busy="true">{brand.orbit(20)}<span>{e(label)}</span></button>'
    return f'<button class="btn primary" type="submit">{e(label)}</button>'


def over(screen: str, layer: str) -> str:
    """Put a layer (scrim, toaster) on top of a finished screen."""
    head, tail = screen.rsplit("</article>", 1)
    return f"{head}{layer}</article>{tail}"


def rename(screen: str, old: str, new: str) -> str:
    return screen.replace(f'data-name="{e(old)} ·', f'data-name="{e(new)} ·', 1)


# ——— Onboarding ———
def onboarding(mobile: bool, state: str) -> str:
    bad = state == "invalid"
    value = "Alex Fiorenza" if bad else HANDLE
    form = (
        '<form class="form" onsubmit="return false">'
        + field(
            "Handle",
            text(value, attrs='aria-invalid="true"' if bad else "", cls="mono"),
            "" if bad else f'Minúsculas, dígitos y separadores simples. Tus brains van a vivir bajo <code>{NS}</code>',
            "Minúsculas, dígitos y separadores simples . _ -." if bad else "",
            "short",
        )
        + f'<div class="formrow">{primary("Continuar")}</div></form>'
    )
    body = (
        '<main class="forge page norail narrow"><div class="content">'
        + s.pagehead("Elegí tu handle", "Tu handle nombra tu namespace en el registry y el subject de tu clave en el trust root. Se elige una vez.")
        + form
        + "</div></main>"
    )
    screen = s.plain_shell(mobile, {"rest": "Onboarding", "invalid": "Onboarding, inválido", "confirm": "Onboarding, confirmar"}[state], body)
    if state != "confirm":
        return screen
    dialog = (
        '<div class="scrim"><div class="dialog" role="dialog" aria-label="Confirmá el handle"><h3>Confirmá el handle</h3><p>No podés cambiarlo después.</p>'
        f'<dl><dt>Subject del trust root</dt><dd class="mono">{HANDLE}</dd><dt>Namespace del registry</dt><dd class="mono">{NS}</dd></dl>'
        '<footer><button class="btn ghost" type="button">Volver</button><button class="btn primary" type="button">Elegir este handle</button></footer></div></div>'
    )
    return over(screen, dialog)


# ——— Projects ———
def new_project(mobile: bool, busy: bool) -> str:
    form = (
        '<form class="form" onsubmit="return false">'
        + field("Slug", text(PROJECT["name"], cls="mono"), f'Minúsculas, dígitos y separadores simples. Los repositorios se van a llamar <code>{NS}/{e(PROJECT["name"])}-&lt;brain&gt;</code>', cls="short")
        + field("Nombre", text(PROJECT["name"].capitalize()), cls="short")
        + field("Descripción", f'<textarea rows="2">{e(PROJECT["description"])}</textarea>')
        + f'<div class="formrow">{primary("Creando…" if busy else "Crear proyecto", busy)}<a class="btn quiet" href="#">Cancelar</a></div></form>'
    )
    body = (
        '<main class="forge page norail narrow"><div class="content">'
        + s.pagehead("Proyecto nuevo", "Un proyecto agrupa brains. Su slug forma parte del nombre de cada repositorio que contenga.")
        + form
        + "</div></main>"
    )
    return s.plain_shell(mobile, "Proyecto nuevo, creando" if busy else "Proyecto nuevo", body)


def brain_rows() -> str:
    page = s.projects(False)
    start = page.index('<ul class="brains">')
    return page[start : page.index("</ul>", start) + 5]


def project(mobile: bool, mode: str) -> str:
    name = e(PROJECT["name"])
    linking = mode == "link"
    seg = (
        '<nav class="seg two" aria-label="Sumar un brain">'
        f'<a href="#"{"" if linking else " aria-current=true"}>{icon("plus", 15)}Registrar uno nuevo</a>'
        f'<a href="#"{" aria-current=true" if linking else ""}>{icon("arrow", 15)}Linkear uno externo</a></nav>'
    )
    if linking:
        form = (
            '<form class="form" onsubmit="return false"><p class="muted">Un brain ya publicado en Docker Hub o GHCR. Empireo lo lee ahí; tus pushes siguen yendo ahí.</p>'
            + field("Repositorio", text("docker.io/alexfiorenza/facultad-simulacion", cls="mono"))
            + field("Slug", text("", "simulacion-hub", cls="mono"), cls="short")
            + choices("lv", ("lock", "privado", "miembros del proyecto"), ("globe", "público", "cualquiera lo ve"))
            + field(
                "Credencial",
                f'<button class="sel wide" type="button"><span>lectura anónima</span>{icon("down", 13)}</button>',
                "Solo se ofrecen credenciales guardadas para este host. Agregá una en Configuración · Registries.",
                cls="short",
            )
            + f'<div class="formrow">{primary("Linkear brain")}</div></form>'
        )
    else:
        form = (
            '<form class="form" onsubmit="return false">'
            + field("Slug", text("", "algebra", cls="mono"), f'El repositorio al que la CLI hace push: <code>{NS}/{name}-&lt;slug&gt;</code>', cls="short")
            + field("Descripción", text("", ""))
            + choices("nv", ("lock", "privado", "miembros del proyecto"), ("globe", "público", "cualquiera puede hacer pull"))
            + f'<div class="formrow">{primary("Registrar brain")}</div></form>'
        )
    if mode == "confirm":
        action = '<span class="acts"><button class="btn sm danger" type="button">Confirmar</button><button class="btn sm quiet" type="button">Cancelar</button></span>'
    else:
        action = '<button class="btn sm quiet" type="button" aria-label="Quitar a lucia">Quitar</button>'
    members = (
        f'<ul class="members"><li><span class="avatar sm">A</span><span class="handle">{HANDLE}</span><span class="muted">owner</span></li>'
        f'<li{" class=confirming" if mode == "confirm" else ""}><span class="avatar sm">L</span><span class="handle">lucia</span><span class="muted">maintainer</span>{EXAMPLE}{action}</li></ul>'
        '<form class="form tight" onsubmit="return false">'
        + field("Handle", text("", "handle", cls="mono"))
        + field("Rol", f'<button class="sel wide" type="button"><span>reader</span>{icon("down", 13)}</button>')
        + '<button class="btn" type="submit">Agregar</button></form>'
    )
    body = (
        '<main class="forge page"><div class="content">'
        f'<header class="pagehead"><div><h2 class="title"><a class="muted" href="#">{HANDLE}</a> <span class="muted">/</span> {name}</h2>'
        f'<p class="read">{e(PROJECT["description"])}</p></div></header>'
        f'<section class="box project"><header><b class="fg">Brains</b><span class="push muted">{len(PROJECT["brains"])} brains</span></header>{brain_rows()}</section>'
        f'<section class="plain add"><h2>Sumar un brain</h2>{seg}{form}</section></div>'
        f'<aside class="rail"><section><h2>Miembros</h2>{members}</section>'
        f'<section><h2>Repositorios</h2><p class="mono muted wrap">{NS}/{name}-&lt;brain&gt;</p></section></aside></main>'
    )
    label = {"register": "Project", "link": "Project, linkear", "confirm": "Project, quitar miembro"}[mode]
    return s.plain_shell(mobile, label, body)


# ——— Proposals ———
def proposals() -> tuple[str, str]:
    item = (
        f'<li><div class="rhead">{chip("abierto", "warn")}{EXAMPLE}</div>'
        '<a class="rtitle" href="#"><span class="muted">#1</span> Episodios y procedimientos de la clase del 8 de septiembre</a>'
        f'<div class="rmeta"><span class="handle">@lucia</span><span class="mono">{REGISTRY}/lucia/facultad-simulacion:latest {icon("arrow", 13)} main</span>'
        "<span>39 bloques ofrecidos</span></div></li>"
    )
    form = (
        '<form class="form" onsubmit="return false"><h3>Abrir un proposal</h3><p class="muted">Publicá tu versión en tu propio repositorio primero y nombrala acá.</p>'
        + field("Título", text())
        + field("Repositorio de origen", text("", f"{REGISTRY}/vos/facultad-simulacion", cls="mono"))
        + field("Tag", text("latest", cls="mono"), cls="short")
        + field("Por qué", '<textarea rows="3"></textarea>')
        + f'<div class="formrow">{primary("Abrir proposal")}</div></form>'
    )
    content = (
        s.pagehead(
            "Proposals",
            "Un proposal ofrece un snapshot publicado en otro lado: Empireo lo trae junto a la historia de este brain, planifica la reconciliación y juzga cada "
            "bloque entrante. El merge se hace en la CLI del maintainer; el proposal se cierra solo cuando el head contiene el snapshot ofrecido.",
        )
        + '<p class="notice">Datos de ejemplo: este brain no tiene proposals; el que se lista es inventado para este diseño.</p>'
        + f'<ul class="results">{item}</ul>'
        + form
    )
    rail = (
        '<section><h2>Destino</h2><p class="muted small">Los proposals se planifican contra el head del branch por defecto.</p>'
        f'<dl><dt>branch</dt><dd class="mono">main</dd><dt>head</dt><dd>{b.digest(HEAD["digest"], 12, True)}</dd></dl></section>'
    )
    return content, rail


def proposals_empty() -> tuple[str, str]:
    content, rail = proposals()
    start, end = content.index('<p class="notice">'), content.index("</ul>") + 5
    return content[:start] + f'<div class="emptyrow">{plate.plate("void")}<p>No hay proposals abiertos.</p></div>' + content[end:], rail


# ——— Account settings ———
def settings(mobile: bool, current: str, content: str, label: str) -> str:
    nav = "".join(
        f'<a href="#"{" aria-current=page" if name == current else ""}>{icon(ic, 15)}{name}</a>'
        for name, ic in (("Perfil", "user"), ("Cuenta", "sliders"), ("Facturación", "card"), ("Claves SSH", "key"), ("Tokens de acceso", "lock"), ("Registries", "layers"))
    )
    body = f'<main class="forge page settings"><nav class="sidenav" aria-label="Configuración">{nav}</nav><div class="content">{content}</div></main>'
    return s.plain_shell(mobile, label, body)


def keys(mobile: bool) -> str:
    key = s.TRUST["keys"][0]
    fresh = "SHA256:Zk3nYb0uW2pVtq8RjL5cXeA1sHd7mGf4oT9iKwQxE6B"
    sign = f"printf '%s' '@{HANDLE} on Empireo holds this key (0b9e…)' | ssh-keygen -Y sign -n key@empireo.studio -f ~/.ssh/id_ed25519"
    # a listed key proves nothing: its owner signs for the account, under the row, before signatures read as theirs
    proof = (
        f'<li><span class="name"><span class="digest"><b>{fresh}</b></span>{chip("sin verificar", "warn")}'
        f'<span class="detail">devbox · ssh-ed25519 · manual</span></span><button class="btn sm" type="button" aria-expanded="true">Verificar</button><button class="btn sm" type="button">Quitar</button>'
        '<form class="proof" onsubmit="return false"><p>Cualquiera puede anotar una clave pública, así que las firmas recién se leen como tuyas cuando esta clave firma por vos. Corré esto donde esté la clave privada; si está en otro archivo, cambiá la ruta del final. La clave privada se queda con vos.</p>'
        + s.cmd(sign)
        + field("La firma que imprime", '<textarea class="mono" rows="4" placeholder="-----BEGIN SSH SIGNATURE-----"></textarea>')
        + f'<div class="formrow">{primary("Verificar")}<button class="btn quiet" type="button">Cancelar</button></div></form></li>'
    )
    content = (
        s.pagehead("Claves SSH", "Las claves públicas con las que firmás snapshots. Cuando probás que una clave es tuya, el trust root o la firma que la nombra dice @vos.")
        + f'<ul class="items"><li><span class="name"><span class="digest"><b>{e(key["fingerprint"])}</b></span>{chip("verificada", "ok", "check")}'
        f'<span class="detail">{e(key["key_type"])} · {e(key["subject"])}</span></span><button class="btn sm" type="button">Quitar</button></li>{proof}</ul>'
        '<form class="form" onsubmit="return false"><h3>Agregar una clave</h3>'
        + field("Título", text("", "laptop"), cls="short")
        + field("Clave pública", '<textarea rows="3" placeholder="ssh-ed25519 AAAA… vos@host"></textarea>')
        + f'<div class="formrow">{primary("Agregar clave")}<button class="btn" type="button">{icon("github", 15)}<span>Importar desde GitHub</span></button></div></form>'
    )
    return settings(mobile, "Claves SSH", content, "Claves SSH")


def tokens(mobile: bool, fresh: bool) -> str:
    login = f"vitruvio registry login {REGISTRY} --username {HANDLE} --token-stdin"
    once = (
        f'<section class="once" role="status"><h3>Tu token nuevo {EXAMPLE}</h3>'
        f'<div class="cmd"><code>empi_ejemplo_no_es_un_token_real</code><button class="btn sm" type="button">{icon("copy", 13)}<span>Copiar</span></button></div>'
        f'<p class="muted">Copialo ahora; no se vuelve a mostrar. Después iniciá sesión en la CLI:</p>{s.cmd(login)}</section>'
        if fresh
        else ""
    )
    rows = (("laptop", "empi_a9f3…", "registry:read · registry:write · usado 21 oct 2026 · vence 19 abr 2027"), ("ci", "empi_77c1…", "registry:read · nunca usado"))
    if fresh:
        rows = (("devbox", "empi_ejem…", "registry:read · registry:write · creado recién"),) + rows
    items = "".join(
        f'<li><span class="name"><b>{name}</b> <span class="mono muted">{prefix}</span>{EXAMPLE}<span class="detail">{meta}</span></span>'
        '<button class="btn sm" type="button">Revocar</button></li>'
        for name, prefix, meta in rows
    )
    content = (
        s.pagehead("Tokens de acceso", "Lo que la CLI de vitruvio presenta al registry como contraseña. Un token se muestra una sola vez.")
        + once
        + f'<ul class="items">{items}</ul>'
        '<form class="form" onsubmit="return false"><h3>Token nuevo</h3>'
        + field("Nombre", text("", "laptop"), cls="short")
        + '<label class="check"><input type="checkbox" checked><span>Permitir push <code>registry:write</code></span></label>'
        + f'<div class="formrow">{primary("Crear token")}</div></form>'
    )
    return settings(mobile, "Tokens de acceso", content, "Tokens, recién creado" if fresh else "Tokens de acceso")


def registries(mobile: bool) -> str:
    content = (
        s.pagehead(
            "Registries externos",
            "Tokens de lectura para brains que linkeás desde Docker Hub o GHCR. Guardados cifrados, ofrecidos solo al host para el que se guardaron. "
            "Los repositorios públicos se leen sin token, dentro del límite anónimo del registry.",
        )
        + f'<ul class="items"><li><span class="name"><b>docker hub</b> <span class="mono muted">docker.io · alexfiorenza</span>{EXAMPLE}'
        '<span class="detail">usada 21 oct 2026 · 1 brains linkeados</span></span><button class="btn sm" type="button">Quitar</button></li></ul>'
        '<form class="form" onsubmit="return false"><h3>Agregar una credencial</h3>'
        + field("Registry", f'<button class="sel wide" type="button"><span>docker.io</span>{icon("down", 13)}</button>', cls="short")
        + field("Usuario", text("", "alexfiorenza", cls="mono"), cls="short")
        + field("Access token", text("", "", cls="mono"), "Un access token de solo lectura de ese registry, nunca tu contraseña. No se muestra en ningún lado después de guardarlo.")
        + field("Etiqueta", text("", "docker hub"), cls="short")
        + f'<div class="formrow">{primary("Guardar credencial")}</div></form>'
    )
    return settings(mobile, "Registries", content, "Registries")


def facts(rows: tuple[tuple[str, str], ...], mono: bool = False) -> str:
    cls = ' class="mono"' if mono else ""
    return '<dl class="deflist">' + "".join(f"<div><dt>{name}</dt><dd{cls}>{value}</dd></div>" for name, value in rows) + "</dl>"


def block(title: str, content: str) -> str:
    return f'<section class="plain setblock"><h2>{title}</h2>{content}</section>'


def profile(mobile: bool) -> str:
    content = (
        s.pagehead("Perfil", "Cómo te ven las personas con las que compartís proyectos.")
        + '<form class="form" onsubmit="return false"><div class="field"><span>Foto</span><div class="photo"><span class="avatar lg">A</span>'
        '<div class="photoacts"><div class="formrow"><button class="btn" type="button">Subir una foto</button></div>'
        '<p class="hint">PNG, JPEG, WebP o GIF, hasta 10 MB. Se recorta en círculo.</p></div></div></div>'
        f'<div class="pair">{field("Nombre", text("Ana", ""))}{field("Apellido", text("", ""))}</div>'
        f'<div class="formrow">{primary("Guardar nombre")}</div></form>'
        + block(
            "Handle",
            '<p class="muted">Se elige una vez. Los repositorios y los trust roots lo nombran, así que no puede cambiar.</p>'
            + facts((("Handle", f"@{HANDLE}"), ("Espacio de nombres en el registro", f"{REGISTRY}/{HANDLE}"), ("Sujeto del trust root", f"empireo.studio/{HANDLE}")), True),
        )
    )
    return settings(mobile, "Perfil", content, "Perfil")


def account(mobile: bool, closing: bool) -> str:
    leave = '<button class="btn" type="button">Cerrar mi cuenta…</button>'
    if closing:
        leave = (
            '<form class="form closing" onsubmit="return false"><ul class="losses"><li>Se borran tu proyecto y su brain, para todos sus miembros.</li>'
            f"<li>Se borran tus claves SSH, tus tokens de acceso y tus credenciales de registros.</li><li>@{HANDLE} queda retirado.</li></ul>"
            + field(f"Escribí <code>{HANDLE}</code> para confirmar", text("", "", cls="mono"), cls="short")
            + '<div class="formrow"><button class="btn danger" type="submit">Cerrar la cuenta</button><button class="btn quiet" type="button">Cancelar</button></div></form>'
        )
    content = (
        s.pagehead("Cuenta", "Cómo entrás, dónde tenés la sesión abierta y tu idioma.")
        + block(
            "Formas de entrar",
            facts((("Correo", "vos@example.org"), ("Cuentas conectadas", "GitHub"), ("Contraseña", "Definida"), ("Claves de acceso", "Ninguna"), ("Verificación en dos pasos", "Desactivada")))
            + '<div class="formrow"><button class="btn" type="button">Administrar el acceso</button></div>',
        )
        + block("Sesiones activas", f'<ul class="items"><li><span class="name"><b>Chrome · Macintosh</b> {chip("este dispositivo")}<span class="detail">activa ahora</span></span></li></ul>')
        + block("Idioma", '<nav class="seg two"><a href="#">English</a><a href="#" aria-current="true">Español</a></nav>')
        + block("Cerrar la cuenta", '<p class="muted">Es definitivo: una cuenta cerrada no se reabre, y su handle no se le da a nadie más.</p>' + leave)
    )
    return settings(mobile, "Cuenta", content, "Cuenta, cerrándola" if closing else "Cuenta")


def billing(mobile: bool, subscribed: bool = False) -> str:
    meters = (
        ("Descargas del registro", "Bytes que autorizó el registro. Una capa que la misma cuenta vuelve a descargar enseguida puede contar una sola vez.", "2,1 GB", "de 5,0 GB"),
        ("Búsquedas", "Búsquedas con ranking sobre tus brains.", "3", ""),
        ("Planes de consulta", "Cómo se haría una búsqueda, consultado sin hacerla.", "0", ""),
    )
    rows = "".join(f"<div><dt>{name}<small>{note}</small></dt><dd><b>{value}</b>{f'<small>{more}</small><progress max="5" value="2.1" aria-label="{name}"></progress>' if more else ''}</dd></div>" for name, note, value, more in meters)
    # over the plan, the note under Almacenamiento adds: «3,1 GB por encima del plan. Cuesta USD 0,05 al mes por GB, se
    # cuenta por día y se cobra cada mes.»
    room = '<small>de 25,0 GB</small><progress max="25" value="4.2" aria-label="Almacenamiento"></progress>' if subscribed else ""
    held = (
        f"<div><dt>Almacenamiento<small>Lo que alcanzan las etiquetas de tus brains en el registro, cada capa una sola vez. Se vuelve a contar después de cada push.</small></dt><dd><b>4,2 GB</b>{room}</dd></div>"
        "<div><dt>Brains privados<small>Los que aloja Empireo. Los vinculados no cuentan.</small></dt><dd><b>3</b></dd></div>"
    )
    pager = f'<nav class="pager"><span>Diciembre de 2026</span><a class="btn sm sq" href="#">{icon("left", 14)}</a><button class="btn sm sq" type="button" disabled>{icon("right", 14)}</button></nav>'
    content = (
        s.pagehead("Facturación", "Tu plan, y lo que usaron tus brains cada mes, los haya usado quien los haya usado.")
        + facts((("Plan", "Registro de brains" if subscribed else "Ninguno"), *((("Incluye", "Brains privados ilimitados · 25 GB de almacenamiento · 5 ramas por brain"),) if subscribed else ()), ("Cobros", "Modo de prueba: los pagos pasan por el sandbox de Polar y no se mueve dinero real." if subscribed else "No se está cobrando nada.")))
        + (block("Suscripción", facts((("Estado", '<span class="chip ok">activa</span>'), ("Se renueva el", "26 de enero de 2027"))) + '<div class="formrow"><button class="btn" type="button">Pago y facturas</button><button class="btn" type="button">Cancelar la suscripción</button></div>') if subscribed else "")
        + block(
            f"Alojado ahora {EXAMPLE}",
            f'<dl class="deflist meters">{held}</dl><div class="box"><table class="tbl"><thead><tr><th>Brain</th><th class="num">Almacenamiento</th><th class="num">Ramas</th></tr></thead>'
            f'<tbody><tr><td><a href="#">{PROJECT["name"]}/{PROJECT["brains"][0]["name"]}</a></td><td class="num">4,2 GB</td><td class="num">{"2 de 5" if subscribed else "2"}</td></tr></tbody></table></div>',
        )
        + f'<section class="plain setblock"><div class="monthhead"><h2>Uso {EXAMPLE}</h2>{pager}</div><dl class="deflist meters">{rows}</dl></section>'
        + block(
            "Por brain",
            '<div class="box"><table class="tbl"><thead><tr><th>Brain</th><th class="num">Descargado</th><th class="num">Consultas</th></tr></thead>'
            f'<tbody><tr><td><a href="#">{PROJECT["name"]}/{PROJECT["brains"][0]["name"]}</a></td><td class="num">2,1 GB</td><td class="num">3</td></tr></tbody></table></div>',
        )
    )
    return settings(mobile, "Facturación", content, "Facturación, con suscripción" if subscribed else "Facturación")


# ——— Errors ———
def brain_error() -> tuple[str, str]:
    content = (
        f'<div class="lone inbrain">{plate.plate("off")}<h1>No se pudo leer este brain</h1>'
        '<p class="read">El registry o la API de Empireo fallaron al leerlo. No se cambió nada; el brain sigue como se publicó. Probá de nuevo en un momento.</p>'
        f'<div class="formrow"><a class="btn" href="#">{icon("history", 15)}<span>Reintentar</span></a><a class="btn ghost" href="#">Tus proyectos</a></div>'
        f'<p class="muted small"><span class="mono">Referencia 3120648817</span> {EXAMPLE}</p></div>'
    )
    return content, ""


def app_error(mobile: bool) -> str:
    body = (
        f'<main class="lone">{plate.plate("off")}<h1>No se pudo leer esta página</h1>'
        '<p class="read">Empireo no pudo terminar de leer esta página. No se cambió nada. Probá de nuevo en un momento.</p>'
        f'<div class="formrow"><a class="btn" href="#">{icon("history", 15)}<span>Reintentar</span></a><a class="btn ghost" href="#">Tus proyectos</a></div></main>'
    )
    return s.plain_shell(mobile, "Error de la app", body)


def install_failed() -> tuple[str, str]:
    content = (
        f'<p class="installing bad">{icon("x", 16)}La instalación falló<button class="btn sm ghost" type="button">Reintentar</button></p>'
        f'<div class="notice alert">{icon("download", 16)}<b>Todavía no instalado</b>'
        "<p>La instalación falló y el registry no dio motivo. Reintentá, o releé el brain desde Configuración.</p></div>"
    )
    return content, ""


# ——— Layers, shown where they open ———
def tag_menu() -> str:
    return (
        '<div class="menu" role="listbox" aria-label="tag"><div class="group">Tags</div>'
        f'<div role="option" aria-selected="true">{icon("tag", 14)}<code>latest</code>{icon("check", 14)}<span class="end">main</span></div>'
        f'<div role="option" data-active>{icon("tag", 14)}<code>vitruvio-preflight</code><span class="end">release</span></div></div>'
    )


def command() -> str:
    brains = "".join(
        f'<a role="option" href="#"{" data-active" if i == 0 else ""}>{icon("layers", 15)}<span>{e(x["name"])}</span><span class="end">{HANDLE}/{e(PROJECT["name"])}</span></a>'
        for i, x in enumerate(PROJECT["brains"])
    )
    return (
        f'<div class="scrim top"><div class="command" role="dialog" aria-label="Buscar"><label class="q">{icon("search", 18)}'
        '<input type="text" placeholder="Buscar brains, bloques o acciones" aria-label="Buscar"><kbd>esc</kbd></label>'
        f'<div class="menu" role="listbox"><div class="group">Brains</div>{brains}<div class="group">En simulacion</div>'
        f'<a role="option" href="#">{icon("layers", 15)}<span>Modules</span><span class="end">988</span></a>'
        f'<a role="option" href="#">{icon("history", 15)}<span>History</span><span class="end">67</span></a>'
        f'<a role="option" href="#">{icon("shield", 15)}<span>Trust</span></a><div class="group">Acciones</div>'
        f'<a role="option" href="#">{icon("copy", 15)}<span>Copiar el comando de pull</span></a>'
        f'<a role="option" href="#">{icon("plus", 15)}<span>Proyecto nuevo</span></a></div>'
        "<footer><span><kbd>↑</kbd><kbd>↓</kbd> moverse</span><span><kbd>↵</kbd> abrir</span><span><kbd>esc</kbd> cerrar</span></footer></div></div>"
    )


def layers() -> list[str]:
    overview = b.overview_parts()
    out = []
    for mobile in (False, True):
        base = b.shell_b(mobile, "Overview", "Overview", *overview)
        out.append(rename(base.replace('<details class="install">', '<details class="install" open>', 1), "Overview", "Instalar, abierto"))
        if not mobile:
            sel = b.tag_select()
            opened = sel.replace('<button class="sel"', '<button class="sel" aria-expanded="true"', 1)
            assert sel in base
            out.append(rename(base.replace(sel, f'<span class="anchor">{opened}{tag_menu()}</span>', 1), "Overview", "Selector de tag, abierto"))
        out.append(rename(over(base, command()), "Overview", "Paleta de comandos"))
    toast = f'<div class="toaster"><div class="toast" role="status">{icon("history", 16)}<b>Índice actualizado</b><p><code>latest</code> está <code>published</code>.</p></div></div>'
    for mobile in (False, True):
        out.append(rename(over(b.shell_b(mobile, "Brain settings", "Settings", *s.brain_settings(), "narrow"), toast), "Brain settings", "Toast, tras releer el registry"))
    return out


def sets() -> list[tuple[str, str, str, list[str]]]:
    return [
        (
            "proposals", "Proposals", "Lo ofrecido desde otros brains y el formulario para ofrecer. El tercero es el estado real hoy: sin proposals.",
            s.brain_screen("Proposals", "Proposals", proposals()) + [b.shell_b(False, "Proposals, vacío", "Proposals", *proposals_empty())],
        ),
        (
            "project", "Project", "Los brains de un proyecto, sus miembros, y cómo se suma un brain: registrando uno nuevo o linkeando uno externo.",
            [project(False, "register"), project(True, "register"), project(False, "link"), project(False, "confirm")],
        ),
        ("new-project", "Proyecto nuevo", "El slug queda en el nombre de cada repositorio. A la derecha, mientras se crea.", [new_project(False, False), new_project(True, False), new_project(False, True)]),
        (
            "onboarding", "Onboarding", "Lo primero después de crear la cuenta: elegir el handle, que no se cambia.",
            [onboarding(False, "rest"), onboarding(True, "rest"), onboarding(False, "invalid"), onboarding(False, "confirm"), onboarding(True, "confirm")],
        ),
        (
            "account", "Account settings", "Perfil, cuenta, facturación, claves SSH, tokens de acceso (con el token recién creado) y credenciales de registries externos.",
            [profile(False), profile(True), account(False, False), account(True, True), billing(False), billing(True), billing(False, True), billing(True, True), keys(False), keys(True), tokens(False, True), tokens(True, True), tokens(False, False), registries(False), registries(True)],
        ),
        (
            "errors", "Errores", "Cuando algo falla: el brain, la app o la instalación. Cada uno dice qué pasó y qué hacer. La lámina sale fuera de registro: la segunda tinta corrida.",
            s.brain_screen("Brain ilegible", "Overview", brain_error())
            + [app_error(False), app_error(True)]
            + s.brain_screen("Instalación fallida", "Modules", install_failed()),
        ),
        ("layers", "Capas en contexto", "Lo que se abre encima de una pantalla: instalar, el selector de tag, la paleta de comandos y un toast.", layers()),
    ]
