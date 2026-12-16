"""empireo design v2, phase 4: the component sheet.

Run `python3 design/v2/components.py`; it writes `design/v2/components.html`. Every specimen uses the classes the
screens use (overview.css, screens.css, type.css, brand.css, ui.css), so the sheet cannot drift from them. Where a
component has a shadcn/ui counterpart the sheet names it and the variant, which is what the code handoff will map.
"""

from __future__ import annotations

import re

import brand
import build as b
import screens as s
from build import HEAD, e, icon

PULL = b.PULL
STATES = ("reposo", "hover", "foco", "presionado", "deshabilitado")
STATE_CLASS = {"reposo": "", "hover": "is-hover", "foco": "is-focus", "presionado": "is-active", "deshabilitado": ""}


def cut(html: str, start: str, end: str, count: int = 1) -> str:
    """The first `count` runs of `html` from `start` through `end`."""
    out, pos = [], 0
    for _ in range(count):
        i = html.index(start, pos)
        j = html.index(end, i) + len(end)
        out.append(html[i:j])
        pos = j
    return "".join(out)


def spec(caption: str, html: str, cls: str = "") -> str:
    return f'<figure class="spec {cls}"><div class="sp">{html}</div><figcaption>{caption}</figcaption></figure>'


def mobile(html: str, cls: str = "") -> str:
    return f'<div class="screen m B mframe {cls}">{html}</div>'


def comp(name: str, maps: str, rule: str, body: str, cls: str = "") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (
        f'<article class="comp" id="c-{slug}"><header><h3>{e(name)}</h3><p class="maps">{maps}</p>'
        f'<p class="rule">{rule}</p></header><div class="specs {cls}">{body}</div></article>'
    )


def group(gid: str, title: str, lede: str, comps: str) -> str:
    return f'<section class="grp" id="{gid}"><h2>{e(title)}</h2><p class="muted">{lede}</p>{comps}</section>'


def matrix(head: tuple[str, ...], rows: list[tuple[str, list[str]]]) -> str:
    ths = "".join(f"<th>{e(h)}</th>" for h in head)
    trs = "".join(f'<tr><th scope="row">{label}</th>{"".join(f"<td>{c}</td>" for c in cells)}</tr>' for label, cells in rows)
    return f'<table class="matrix"><thead><tr><th></th>{ths}</tr></thead><tbody>{trs}</tbody></table>'


# ——— actions ———
def button(label: str, cls: str = "", state: str = "reposo", ic: str | None = None, busy: bool = False) -> str:
    attrs = " disabled" if state == "deshabilitado" else ""
    if busy:
        return f'<button class="btn {cls}" type="button" aria-busy="true">{brand.orbit(20)}<span>{e(label)}</span></button>'
    lead = icon(ic, 15) if ic else ""
    return f'<button class="btn {cls} {STATE_CLASS[state]}" type="button"{attrs}>{lead}<span>{e(label)}</span></button>'


def actions() -> str:
    variants = [
        ("primary", "default", "Guardar", None, "Guardando…"),
        ("", "secondary", "Instalar", "download", "Instalando…"),
        ("ghost", "outline", "Releer", "history", "Releyendo…"),
        ("quiet", "ghost", "Copiar", "copy", "Copiando…"),
        ("danger", "destructive", "Revocar", None, "Revocando…"),
    ]
    rows = [
        (
            f'<code>{v or "base"}</code><small>{shad}</small>',
            [button(label, v, st, ic) for st in STATES] + [button(busy, v, busy=True)],
        )
        for v, shad, label, ic, busy in variants
    ]
    rows.append(('<code>link</code><small>link</small>', [f'<button class="btn link {STATE_CLASS[st]}" type="button"{" disabled" if st == "deshabilitado" else ""}>Tokens de acceso</button>' for st in STATES] + [""]))
    sizes = (
        spec("sm · 28", button("Copiar", "sm", ic="copy"))
        + spec("base · 36", button("Instalar", ic="download"))
        + spec("lg · 44", button("Proyecto nuevo", "primary lg", ic="plus"))
        + spec("ícono · 28", f'<button class="btn sm sq" type="button" aria-label="Siguiente">{icon("right", 14)}</button>')
        + spec("ícono sin borde · 44", f'<button class="iconbtn" type="button" aria-label="Buscar">{icon("search", 18)}</button>')
        + spec("390: todo a 44", cls="mob", html=mobile(f'<div class="formrow">{button("Guardar", "primary")}{button("Releer el registry", "ghost", ic="history")}</div>'))
    )
    copy = (
        spec("reposo", f'<button class="btn sm" type="button">{icon("copy", 13)}<span>Copiar</span></button>')
        + spec("copiado, 1,6 s", f'<button class="btn sm done" type="button">{icon("check", 13)}<span>Copiado</span></button>')
    )
    return group(
        "acciones", "Acciones", "Un solo botón primario por pantalla. El rojo lleno es la acción que avanza; lo destructivo va en contorno para no confundirse con él.",
        comp("Button", "shadcn <code>Button</code> · variant", "Seis variantes por seis estados. Presionado encoge al 98 %; cargando reemplaza el ícono por la marca en órbita y bloquea el botón.",
             matrix(STATES + ("cargando",), rows), "wide")
        + comp("Tamaños", "shadcn <code>Button</code> · size", "28 para filas densas, 36 por defecto, 44 para la acción de la página. En mobile todo control mide 44 de alto.", sizes)
        + comp("Copiar", "empireo <code>CopyStatus</code>", "El botón confirma en su propio lugar: cambia a un tilde y vuelve solo. No dispara un toast.", copy),
    )


# ——— forms ———
def field(label: str, control: str, desc: str = "", error: str = "", cls: str = "") -> str:
    extra = (f'<span class="desc">{desc}</span>' if desc else "") + (f'<span class="error">{icon("x", 13)}{error}</span>' if error else "")
    return f'<label class="field {cls}"><span>{e(label)}</span>{control}{extra}</label>'


def forms() -> str:
    def inp(state: str = "", value: str = "", attrs: str = "") -> str:
        return f'<input class="input {state}" type="text" placeholder="laptop" value="{e(value)}" {attrs}>'

    inputs = (
        spec("reposo", field("Título", inp()))
        + spec("hover", field("Título", inp("is-hover")))
        + spec("foco", field("Título", inp("is-focus", "lap")))
        + spec("con valor", field("Título", inp("", "laptop")))
        + spec("inválido", field("Título", inp("", "laptop", 'aria-invalid="true"'), error="No funcionó."))
        + spec("deshabilitado", field("Título", inp("", "laptop", "disabled")))
    )
    area = (
        spec("texto", field("Descripción", f'<textarea rows="2">{e(b.BRAIN.get("description") or "")}</textarea>', "Un cambio de visibilidad rige desde el próximo token del registry, en minutos."), "w2")
        + spec("código", field("Clave pública", '<textarea rows="3" placeholder="ssh-ed25519 AAAA… vos@host"></textarea>'), "w2")
        + spec("búsqueda", f'<label class="search grow">{icon("search", 15)}<input type="search" placeholder="Filtrar por título, subject o id" aria-label="Filtrar"><kbd>/</kbd></label>', "w2")
        + spec("búsqueda con foco", f'<label class="search grow is-focus">{icon("search", 15)}<input type="search" value="variables exógenas" aria-label="Filtrar"><kbd>/</kbd></label>', "w2")
    )
    kinds = [("todos", "80"), ("relation", "48"), ("concept", "12"), ("fact", "10"), ("formula", "4"), ("class", "3"), ("constraint", "3")]
    listbox = '<div class="menu" role="listbox" aria-label="kind">' + "".join(
        f'<div role="option" {"aria-selected=\"true\"" if k == "todos" else ""} class="{"is-hover" if k == "concept" else ""}">{e(k)}'
        f'{icon("check", 14) if k == "todos" else ""}<span class="end">{n}</span></div>'
        for k, n in kinds
    ) + "</div>"
    select = (
        spec("cerrado", f'<button class="sel" type="button"><span>kind: todos</span>{icon("down", 13)}</button>')
        + spec("abierto", f'<div class="stack"><button class="sel" type="button" aria-expanded="true"><span>kind: todos</span>{icon("down", 13)}</button>{listbox}</div>')
        + spec("en formulario", field("Tag por defecto", f'<button class="sel wide" type="button"><span>latest</span>{icon("down", 13)}</button>', cls="short"))
    )
    choice = (
        '<fieldset class="field"><legend>Visibilidad</legend><div class="choices">'
        f'<label class="choice"><input type="radio" name="cv" checked><span>{icon("globe", 16)}<b>público</b><small>cualquiera puede hacer pull</small></span></label>'
        f'<label class="choice is-hover"><input type="radio" name="cv"><span>{icon("lock", 16)}<b>privado</b><small>miembros del proyecto</small></span></label></div></fieldset>'
    )
    toggles = (
        spec("checkbox", '<div class="stack"><label class="check"><input class="cbx" type="checkbox"><span>Permitir push <code>registry:write</code></span></label>'
             '<label class="check"><input class="cbx" type="checkbox" checked><span>Permitir push <code>registry:write</code></span></label>'
             '<label class="check"><input class="cbx is-focus" type="checkbox" checked><span>con foco</span></label>'
             '<label class="check"><input class="cbx" type="checkbox" checked disabled><span class="muted">deshabilitado</span></label></div>')
        + spec("radio", '<div class="stack"><label class="check"><input class="cbx radio" type="radio" name="r1" checked><span>público</span></label>'
               '<label class="check"><input class="cbx radio" type="radio" name="r1"><span>privado</span></label></div>')
        + spec("switch", '<div class="stack"><label class="check"><input class="switch" type="checkbox"><span>apagado</span></label>'
               '<label class="check"><input class="switch" type="checkbox" checked><span>encendido</span></label>'
               '<label class="check"><input class="switch" type="checkbox" checked disabled><span class="muted">deshabilitado</span></label></div>')
        + spec("tarjetas de opción: elegida y hover", choice, "w2")
    )
    return group(
        "formularios", "Formularios", "El rótulo va siempre arriba y visible. El foco se marca con borde rojo y un halo; el error se dice con palabras debajo del campo, no solo con color.",
        comp("Input", "shadcn <code>Input</code> + <code>Field</code>", "38 de alto, 44 en mobile. El placeholder es un ejemplo del valor, nunca el rótulo.", inputs, "six")
        + comp("Textarea y búsqueda", "shadcn <code>Textarea</code> · <code>InputGroup</code>", "Lo que se pega (claves, tokens) va en monoespaciada. La búsqueda lleva la tecla que la enfoca.", area, "two")
        + comp("Select", "shadcn <code>Select</code>", "El disparador dice el valor actual. La lista marca el elegido con un tilde y puede llevar un conteo a la derecha.", select)
        + comp("Checkbox, Radio, Switch", "shadcn <code>Checkbox</code> · <code>RadioGroup</code> · <code>Switch</code>", "Encendido es rojo oscuro, como el primario: el verde queda reservado a los veredictos. Las tarjetas de opción se usan cuando cada alternativa necesita una línea de explicación.", toggles),
    )


# ——— navigation ———
def navigation() -> str:
    tabs_states = (
        '<nav class="tabs line" aria-label="estados"><div class="in">'
        f'<a href="#">{icon("book", 15)}reposo</a><a href="#" class="is-hover">{icon("layers", 15)}hover</a>'
        f'<a href="#" aria-current="page">{icon("history", 15)}actual<span class="count">67</span></a>'
        f'<a href="#" class="is-focus">{icon("shield", 15)}foco</a></div></nav>'
    )
    seg = cut(s.modules()[0], '<nav class="seg"', "</nav>")
    side = cut(s.account(False), '<nav class="sidenav"', "</nav>")
    path = f'<span class="path"><a href="#">{b.HANDLE}</a><span class="sep">/</span><a href="#">{e(b.PROJECT["name"])}</a><span class="sep">/</span><b class="fg">{e(b.BRAIN["name"])}</b></span>'
    pager = (
        f'<span class="pager"><span>1–10 de 264</span><button class="btn sm sq" type="button" aria-label="Anterior" disabled>{icon("left", 14)}</button>'
        f'<button class="btn sm sq" type="button" aria-label="Siguiente">{icon("right", 14)}</button></span>'
    )
    back = f'<a class="back" href="#">{icon("left", 14)}semantic</a>'
    more = f'<a class="more" href="#">Toda la historia · 67 {icon("right", 13)}</a>'
    return group(
        "navegacion", "Navegación", "Lo actual se marca con peso y con una línea o un fondo, nunca solo con color.",
        comp("Tabs", "shadcn <code>Tabs</code> · variant line", "Las pestañas del brain. El contador es parte de la pestaña. En mobile la fila se desplaza y la actual queda a la vista.",
             spec("brain, 1440", f'<div class="B">{b.tabs("line", "Modules")}</div>', "w3") + spec("estados", f'<div class="B">{tabs_states}</div>', "w2")
             + spec("390", cls="mob", html=mobile(b.tabs("line", "History"), "flush")), "three")
        + comp("Segmented", "shadcn <code>ToggleGroup</code>", "Cambia entre pares del mismo nivel sin salir de la página: los cinco módulos.", spec("módulos", seg, "w3"), "three")
        + comp("Sidenav", "shadcn <code>Sidebar</code> (menú)", "Navegación de configuración. En mobile pasa a una fila que se desplaza.", spec("1440", side) + spec("390", cls="mob", html=mobile(side)))
        + comp("Ruta, volver, paginar, seguir", "shadcn <code>Breadcrumb</code> · <code>Pagination</code>", "La ruta nombra dueño, proyecto y brain. Paginar dice el rango y el total.",
               spec("ruta", path) + spec("volver", back) + spec("paginación", pager) + spec("enlace que sigue", more)),
    )


# ——— data ———
def data() -> str:
    chips = (
        spec("neutral", b.chip("concept")) + spec("con ícono", b.chip("público", "", "globe")) + spec("con módulo", f'<span class="chip">{s.sw("semantic")}semantic</span>')
        + spec("veredicto bueno", b.chip("authorized", "ok", "check")) + spec("veredicto en duda", b.chip("unsigned", "warn"))
        + spec("veredicto malo", b.chip("invalid", "bad")) + spec("contador", '<span class="chip count">988</span>') + spec("ejemplo", b.chip("ejemplo"))
    )
    table = s.box('<b class="fg">5 módulos</b><span class="muted">988 bloques en el head</span>', b.modules_table(True).replace("<tbody><tr>", '<tbody><tr class="is-hover">', 1))
    avatars = (
        spec("30", '<a class="avatar" href="#" aria-label="Cuenta">A</a>') + spec("22", '<span class="avatar sm">A</span>')
        + spec("hover", '<a class="avatar is-hover" href="#" aria-label="Cuenta" style="border-color:var(--foreground-faint)">A</a>')
    )
    kv = (
        f'<dl><dt>digest</dt><dd>{b.digest(HEAD["digest"])}</dd><dt>proyecto</dt><dd><a class="more" href="#">{b.HANDLE}/{e(b.PROJECT["name"])}</a></dd>'
        f'<dt>bloques</dt><dd class="num">{HEAD["block_count"]}</dd></dl>'
    )
    sk = (
        '<div class="stack w100"><span class="sk w60"></span><span class="sk w90"></span><span class="sk w40"></span></div>'
    )
    item = cut(s.account(False), '<ul class="items">', "</ul>")
    return group(
        "datos", "Datos", "Números en monoespaciada y alineados a la derecha. Verdigris y ocre solo dicen veredictos.",
        comp("Badge", "shadcn <code>Badge</code>", "Píldora de 22. Los tres colores de veredicto no se usan para nada más.", chips, "eight")
        + comp("Card y Table", "shadcn <code>Card</code> · <code>Table</code>", "La caja lleva cabecera gris con título y un dato. La fila entera reacciona al hover; la primera está en hover.", spec("tabla en caja", f'<div class="B w100">{table}</div>', "w3"), "three")
        + comp("Table en 390", "shadcn <code>Table</code>", "En mobile las columnas secundarias se van y el dato numérico se queda.", spec("390", cls="mob", html=mobile(f'<div class="B">{table}</div>')))
        + comp("Item", "shadcn <code>Item</code>", "Una fila con nombre, datos y una acción a la derecha: claves y tokens.", spec("clave SSH", item, "w3"), "three")
        + comp("Avatar, pares, esqueleto", "shadcn <code>Avatar</code> · <code>Skeleton</code>", "El esqueleto copia la forma de lo que viene y barre de derecha a izquierda.", avatars + spec("pares clave–valor", kv) + spec("esqueleto", sk)),
    )


# ——— overlays and feedback ———
def overlays() -> str:
    tags = '<div class="menu" role="listbox" aria-label="tag">' + (
        f'<div class="group">Tags</div><div role="option" aria-selected="true">{icon("tag", 14)}<code>latest</code>{icon("check", 14)}<span class="end">main</span></div>'
        f'<div role="option" class="is-hover">{icon("tag", 14)}<code>vitruvio-preflight</code><span class="end">release</span></div>'
    ) + "</div>"
    rowmenu = (
        '<div class="menu" role="menu">'
        f'<a role="menuitem" href="#">{icon("copy", 14)}Copiar handle</a><a role="menuitem" href="#" aria-disabled="true">{icon("key", 14)}Cambiar rol</a><hr>'
        f'<a role="menuitem" class="danger" href="#">{icon("x", 14)}Quitar a @lucia</a></div>'
    )
    popover = f'<div class="popover"><p>Traé este brain a tu máquina con la CLI de vitruvio.</p>{s.cmd(PULL).replace("cmd pre", "cmd")}</div>'
    tips = (
        spec("tooltip", '<span class="tip">Copiar digest</span>') + spec("con tecla", '<span class="tip">Buscar <kbd>/</kbd></span>')
        + spec("término de protocolo", '<span class="tip">state: authorized</span>')
    )
    dialog = (
        '<div class="dialog" role="dialog" aria-label="Confirmá el handle"><h3>Confirmá el handle</h3><p>No podés cambiarlo después.</p>'
        f'<footer>{button("Cancelar", "ghost")}{button("Elegir este handle", "primary")}</footer></div>'
    )
    danger = (
        '<div class="dialog" role="alertdialog" aria-label="Quitar a @lucia"><h3>Quitar a @lucia</h3>'
        f'<footer>{button("Cancelar", "ghost")}{button("Confirmar", "danger")}</footer></div>'
    )
    toasts = (
        spec("hecho", f'<div class="toast" role="status">{icon("check", 16)}<b>Guardado.</b></div>')
        + spec("con detalle", f'<div class="toast" role="status">{icon("history", 16)}<b>Índice actualizado</b><p>Todavía no hay nada publicado.</p></div>')
        + spec("falla, con salida", f'<div class="toast bad" role="alert">{icon("x", 16)}<b>No funcionó.</b><p>No se cambió nada.</p>{button("Reintentar", "sm ghost")}</div>')
    )
    alerts = (
        spec("nota", f'<div class="notice alert">{icon("download", 16)}<b>Todavía no instalado</b><p>Bloques, catálogo y búsqueda leen de una copia instalada. La página se actualiza cuando está lista.</p></div>', "w2")
        + spec("en duda", f'<div class="notice alert warn">{icon("key", 16)}<b>claimed</b><p>Una clave se lee claimed cuando está en el trust root y ningún usuario de empireo la registró.</p></div>', "w2")
        + spec("falla", f'<div class="notice alert bad">{icon("x", 16)}<b>No se pudo leer este brain</b><p>El registry o la API de empireo fallaron al leerlo. No se cambió nada; el brain sigue como se publicó.</p></div>', "w2")
    )
    brains = "".join(
        f'<a role="option" href="#" class="{"is-hover" if i == 0 else ""}">{icon("layers", 15)}<span>{e(x["name"])}</span><span class="end">{b.HANDLE}/{e(b.PROJECT["name"])}</span></a>'
        for i, x in enumerate(b.PROJECT["brains"])
    )
    command = (
        f'<div class="command" role="dialog" aria-label="Buscar"><label class="q">{icon("search", 18)}<input type="text" value="" placeholder="Buscar brains, bloques o acciones" aria-label="Buscar"><kbd>esc</kbd></label>'
        f'<div class="menu" role="listbox"><div class="group">Brains</div>{brains}<div class="group">En simulacion</div>'
        f'<a role="option" href="#">{icon("layers", 15)}Modules<span class="end">988</span></a><a role="option" href="#">{icon("history", 15)}History<span class="end">67</span></a>'
        f'<a role="option" href="#">{icon("shield", 15)}Trust</a><div class="group">Acciones</div>'
        f'<a role="option" href="#">{icon("copy", 15)}Copiar el comando de pull</a><a role="option" href="#">{icon("plus", 15)}Proyecto nuevo</a></div>'
        '<footer><span><kbd>↑</kbd><kbd>↓</kbd> moverse</span><span><kbd>↵</kbd> abrir</span><span><kbd>esc</kbd> cerrar</span></footer></div>'
    )
    empty = cut(s.empty_brain()[0], '<section class="emptystate">', "</section>")
    return group(
        "capas", "Capas y avisos", "Todo lo que flota usa el mismo fondo, el borde fuerte y una sombra. Entra en 0,28 s desde su origen y sale más rápido.",
        comp("Menu", "shadcn <code>DropdownMenu</code> · <code>Select</code>", "Filas de 34, 44 en mobile. El hover y el teclado comparten el mismo resaltado. Lo destructivo va último, separado.", spec("selector de tag", tags) + spec("acciones de una fila", rowmenu) + spec("popover: instalar", popover), "three")
        + comp("Tooltip", "shadcn <code>Tooltip</code>", "Papel sobre negro, al revés que el resto, para que no se confunda con una caja. Nombra, no explica.", tips)
        + comp("Dialog", "shadcn <code>Dialog</code> · <code>AlertDialog</code>", "Para lo que no se puede deshacer. El título dice la acción; el botón repite el verbo. En mobile sube desde abajo.",
               spec("confirmación", f'<div class="scrim pad">{dialog}</div>', "w2") + spec("destructivo", f'<div class="scrim pad">{danger}</div>', "w2") + spec("390", cls="mob", html=mobile(f'<div class="scrim tall">{dialog}</div>', "flush")), "two")
        + comp("Toast", "shadcn <code>Sonner</code>", "Solo para lo que pasó fuera de la vista o terminó tarde. Sin verde: un tilde alcanza. La falla trae su salida.", toasts, "two")
        + comp("Alert", "shadcn <code>Alert</code>", "Queda en la página mientras la condición dure. Ocre para lo que está en duda, rojo para lo que falló.", alerts, "two")
        + comp("Command", "shadcn <code>Command</code> · propuesto", f'Se abre con <kbd>/</kbd> o <kbd>⌘K</kbd>. Hoy la app no lo tiene: es una propuesta para llegar a un brain o a una acción sin navegar. {b.chip("propuesto")}', spec("paleta", command, "w2") + spec("390", cls="mob", html=mobile(command, "padded")), "three")
        + comp("Estado vacío", "shadcn <code>Empty</code>", "Dice qué falta y da el comando para que deje de faltar.", spec("brain sin publicar", f'<div class="w100">{empty}</div>', "w3"), "three")
        + comp("Loader", "empireo <code>brand.orbit</code>", "La marca en órbita. Una sola por vista; lo demás espera con esqueletos.",
               spec("página, 72", brand.orbit(72)) + spec("en línea, 26", f'<p class="installing">{brand.orbit(26)}Instalando el head para leerlo en profundidad…</p>', "w2") + spec("en botón, 20", button("Guardando…", "primary", busy=True))),
    )


# ——— empireo's own ———
def own() -> str:
    why_ok = "cada bloque hashea a su id y cada módulo recalcula a su root"
    stamps = (
        spec("bueno", s.stamp("ok", "Integrity", "intacto", why_ok)) + spec("en duda", s.stamp("warn", "Authenticity", "unsigned", "ninguna firma sobre este snapshot"))
        + spec("malo", s.stamp("bad", "Authenticity", "invalid", "la firma no corresponde a este snapshot"))
        + spec("sin juzgar", s.stamp("none", "Integrity", "sin juzgar", "todavía no instalado: no se pudo recalcular"))
        + spec("cargando", '<div class="stamp"><span class="k">Authenticity</span><span class="sk seal" style="width:96px"></span><span class="sk why w80"></span></div>')
    )
    pair = f'<div class="B w100"><div class="headbar">{cut(b.overview_parts()[0], "<div class=\"who\">", "</div>")}{b.stamps()}</div></div>'
    dig = HEAD["digest"]
    digests = (
        spec("corto", b.digest(dig)) + spec("con énfasis", b.digest(dig, 12, True))
        + spec("copiable, hover", f'<button class="digest copy is-hover" type="button" title="{e(dig)}"><span>{b.bare(dig)[:12]}…</span>{icon("copy", 12)}</button>')
        + spec("copiado", f'<button class="digest copy done" type="button"><span>{b.bare(dig)[:12]}…</span>{icon("check", 12)}</button>')
        + spec("entero, parte donde haga falta", f'<span class="digest wrap" style="white-space:normal">{e(dig)}</span>', "w2")
    )
    cmds = (
        spec("reposo", s.cmd(PULL), "w2")
        + spec("copiado", s.cmd(PULL).replace(f'{icon("copy", 13)}<span>Copiar</span>', f'{icon("check", 13)}<span>Copiado</span>').replace('class="btn sm"', 'class="btn sm done"'), "w2")
        + spec("390", cls="mob", html=mobile(s.cmd(PULL)))
    )
    hist = cut(s.history()[0], '<ul class="hist">', "</li>", 1) + cut(cut(s.history()[0], '<ul class="hist">', "</ul>"), "<li", "</li>", 3).split("</li>", 1)[1] + "</ul>"
    rails = spec("riel compacto, en la portada", f'<div class="B d w100">{b.commit_rows(True)}</div>', "w3") + spec("historia completa", hist, "w3")
    brains = cut(s.projects(False), '<ul class="brains">', "</ul>")
    first = brains.index("<li")
    last = brains.rindex("<li")
    brains = brains[:last] + brains[last:].replace("<li", '<li class="is-hover"', 1)
    block = s.block()
    cite = cut(block[0], '<a class="cite"', "</a>")
    recs = cut(block[1], '<ul class="records">', "</ul>")
    comp_bar = cut(b.composition(), '<div class="bar"', "</ul>")
    install = (
        spec("instalando", f'<p class="installing">{brand.orbit(26)}Instalando el head para leerlo en profundidad…</p>', "w2")
        + spec("preparando", f'<p class="installing">{brand.orbit(26)}Preparando la instalación…</p>', "w2")
        + spec("falló", f'<p class="installing bad">{icon("x", 16)}La instalación falló{button("Reintentar", "sm ghost")}</p>', "w2")
    )
    shell = (
        spec("barra, 1440", f'<div class="B bar-d">{b.topbar(False, False)}</div>', "w3")
        + spec("cabecera de brain", f'<div class="B w100">{b.brainhead(False, "Overview")}</div>', "w3")
        + spec("390", cls="mob", html=mobile(b.topbar(False, True) + b.brainhead(True, "Overview"), "flush"))
    )
    return group(
        "propios", "Propios de empireo", "Lo que un forge de brains necesita y ningún kit trae. Parten de los componentes que ya existen en la app.",
        comp("Stamp", "empireo <code>Stamp</code>", "Un veredicto: qué se juzga, la palabra en un recuadro y el motivo. La palabra de protocolo va en inglés.", stamps, "three")
        + comp("VerdictStamps", "empireo <code>VerdictStamps</code>", "Integrity y Authenticity van siempre juntos y nunca se funden en un solo tilde.", spec("en la cabecera del head", pair, "w3"), "three")
        + comp("Digest", "empireo <code>Digest</code>", "Doce caracteres y puntos suspensivos; el valor entero va en el título. Copiable donde alguien lo va a pegar.", digests, "six")
        + comp("CopyCommand", "empireo <code>CopyCommand</code>", "El comando entero, seleccionable, con su botón. Aparece solo donde una tarea lo necesita.", cmds, "two")
        + comp("HistoryRail", "empireo <code>HistoryRail</code>", "El punto rojo es el head. Cada snapshot lleva su veredicto de firma.", rails, "three")
        + comp("BrainRow", "empireo <code>BrainRow</code>", "Nombre y visibilidad, el head si lo hay, y los dos veredictos. La última fila está en hover.", spec("en un proyecto", f'<div class="B w100"><section class="box project">{brains}</section></div>', "w3"), "three")
        + comp("Módulo", "empireo · color de módulo", "Cinco tonos de la misma escala: solo canonical lleva rojo.", spec("muestras", '<div class="chips">' + "".join(f'<span class="chip">{s.sw(m)}{m}</span>' for m in ("canonical", "episodic", "semantic", "procedural", "provenance")) + "</div>", "w2") + spec("composición", f'<div class="stack w100">{comp_bar}</div>'))
        + comp("Cita y provenance", "empireo <code>CanonicalSource</code>", "La cita abre la evidencia. Cada registro de provenance dice qué pasó, quién y cuándo.", spec("cita", f'<div class="w100">{cite}</div>', "w2") + spec("registros", recs))
        + comp("InstallStatus", "empireo <code>InstallStatus</code>", "Una fila discreta bajo las pestañas mientras el head se instala.", install, "two")
        + comp("TopBar y cabecera", "empireo <code>TopBar</code> · <code>BrainTabs</code> · <code>TagSelect</code>", "La barra global, la cabecera del brain y sus pestañas, tal como arman cada pantalla.", shell, "three"),
    )


def page() -> str:
    b.LOCKUP, b.MARK = brand.lockup(), brand.inline(64, small=False, cls="mark")
    # the sheet is not a .screen, so its specimens take the screens' type rules through .sp
    scoped = (b.HERE / "type.css").read_text().replace(".screen.d ", ":is(.screen.d, .sp) ").replace(".screen ", ":is(.screen, .sp) ")
    css = b.CSS + "".join(scoped if n == "type.css" else (b.HERE / n).read_text() for n in ("screens.css", "type.css", "brand.css", "ui.css", "components.css")) + brand.ORBIT_CSS
    groups = [("acciones", "Acciones"), ("formularios", "Formularios"), ("navegacion", "Navegación"), ("datos", "Datos"), ("capas", "Capas y avisos"), ("propios", "Propios")]
    nav = "".join(f'<a href="#{g}">{t}</a>' for g, t in groups)
    body = actions() + forms() + navigation() + data() + overlays() + own()
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>empireo · v2 · componentes</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:ital,wdth,wght@0,62..125,100..900;1,62..125,100..900&family=Chivo+Mono:wght@400;500&display=swap">
<style>{css}</style></head>
<body class="sheet">
<div class="doc">
  <h1>Componentes</h1>
  <p class="lede">Cada componente con sus variantes y sus estados, armado con las mismas clases que las pantallas. Donde existe un equivalente en shadcn/ui, la ficha dice cuál: ese es el mapa para el código.</p>
</div>
<nav class="jump" aria-label="Grupos">{nav}</nav>
{body}
<script>{s.JS}</script>
</body></html>
"""


if __name__ == "__main__":
    out = b.HERE / "components.html"
    out.write_text(page())
    print(f"wrote {out} ({out.stat().st_size} bytes)")
