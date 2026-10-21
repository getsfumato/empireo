#!/usr/bin/env python3
"""Build the phase-2 mocks of empireo from the real `simulacion` fixtures.

Every number, digest, title and verdict on these pages comes from `design/fixtures/simulacion/` (captured with
`vitruvio --json`). The one surface with invented data, the proposal, says so on the page. Output:

    design/mocks/index.html      the hub (published as the artifact page: no document skeleton, by contract)
    design/mocks/{en,es}/*.html  ten surfaces per locale, standalone documents

Run: python3 design/mocks/build.py
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIX = ROOT.parent / "fixtures" / "simulacion"
LOCALES = ("en", "es")
MODULES = ("canonical", "episodic", "semantic", "procedural", "provenance")

FONTS = (
    "https://fonts.googleapis.com/css2?family=Alegreya:ital,wght@0,400;0,500;0,700;1,400;1,500"
    "&family=Alegreya+SC:wght@400;500;700&family=Alegreya+Sans:ital,wght@0,400;0,500;0,700;1,400"
    "&family=Chivo+Mono:wght@400;500&display=swap"
)

# --------------------------------------------------------------------------------------------- data


def load(name: str) -> dict:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))["data"]


STATE = load("brain-state")
HEAD = STATE["snapshot"]
AUTH = load("auth-status")
TRUST = load("auth-trust-root")
ATTR = load("auth-attribution")
HISTORY = load("history")
VERIFY = load("brain-verify")
TAGS = load("dist-tags")
PROJECT = load("project-show")
CATALOG = load("catalog-show")
SEARCH = load("search-variables-exogenas")
RESOLV = load("inspect-resolvability")
BLOCKS = {m: load(f"inspect-blocks-{m}") for m in MODULES}
LINKS = load("inspect-links-semantic-0206ea09")
BLOCK_ID = "sha256:0206ea09ecafc5880202ba4a23d9fd80b86cea1fecd88a5641a288133606e578"
BLOCK = next(r for r in BLOCKS["semantic"]["rows"] if r["block_id"] == BLOCK_ID)
CANON_BY_ID = {r["block_id"]: r for r in BLOCKS["canonical"]["rows"]}
TP2_MD = (FIX / "canonical-tp2-prueba-escritorio.md").read_text(encoding="utf-8")

HANDLE = "afiorenza"
ACTOR = "afiorenza@frba.utn.edu.ar"
BRAIN = "simulacion"
PROJECT_SLUG = "facultad"
REPO = f"empireo.sh/{HANDLE}/{PROJECT_SLUG}-{BRAIN}"
KEY_FP = TRUST["keys"][0]["fingerprint"]


def count(x) -> int:
    return len(x) if isinstance(x, (list, dict)) else int(x or 0)


def short(digest: str, n: int = 8) -> str:
    return digest.split(":")[-1][:n]


def when(iso: str | None, locale: str) -> str:
    if not iso:
        return "—"
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    months = {
        "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "es": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
    }[locale]
    return f"{dt.day} {months[dt.month - 1]} {dt.year}, {dt:%H:%M} UTC"


def kb(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    return f"{n / 1024:.0f} KB"


def e(s) -> str:
    return html.escape(str(s), quote=True)


def first_parent_chain(limit: int) -> list[dict]:
    by = {c["digest"]: c for c in HISTORY["commits"]}
    cur = next((c for c in HISTORY["commits"] if c.get("head")), HISTORY["commits"][0])
    out = []
    while cur and len(out) < limit:
        out.append(cur)
        parents = cur.get("parents") or []
        cur = by.get(parents[0]) if parents else None
    return out


CHAIN = first_parent_chain(9)

# --------------------------------------------------------------------------------------------- copy

T = {
    "en": {
        "tabs": ["Overview", "Modules", "Catalog", "History", "Trust", "Proposals", "Settings"],
        "search": "Search this brain",
        "account": "Account",
        "lang": "Español",
        "integrity": "Integrity",
        "authenticity": "Authenticity",
        "intact": "intact",
        "intact_why": "every block hashes to its id and every module recomputes to its root",
        "authorized_why": "signed over the head by a key the trust root authorises for this change",
        "head": "Head snapshot",
        "parents": "parents",
        "parent": "parent",
        "copy_pull": "Copy pull command",
        "copy_id": "Copy block id",
        "copy_merge": "Copy merge commands",
        "from_cli": "From the CLI",
        "pull_module": "Pull only this module",
        "blocks": "blocks",
        "module": "Module",
        "root": "Merkle root",
        "index": "Travelling index",
        "none": "none",
        "trust_root": "Trust root",
        "revision": "revision",
        "quorum": "govern quorum",
        "signed_by": "Signed by",
        "latest": "Latest commits",
        "all_history": "All history",
        "tags": "Tags and branches",
        "pull": "Pull this brain",
        "copy": "Copy",
        "copied": "Copied",
        "visibility_public": "public",
        "visibility_private": "private",
        "module_desc": {
            "canonical": "What was observed: the sources, byte for byte.",
            "episodic": "What happened, in context. Append-only.",
            "semantic": "What was consolidated: concepts, facts, relations.",
            "procedural": "How a task is done, step by step.",
            "provenance": "Where each block came from, and what became of it.",
        },
        "filter": "Filter by title, detail, subject or id",
        "showing": "Showing",
        "of": "of",
        "title": "Title",
        "kind": "Kind",
        "subject": "Subject",
        "evidence": "Evidence",
        "author": "Author",
        "identity": "Identity",
        "verified": "verified",
        "claimed": "claimed",
        "statement": "Statement",
        "cites": "Cites",
        "source": "Source",
        "locator": "Locator",
        "open_source": "Open the source",
        "provenance": "Provenance",
        "record": "record",
        "derived_from": "derived from",
        "verdict": "verdict",
        "checks": "checks",
        "task": "task",
        "assisted": "assisted by",
        "membership": "Membership",
        "membership_text": "Proven against the semantic root with an inclusion proof of 9 siblings.",
        "raw": "Raw block (JSON)",
        "schemes": "Schemes",
        "classes": "Classes",
        "sources": "sources",
        "unclassified": "Unclassified",
        "entry": "Entry",
        "head_marker": "head",
        "actors": "Actors",
        "assisted_by": "Assisted by",
        "stance": "stance",
        "keys": "Keys in force",
        "fingerprint": "Fingerprint",
        "subject_k": "Subject",
        "scopes": "Scopes",
        "since": "since",
        "active": "active",
        "retired": "retired from",
        "compromised": "compromised from",
        "signatures_head": "Signatures over the head",
        "claimed_scopes": "claimed",
        "held_scopes": "held",
        "outcome": "outcome",
        "pin": "Pin",
        "pinned_text": "pinned by this viewer; a replacement root would be refused",
        "attribution": "Attribution",
        "attribution_text": "Actors named in provenance, compared with the subjects of the keys that signed.",
        "proposals": "Proposals",
        "open": "open",
        "merged": "merged",
        "offered": "Offered snapshot",
        "from": "from",
        "ancestor": "Common ancestor",
        "diff": "Changes by module",
        "added_them": "added by them",
        "added_us": "added by us",
        "removed": "removed",
        "verdicts": "Verdicts, block by block",
        "strategy": "What each strategy keeps",
        "their_sig": "their signature survives",
        "snapshots_kept": "their snapshots kept",
        "merge_cli": "Merge from the CLI",
        "merge_text": "empireo never signs for you. Fetch, reconcile and push from your machine; this page closes itself when the head contains the offered snapshot.",
        "synthetic": "Example data: the offered snapshot and its verdicts are invented for this mock; everything else on the page is real.",
        "ssh_keys": "SSH keys",
        "ssh_text": "Public keys you sign snapshots with. A trust root that lists one of these shows your handle beside the fingerprint.",
        "add_key": "Add key",
        "import_github": "Import from GitHub",
        "tokens": "Personal access tokens",
        "tokens_text": "What the CLI uses to log in to the registry. Shown once.",
        "new_token": "New token",
        "registries": "External registries",
        "registries_text": "Credentials for brains you link from Docker Hub or GHCR, stored encrypted.",
        "login_cli": "Log in from the CLI",
        "projects": "Projects",
        "new_project": "New project",
        "brains": "brains",
        "your_keys": "Your keys",
        "your_tokens": "Your tokens",
        "activity": "Recent activity",
        "landing_tag": "Knowledge that any model can read, and none of them owns.",
        "landing_lede": "Publish a brain from the vitruvio CLI and see it here as a repository: its evidence, what was derived from it, who signed it and what changed.",
        "sign_in": "Sign in",
        "with_github": "Continue with GitHub",
        "with_google": "Continue with Google",
        "with_passkey": "Use a passkey",
        "fact1": "Five modules, one root each",
        "fact1_t": "Canonical, episodic, semantic, procedural, provenance. A snapshot names them all at once.",
        "fact2": "Two verdicts, never one",
        "fact2_t": "Integrity is recomputed from the bytes. Authenticity is a signature checked against the trust root in force.",
        "fact3": "The CLI writes, the web reads",
        "fact3_t": "Nothing here can change a brain or sign for a person. Review here, merge there.",
        "try": "Push your first brain",
        "label_example": "example",
        "last_used": "last used",
        "never": "never",
        "expires": "expires",
        "scope_read": "registry:read",
        "scope_write": "registry:write",
        "host": "Host",
        "user": "User",
        "members": "Members",
        "owner": "owner",
    },
    "es": {
        "tabs": ["Overview", "Modules", "Catalog", "History", "Trust", "Proposals", "Settings"],
        "search": "Buscar en este brain",
        "account": "Cuenta",
        "lang": "English",
        "integrity": "Integrity",
        "authenticity": "Authenticity",
        "intact": "intacto",
        "intact_why": "cada bloque hashea a su id y cada módulo recalcula a su root",
        "authorized_why": "firmado sobre el head por una clave que el trust root autoriza para este cambio",
        "head": "Snapshot head",
        "parents": "parents",
        "parent": "parent",
        "copy_pull": "Copiar comando de pull",
        "copy_id": "Copiar block id",
        "copy_merge": "Copiar comandos de merge",
        "from_cli": "Desde la CLI",
        "pull_module": "Instalar solo este módulo",
        "blocks": "bloques",
        "module": "Módulo",
        "root": "Merkle root",
        "index": "Índice viajero",
        "none": "ninguno",
        "trust_root": "Trust root",
        "revision": "revisión",
        "quorum": "govern quorum",
        "signed_by": "Firmado por",
        "latest": "Últimos commits",
        "all_history": "Toda la historia",
        "tags": "Tags y branches",
        "pull": "Instalar este brain",
        "copy": "Copiar",
        "copied": "Copiado",
        "visibility_public": "público",
        "visibility_private": "privado",
        "module_desc": {
            "canonical": "Lo observado: las fuentes, byte a byte.",
            "episodic": "Lo que ocurrió, en contexto. Solo se agrega.",
            "semantic": "Lo consolidado: conceptos, hechos, relaciones.",
            "procedural": "Cómo se hace una tarea, paso a paso.",
            "provenance": "De dónde salió cada bloque y qué fue de él.",
        },
        "filter": "Filtrar por título, detalle, subject o id",
        "showing": "Mostrando",
        "of": "de",
        "title": "Título",
        "kind": "Kind",
        "subject": "Subject",
        "evidence": "Evidencia",
        "author": "Autor",
        "identity": "Identidad",
        "verified": "verificado",
        "claimed": "declarado",
        "statement": "Enunciado",
        "cites": "Cita",
        "source": "Fuente",
        "locator": "Locator",
        "open_source": "Abrir la fuente",
        "provenance": "Provenance",
        "record": "registro",
        "derived_from": "derivado de",
        "verdict": "veredicto",
        "checks": "checks",
        "task": "task",
        "assisted": "asistido por",
        "membership": "Pertenencia",
        "membership_text": "Probada contra el root semántico con una inclusion proof de 9 hermanos.",
        "raw": "Bloque crudo (JSON)",
        "schemes": "Schemes",
        "classes": "Classes",
        "sources": "fuentes",
        "unclassified": "Sin clasificar",
        "entry": "Entrada",
        "head_marker": "head",
        "actors": "Actores",
        "assisted_by": "Asistido por",
        "stance": "stance",
        "keys": "Claves vigentes",
        "fingerprint": "Fingerprint",
        "subject_k": "Subject",
        "scopes": "Scopes",
        "since": "desde",
        "active": "activa",
        "retired": "retirada desde",
        "compromised": "comprometida desde",
        "signatures_head": "Firmas sobre el head",
        "claimed_scopes": "declarados",
        "held_scopes": "poseídos",
        "outcome": "resultado",
        "pin": "Pin",
        "pinned_text": "anclado por este lector; un root de reemplazo sería rechazado",
        "attribution": "Atribución",
        "attribution_text": "Actores nombrados en provenance, comparados con los subjects de las claves que firmaron.",
        "proposals": "Proposals",
        "open": "abierto",
        "merged": "mergeado",
        "offered": "Snapshot ofrecido",
        "from": "desde",
        "ancestor": "Ancestro común",
        "diff": "Cambios por módulo",
        "added_them": "agregados por ellos",
        "added_us": "agregados por nosotros",
        "removed": "removidos",
        "verdicts": "Veredictos, bloque por bloque",
        "strategy": "Qué conserva cada estrategia",
        "their_sig": "su firma sobrevive",
        "snapshots_kept": "sus snapshots se conservan",
        "merge_cli": "Merge desde la CLI",
        "merge_text": "empireo nunca firma por vos. Fetch, reconcile y push desde tu máquina; esta página se cierra sola cuando el head contiene el snapshot ofrecido.",
        "synthetic": "Datos de ejemplo: el snapshot ofrecido y sus veredictos son inventados para este mock; todo lo demás en la página es real.",
        "ssh_keys": "Claves SSH",
        "ssh_text": "Claves públicas con las que firmás snapshots. Un trust root que liste una de estas muestra tu handle junto al fingerprint.",
        "add_key": "Agregar clave",
        "import_github": "Importar de GitHub",
        "tokens": "Personal access tokens",
        "tokens_text": "Lo que usa la CLI para entrar al registry. Se muestra una sola vez.",
        "new_token": "Nuevo token",
        "registries": "Registries externos",
        "registries_text": "Credenciales para brains que enlazás desde Docker Hub o GHCR, guardadas cifradas.",
        "login_cli": "Entrar desde la CLI",
        "projects": "Proyectos",
        "new_project": "Nuevo proyecto",
        "brains": "brains",
        "your_keys": "Tus claves",
        "your_tokens": "Tus tokens",
        "activity": "Actividad reciente",
        "landing_tag": "Conocimiento que cualquier modelo puede leer y ninguno posee.",
        "landing_lede": "Publicá un brain desde la CLI de vitruvio y velo acá como un repositorio: su evidencia, lo que se derivó de ella, quién lo firmó y qué cambió.",
        "sign_in": "Iniciar sesión",
        "with_github": "Continuar con GitHub",
        "with_google": "Continuar con Google",
        "with_passkey": "Usar una passkey",
        "fact1": "Cinco módulos, un root cada uno",
        "fact1_t": "Canonical, episodic, semantic, procedural, provenance. Un snapshot los nombra a todos a la vez.",
        "fact2": "Dos veredictos, nunca uno",
        "fact2_t": "La integridad se recalcula desde los bytes. La autenticidad es una firma verificada contra el trust root vigente.",
        "fact3": "La CLI escribe, la web lee",
        "fact3_t": "Nada acá puede cambiar un brain ni firmar por una persona. Se revisa acá, se mergea allá.",
        "try": "Publicá tu primer brain",
        "label_example": "ejemplo",
        "last_used": "último uso",
        "never": "nunca",
        "expires": "vence",
        "scope_read": "registry:read",
        "scope_write": "registry:write",
        "host": "Host",
        "user": "Usuario",
        "members": "Miembros",
        "owner": "owner",
    },
}

# Running head and epigraph per surface. Technical names stay on the tabs; the sphere lives in the running head.
RUNHEADS = {
    "landing": ("PARADISO · I", "La gloria di colui che tutto move / per l’universo penetra, e risplende"),
    "projects": ("PARADISO · II · LUNA", "O voi che siete in piccioletta barca, / desiderosi d’ascoltar, seguiti…"),
    "brain": ("PARADISO · XXX · EMPIREO", "luce intellettüal, piena d’amore"),
    "blocks": ("INFERNO · XXVI · STELLE FISSE", "fatti non foste a viver come bruti, / ma per seguir virtute e canoscenza"),
    "block": ("INFERNO · V", "Galeotto fu ’l libro e chi lo scrisse"),
    "catalog": ("PARADISO · X · SOLE", "Leva dunque, lettore, a l’alte rote / teco la vista"),
    "history": ("PARADISO · XXXIII · PRIMO MOBILE", "l’amor che move il sole e l’altre stelle"),
    "trust": ("PARADISO · XVIII · GIOVE", "DILIGITE IUSTITIAM QUI IUDICATIS TERRAM"),
    "proposal": ("PARADISO · V · MERCURIO", "Lo maggior don che Dio per sua larghezza / fesse creando… fu de la volontà la libertate"),
    "settings": ("PURGATORIO · IX · LA PORTA", "Da Pier le tegno; e dissemi ch’i’ erri / anzi ad aprir ch’a tenerla serrata"),
}

PAGE_TITLES = {
    "en": {
        "landing": "empireo", "projects": "Projects", "brain": "Overview", "blocks": "Modules", "block": "Block",
        "catalog": "Catalog", "history": "History", "trust": "Trust", "proposal": "Proposal", "settings": "Settings",
    },
    "es": {
        "landing": "empireo", "projects": "Proyectos", "brain": "Overview", "blocks": "Modules", "block": "Bloque",
        "catalog": "Catalog", "history": "History", "trust": "Trust", "proposal": "Proposal", "settings": "Ajustes",
    },
}

TAB_FILES = ["brain", "blocks", "catalog", "history", "trust", "proposal", "settings"]

# --------------------------------------------------------------------------------------------- css

CSS = r"""
/* empireo mocks. Tokens are measured (see DESIGN.md); the page commits to one dark look: a black cloth binding. */
:root {
  color-scheme: dark;
  --pitch: #14100d; --soot: #1b1714; --smoke: #25211d; --ash: #383430; --cinder: #4f4b46;
  --lit: #f1e3d2; --veiled: #bcaf9e; --muted: #9a8f83; --faint: #8a8075;
  --vermilion: #e32418; --vermilion-lit: #f4543e; --vermilion-pale: #ffb2a3; --robe: #ba2619; --dried: #7b1b16;
  --verdigris: #7d9177; --verdigris-lit: #a2b69b; --verdigris-dim: #5a6d55; --sphere: #2d3f29;
  --ochre: #ae8554; --ochre-lit: #c99e6c; --ochre-ground: #2e2518;
  --text: "Alegreya", "Iowan Old Style", "Palatino Linotype", Georgia, serif;
  --sc: "Alegreya SC", "Alegreya", Georgia, serif;
  --ui: "Alegreya Sans", "Gill Sans", "Segoe UI", system-ui, sans-serif;
  --mono: "Chivo Mono", "SFMono-Regular", Menlo, Consolas, monospace;
  --rule: 1px solid var(--ash);
  --gutter: max(16px, env(safe-area-inset-left, 0px));
  --ease: cubic-bezier(.22,.61,.36,1);
}
*, *::before, *::after { box-sizing: border-box; }
html, body { margin: 0; min-height: 100%; }
body { background: var(--pitch); color: var(--veiled); font: 400 16px/1.5 var(--ui); -webkit-font-smoothing: antialiased; }
::selection { background: var(--dried); color: var(--lit); }
a { color: var(--vermilion-lit); text-decoration: none; text-underline-offset: .18em; }
a:hover { color: var(--lit); text-decoration: underline; }
:focus-visible { outline: 1.5px solid var(--vermilion); outline-offset: 3px; border-radius: 2px; }
code, kbd, .mono { font-family: var(--mono); font-size: .88em; }
.digest { font-family: var(--mono); font-size: .82rem; color: var(--veiled); letter-spacing: .01em; }
.digest b { color: var(--lit); font-weight: 500; }
h1, h2, h3 { color: var(--lit); font-family: var(--text); font-weight: 500; line-height: 1.15; margin: 0; text-wrap: balance; }
h1 { font-size: clamp(1.6rem, 2.6vw, 2.1rem); }
.titleline { display: flex; align-items: baseline; gap: .8rem; flex-wrap: wrap; }
.meta { color: var(--muted); font-size: .92rem; display: flex; gap: .6rem; flex-wrap: wrap; align-items: center; }
h2 { font-size: 1.45rem; }
h2.sc, h3 { font-size: 1.05rem; font-family: var(--sc); font-weight: 500; letter-spacing: .04em; line-height: 1.3; }
h3 { font-size: 1rem; font-family: var(--sc); font-weight: 500; letter-spacing: .04em; }
p { margin: 0; }
p.read { font-family: var(--text); font-size: 1.05rem; line-height: 1.55; max-width: 66ch; color: var(--veiled); }
.lit { color: var(--lit); }
.muted { color: var(--muted); }
.faint { color: var(--faint); }
hr { border: 0; border-top: var(--rule); margin: 0; }
svg.ic { width: 1em; height: 1em; vertical-align: -.15em; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; stroke-linejoin: round; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }

/* top bar */
.top { position: sticky; top: env(safe-area-inset-top, 0px); z-index: 5; background: color-mix(in srgb, var(--pitch) 92%, transparent); backdrop-filter: blur(6px); border-bottom: var(--rule); }
.top .in { display: flex; align-items: center; gap: 1.1rem; min-height: 50px; padding: 0 var(--gutter); }
.wordmark { font-family: var(--text); font-weight: 700; font-size: 1.25rem; letter-spacing: .02em; color: var(--lit); }
.wordmark i { font-style: normal; color: var(--vermilion-lit); }
.crumbs { display: flex; align-items: center; gap: .35rem; font-size: .95rem; min-width: 0; white-space: nowrap; overflow: hidden; }
.crumbs b { overflow: hidden; text-overflow: ellipsis; }
.crumbs span.sep { color: var(--faint); }
.crumbs a { color: var(--veiled); }
.crumbs b { color: var(--lit); font-weight: 500; }
.spacer { flex: 1; }
.search { display: flex; align-items: center; gap: .5rem; border: var(--rule); border-radius: 4px; padding: .3rem .6rem; color: var(--muted); min-width: 14rem; background: var(--soot); }
.search input { background: transparent; border: 0; color: var(--lit); font: inherit; width: 100%; min-width: 0; }
.search kbd { font-size: .76rem; color: var(--faint); border: 1px solid var(--ash); border-radius: 3px; padding: 0 .3rem; }
.sel { background: var(--soot); color: var(--lit); border: var(--rule); border-radius: 4px; padding: .28rem .5rem; font: inherit; font-size: .9rem; }
.avatar { width: 26px; height: 26px; border-radius: 50%; background: var(--sphere); color: var(--lit); display: inline-grid; place-items: center; font-family: var(--sc); font-size: .8rem; }
.lang { font-family: var(--sc); font-size: .8rem; letter-spacing: .04em; color: var(--muted); }

/* tabs */
.tabs { border-bottom: var(--rule); }
.tabs .in { display: flex; gap: .25rem; padding: 0 var(--gutter); overflow-x: auto; scrollbar-width: none; }
.tabs a { display: inline-flex; align-items: center; gap: .4rem; padding: .7rem .7rem .6rem; color: var(--veiled); border-bottom: 2px solid transparent; margin-bottom: -1px; white-space: nowrap; font-size: .95rem; }
.tabs a:hover { color: var(--lit); text-decoration: none; }
.tabs a[aria-current="page"] { color: var(--lit); border-bottom-color: var(--vermilion); }
.tabs .count { font-family: var(--mono); font-size: .76rem; color: var(--muted); background: var(--soot); border: var(--rule); border-radius: 999px; padding: 0 .4rem; }

/* folio: the glossed page */
.folio { display: grid; grid-template-columns: 11rem minmax(0, 1fr) 19rem; gap: 0 2.2rem; padding: 1.6rem var(--gutter) 4rem; max-width: 1400px; margin: 0 auto; }
.folio > .margin { grid-column: 1; }
.folio > .text { grid-column: 2; min-width: 0; display: grid; gap: 1.6rem; align-content: start; }
.folio > .gloss { grid-column: 3; min-width: 0; display: grid; gap: 1.5rem; align-content: start; font-size: .92rem; }
.folio > .text > *, .folio > .gloss > section, .folio > .gloss > div { min-width: 0; }
.gloss .line .who { flex-basis: 100%; }
.folio.two { grid-template-columns: 11rem minmax(0, 1fr); }
.folio.wide { grid-template-columns: 11rem minmax(0, 1fr); }
.runhead { font-family: var(--sc); font-size: .76rem; letter-spacing: .04em; color: var(--muted); position: relative; padding-top: .35rem; }
.runhead .rings { position: absolute; left: -3.4rem; top: -3.2rem; width: 10rem; height: 10rem; pointer-events: none; opacity: .5; }
.runhead b { color: var(--vermilion-lit); font-weight: 500; }
.epigraph { font-family: var(--text); font-style: italic; font-size: .95rem; line-height: 1.4; color: var(--muted); margin-top: .8rem; max-width: 11rem; }
.epigraph small { display: block; font-style: normal; font-family: var(--sc); font-size: .76rem; letter-spacing: .04em; margin-top: .4rem; color: var(--faint); }
.marginal { font-family: var(--sc); font-size: .76rem; letter-spacing: .04em; color: var(--faint); margin-top: 1.6rem; display: grid; gap: .5rem; }
.marginal a { color: var(--muted); }
.gloss h2, .text h2.sc { margin-bottom: .45rem; }
.line { display: flex; flex-wrap: wrap; gap: .35rem .8rem; align-items: baseline; }
.gloss > section { border-top: var(--rule); padding-top: .8rem; }
.gloss dl { margin: 0; display: grid; grid-template-columns: auto 1fr; gap: .25rem .8rem; }
.gloss dt { color: var(--muted); font-family: var(--sc); font-size: .76rem; letter-spacing: .04em; }
.gloss dd { margin: 0; min-width: 0; overflow-wrap: anywhere; }

/* entry (a snapshot as a notebook entry) and stamps (the two verdicts) */
.entry { display: grid; gap: .35rem; }
.entry .no { font-family: var(--sc); letter-spacing: .04em; font-size: .76rem; color: var(--muted); }
.stamps { display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 0 2rem; border-top: var(--rule); border-bottom: var(--rule); }
.stamp { display: grid; grid-template-columns: auto minmax(0, 1fr); grid-template-areas: "k k" "seal why"; gap: .35rem .9rem; align-items: center; padding: .8rem 0; }
.stamp .k { grid-area: k; font-family: var(--sc); letter-spacing: .04em; font-size: .76rem; color: var(--muted); }
.stamp .seal { grid-area: seal; font-family: var(--sc); font-size: 1.1rem; letter-spacing: .04em; line-height: 1; padding: .4rem .75rem .35rem; border: 1.5px solid currentColor; border-radius: 3px; white-space: nowrap; }
.stamp .why { grid-area: why; color: var(--muted); font-family: var(--text); font-style: italic; font-size: .95rem; line-height: 1.35; margin: 0; }
.stamp.ok .seal { color: var(--verdigris-lit); }
.stamp.warn .seal { color: var(--ochre-lit); }
.stamp.bad .seal { color: var(--vermilion-pale); }
.chip { display: inline-flex; align-items: center; gap: .3rem; font-family: var(--sc); font-size: .76rem; letter-spacing: .04em; padding: .1rem .5rem; border-radius: 999px; border: 1px solid var(--ash); color: var(--veiled); white-space: nowrap; }
.chip.ok { color: var(--verdigris-lit); border-color: var(--verdigris-dim); background: var(--sphere); }
.chip.warn { color: var(--ochre-lit); border-color: var(--ochre); background: var(--ochre-ground); }
.chip.bad { color: var(--vermilion-pale); border-color: var(--robe); background: var(--dried); }
.chip.mono { font-family: var(--mono); letter-spacing: 0; text-transform: none; }
.handle { color: var(--lit); font-weight: 500; }
.handle::before { content: "@"; color: var(--muted); }

/* buttons */
.btn { display: inline-flex; align-items: center; gap: .45rem; font: 500 .92rem/1 var(--ui); padding: .55rem .9rem; border-radius: 4px; border: 1px solid var(--ash); background: var(--soot); color: var(--lit); cursor: pointer; transition: background .16s var(--ease), border-color .16s var(--ease); }
.btn:hover { background: var(--smoke); border-color: var(--cinder); text-decoration: none; }
.btn.primary { background: var(--robe); border-color: var(--robe); color: #fff7f0; }
.btn.primary:hover { background: var(--robe); border-color: var(--vermilion-lit); }
.btn.sm { padding: .35rem .6rem; font-size: .82rem; }
.cmd { display: flex; align-items: center; gap: .6rem; background: var(--soot); border: var(--rule); border-radius: 4px; padding: .55rem .7rem; font-family: var(--mono); font-size: .78rem; color: var(--lit); overflow-x: auto; }
.cmd code { flex: 1; min-width: 0; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.5; }
pre.cmd code { white-space: pre; }
.cmd .btn { flex: none; }
pre.cmd { display: block; white-space: pre; line-height: 1.55; }
.cmd.stack { display: grid; gap: .6rem; }
.cmd.stack code { white-space: pre-wrap; }
.cmd.stack .btn { justify-self: start; }

/* tables */
.tbl { width: 100%; border-collapse: collapse; font-size: .9rem; font-variant-numeric: tabular-nums; }
.tbl th { text-align: left; font-family: var(--sc); font-weight: 500; font-size: .76rem; letter-spacing: .04em; color: var(--muted); padding: .45rem 1.1rem .45rem 0; border-bottom: var(--rule); white-space: nowrap; }
.tbl td { padding: .55rem 1.1rem .55rem 0; border-bottom: 1px solid var(--smoke); vertical-align: top; }
.tbl th:last-child, .tbl td:last-child { padding-right: 0; }
.tbl td.t a { color: var(--lit); }
.tbl td.t a:hover { color: var(--vermilion-lit); }
.tbl tr:hover td { background: color-mix(in srgb, var(--soot) 60%, transparent); }
.tbl td.num, .tbl th.num { text-align: right; }
.tbl td.t { color: var(--lit); font-family: var(--text); font-size: 1rem; }
.tbl td.t.w { min-width: 20rem; }
.tbl .detail { display: block; color: var(--muted); font-size: .85rem; max-width: 56ch; }
.scroll { overflow-x: auto; }
.rowtools { display: flex; align-items: center; gap: .8rem; flex-wrap: wrap; }
.rowtools .search { flex: 1; min-width: 12rem; }
.pager { display: flex; align-items: center; gap: .6rem; color: var(--muted); font-size: .85rem; }

/* history rail */
.rail { display: grid; grid-template-columns: 1.4rem minmax(0, 1fr); gap: 0 1rem; }
.rail .dot { position: relative; }
.rail .dot::before { content: ""; position: absolute; left: .62rem; top: 0; bottom: 0; border-left: 1px solid var(--ash); }
.rail .dot::after { content: ""; position: absolute; left: .32rem; top: 1.15rem; width: .7rem; height: .7rem; border-radius: 50%; background: var(--pitch); border: 1.5px solid var(--muted); }
.rail .dot.head::after { background: var(--vermilion); border-color: var(--vermilion); }
.rail .dot.gov::after { border-color: var(--ochre-lit); }
.rail .row { padding: .8rem 0; border-bottom: 1px solid var(--smoke); display: grid; gap: .3rem; }
.rail .row .line { display: flex; flex-wrap: wrap; gap: .5rem 1rem; align-items: baseline; }

/* gloss blocks on the block page */
.apparatus { display: grid; gap: .9rem; }
.rec { display: grid; gap: .2rem; padding: .6rem .8rem; border-left: 1px solid var(--ash); font-size: .88rem; }
.rec .type { font-family: var(--sc); letter-spacing: .04em; font-size: .76rem; color: var(--ochre-lit); }
.rec .type.v { color: var(--verdigris-lit); }
.cite { display: grid; grid-template-columns: auto 1fr; gap: .6rem; padding: .8rem; border: var(--rule); border-radius: 4px; background: var(--soot); align-items: start; }
.cite .ico { width: 2.4rem; height: 2.4rem; display: grid; place-items: center; border: var(--rule); border-radius: 4px; color: var(--muted); font-family: var(--sc); font-size: .76rem; letter-spacing: .04em; }
.source-view { border-left: 1px solid var(--ash); padding: .2rem 0 .2rem 1.2rem; font-family: var(--text); font-size: .98rem; line-height: 1.55; color: var(--veiled); max-width: 66ch; }
.source-view h3 { margin: .4rem 0 .5rem; color: var(--lit); font-weight: 500; font-family: var(--text); font-size: 1.35rem; letter-spacing: 0; }
.source-view ul { margin: .3rem 0 .6rem; padding-left: 1.2rem; }
details > summary { cursor: pointer; color: var(--veiled); font-family: var(--sc); letter-spacing: .04em; font-size: .78rem; }
pre.raw { background: var(--soot); border: var(--rule); border-radius: 4px; padding: .8rem; overflow: auto; font-size: .75rem; line-height: 1.5; color: var(--veiled); margin: .5rem 0 0; }

/* catalog */
.axes { display: grid; gap: 1.2rem; }
.axis { display: grid; gap: .4rem; }
.axis .cls { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: .4rem 1rem; padding: .45rem 0; border-bottom: 1px solid var(--smoke); }
.axis .cls a { color: var(--lit); font-family: var(--text); font-size: 1rem; }
.axis .cls .n { font-family: var(--mono); font-size: .8rem; color: var(--muted); }
.axis .cls.on { background: var(--soot); margin: 0 -.6rem; padding: .45rem .6rem; border-radius: 4px; }

/* forms and lists (settings) */
.form { display: grid; gap: .7rem; max-width: 40rem; }
.form label { display: grid; gap: .3rem; font-family: var(--sc); letter-spacing: .04em; font-size: .76rem; color: var(--muted); }
.form input, .form textarea, .form select { background: var(--soot); border: var(--rule); border-radius: 4px; color: var(--lit); font: 400 .95rem/1.4 var(--ui); padding: .5rem .6rem; }
.form textarea { font-family: var(--mono); font-size: .8rem; min-height: 4.5rem; }
.form .row { display: flex; gap: .6rem; align-items: center; flex-wrap: wrap; }
.list { display: grid; }
.list .it { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: .3rem 1rem; padding: .75rem 0; border-bottom: 1px solid var(--smoke); align-items: center; }
.list .it .d { color: var(--muted); font-size: .85rem; }
.notice { border: 1px solid var(--ochre); background: var(--ochre-ground); color: var(--ochre-lit); border-radius: 4px; padding: .6rem .8rem; font-size: .88rem; }

/* cards (sign-in only) and landing */
.landing { max-width: 1400px; margin: 0 auto; padding: 2.5rem var(--gutter) 5rem; display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, .8fr); gap: 3rem; align-items: start; }
.hero { display: grid; gap: 1.2rem; position: relative; min-width: 0; }
.hero .big { font-family: var(--text); font-weight: 700; font-size: clamp(3rem, 8vw, 5.6rem); line-height: .95; letter-spacing: -.01em; color: var(--lit); }
.hero .big i { font-style: normal; color: var(--vermilion-lit); }
.hero .rings { position: absolute; right: -2rem; top: -3rem; width: 26rem; height: 26rem; pointer-events: none; opacity: .5; }
.facts { display: grid; gap: 1.1rem; margin-top: 1.4rem; max-width: 36rem; }
.fact { display: grid; gap: .2rem; padding-top: .8rem; border-top: 1px solid var(--smoke); }
.fact b { color: var(--lit); font-weight: 500; font-family: var(--text); font-size: 1.05rem; display: block; }
.signin { min-width: 0; border: var(--rule); border-radius: 6px; background: var(--soot); padding: 1.3rem; display: grid; gap: .7rem; max-width: 24rem; justify-self: end; width: 100%; }
.signin .btn { justify-content: center; width: 100%; padding: .7rem; }
.signin .or { text-align: center; font-family: var(--sc); letter-spacing: .04em; font-size: .76rem; color: var(--faint); }

/* dashboard */
.projects { display: grid; gap: 1.2rem; }
.project { border: var(--rule); border-radius: 6px; overflow: hidden; }
.project header { display: flex; align-items: baseline; gap: .8rem; padding: .8rem 1rem; background: var(--soot); border-bottom: var(--rule); flex-wrap: wrap; }
.project header h2 { font-size: 1.15rem; }
.brainrow { display: grid; grid-template-columns: minmax(0, 1.3fr) 7rem minmax(0, 1fr) auto; gap: .6rem 1rem; padding: .7rem 1rem; border-bottom: 1px solid var(--smoke); align-items: center; }
.brainrow:last-child { border-bottom: 0; }
.brainrow .name a { color: var(--lit); font-family: var(--text); font-size: 1.05rem; }
.brainrow .desc { color: var(--muted); font-size: .85rem; }
.brainrow .verdicts { display: flex; gap: .4rem; flex-wrap: wrap; }

@media (max-width: 980px) {
  .folio, .folio.two, .folio.wide { grid-template-columns: minmax(0, 1fr); }
  .folio > .margin, .folio > .text, .folio > .gloss { grid-column: 1; }
  .folio > .margin { display: flex; align-items: baseline; gap: 1.2rem; flex-wrap: wrap; margin-bottom: 1.2rem; }
  .epigraph { margin-top: 0; max-width: none; }
  .marginal { display: none; }
  .landing { grid-template-columns: minmax(0, 1fr); }
  .signin { justify-self: stretch; max-width: none; }
  .hero .rings { display: none; }
  .brainrow { grid-template-columns: minmax(0, 1fr) auto; }
  .brainrow .digest { grid-column: 1 / -1; }
}
@media (max-width: 640px) {
  .top .in { gap: .7rem; }
  .search { display: none; }
  .crumbs { font-size: .9rem; flex: 1; }
  .crumbs .sel { display: none; }
  .crumbs a { overflow: hidden; text-overflow: ellipsis; max-width: 5.5rem; }
  .crumbs b { flex-shrink: 0; }
  .lang .full { display: none; }
  .stamps { grid-template-columns: 1fr; }
  .tbl td.t.w { min-width: 14rem; }
}
@media (min-width: 641px) { .lang .abbr { display: none; } }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
"""

ICONS = """<svg aria-hidden="true" style="position:absolute;width:0;height:0;overflow:hidden">
<symbol id="i-search" viewBox="0 0 24 24"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/></symbol>
<symbol id="i-check" viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></symbol>
<symbol id="i-warn" viewBox="0 0 24 24"><path d="M12 4 2.5 20h19L12 4Z"/><path d="M12 10v4.5M12 17.5v.5"/></symbol>
<symbol id="i-x" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></symbol>
<symbol id="i-key" viewBox="0 0 24 24"><circle cx="8" cy="14" r="4"/><path d="m11 11 9-9M16 6l2 2M13 9l2 2"/></symbol>
<symbol id="i-lock" viewBox="0 0 24 24"><rect x="5" y="11" width="14" height="10" rx="1.5"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></symbol>
<symbol id="i-globe" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.5 3 14.5 0 18M12 3c-3 3.5-3 14.5 0 18"/></symbol>
<symbol id="i-branch" viewBox="0 0 24 24"><circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="9" r="2"/><path d="M6 7v10M18 11c0 4-12 2-12 6"/></symbol>
<symbol id="i-copy" viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="1.5"/><path d="M5 15V5a1 1 0 0 1 1-1h10"/></symbol>
<symbol id="i-chev" viewBox="0 0 24 24"><path d="m9 6 6 6-6 6"/></symbol>
<symbol id="i-chev-l" viewBox="0 0 24 24"><path d="m15 6-6 6 6 6"/></symbol>
<symbol id="i-arrow" viewBox="0 0 24 24"><path d="M4 12h15M13 6l6 6-6 6"/></symbol>
<symbol id="i-doc" viewBox="0 0 24 24"><path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h5M10 17h5"/></symbol>
<symbol id="i-img" viewBox="0 0 24 24"><rect x="4" y="5" width="16" height="14" rx="1.5"/><path d="m4 16 5-5 4 4 3-3 4 4"/><circle cx="15" cy="9" r="1.3"/></symbol>
<symbol id="i-plus" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></symbol>
<symbol id="i-github" viewBox="0 0 24 24"><path d="M12 3a9 9 0 0 0-2.8 17.5c.4.1.6-.2.6-.4v-1.6c-2.5.5-3-1.1-3-1.1-.4-1-1-1.3-1-1.3-.8-.6.1-.6.1-.6.9.1 1.4.9 1.4.9.8 1.4 2.1 1 2.6.8.1-.6.3-1 .6-1.2-2-.2-4.1-1-4.1-4.4 0-1 .3-1.8.9-2.4-.1-.2-.4-1.1.1-2.4 0 0 .8-.2 2.5.9a8.6 8.6 0 0 1 4.6 0c1.7-1.2 2.5-.9 2.5-.9.5 1.3.2 2.2.1 2.4.6.6.9 1.4.9 2.4 0 3.4-2.1 4.2-4.1 4.4.3.3.6.8.6 1.6v2.4c0 .2.2.5.6.4A9 9 0 0 0 12 3Z"/></symbol>
<symbol id="i-google" viewBox="0 0 24 24"><path d="M20 12.2c0-.7-.1-1.2-.2-1.7H12v3.3h4.5a3.9 3.9 0 0 1-1.7 2.6v2.1h2.8c1.6-1.5 2.4-3.7 2.4-6.3Z"/><path d="M12 20c2.3 0 4.2-.8 5.6-2.1l-2.8-2.1c-.8.5-1.7.8-2.8.8-2.2 0-4-1.5-4.7-3.4H4.5v2.2A8.5 8.5 0 0 0 12 20Z"/><path d="M7.3 13.2a5 5 0 0 1 0-3.2V7.8H4.5a8.5 8.5 0 0 0 0 7.6l2.8-2.2Z"/><path d="M12 6.6c1.3 0 2.4.4 3.3 1.3l2.4-2.4A8.5 8.5 0 0 0 4.5 7.8l2.8 2.2C8 8.1 9.8 6.6 12 6.6Z"/></symbol>
<symbol id="i-passkey" viewBox="0 0 24 24"><circle cx="10" cy="8" r="4"/><path d="M3 20c0-3.5 3-6 7-6 1.2 0 2.3.2 3.2.6"/><circle cx="17.5" cy="14.5" r="2.5"/><path d="M17.5 17v4l1.5-1.2M17.5 19.5 16 18.5"/></symbol>
</svg>"""


def ic(name: str) -> str:
    return f'<svg class="ic" aria-hidden="true"><use href="#i-{name}"/></svg>'


SCRIPT = """<script>
(function(){
  for (const b of document.querySelectorAll('[data-copy]')) {
    b.addEventListener('click', async () => {
      const text = b.getAttribute('data-copy'); const label = b.textContent;
      try { await navigator.clipboard.writeText(text); b.textContent = b.getAttribute('data-copied'); }
      catch (err) { const r = document.createRange(); const code = b.parentElement.querySelector('code'); if (code) { r.selectNodeContents(code); const s = getSelection(); s.removeAllRanges(); s.addRange(r); } }
      setTimeout(() => { b.textContent = label; }, 1400);
    });
  }
})();
</script>"""

# --------------------------------------------------------------------------------------------- shell


def topbar(locale: str, page: str, with_crumbs: bool = True, with_search: bool = True) -> str:
    t = T[locale]
    other = "es" if locale == "en" else "en"
    crumbs = ""
    if with_crumbs:
        crumbs = (
            f'<nav class="crumbs" aria-label="breadcrumb"><a href="projects.html">{HANDLE}</a><span class="sep">/</span>'
            f'<a href="projects.html">{PROJECT_SLUG}</a><span class="sep">/</span><b>{BRAIN}</b>'
            f'<select class="sel" aria-label="tag"><option>latest · main</option><option>v1</option></select></nav>'
        )
    return (
        f'<header class="top"><div class="in"><a class="wordmark" href="../index.html">emp<i>i</i>reo</a>{crumbs}'
        f'<span class="spacer"></span>' + (f'<label class="search">{ic("search")}<input id="q-{page}" type="search" placeholder="{e(t["search"])}"><kbd>/</kbd></label>' if with_search else "") +
        f'<a class="lang" href="../{other}/{page}.html" lang="{other}"><span class="full">{t["lang"]}</span><span class="abbr">{other.upper()}</span></a>'
        f'<a class="avatar" href="settings.html" aria-label="{e(t["account"])}">A</a></div></header>'
    )


def tabs(locale: str, current: str) -> str:
    t = T[locale]
    counts = {"blocks": HEAD["block_count"], "proposal": 1}
    out = ['<nav class="tabs" aria-label="brain"><div class="in">']
    for name, file in zip(t["tabs"], TAB_FILES):
        cur = ' aria-current="page"' if file == current else ""
        c = f' <span class="count">{counts[file]}</span>' if file in counts else ""
        out.append(f'<a href="{file}.html"{cur}>{name}{c}</a>')
    out.append("</div></nav>")
    return "".join(out)


RINGS = '<svg class="rings" viewBox="0 0 160 160" aria-hidden="true">' + "".join(
    f'<circle cx="80" cy="80" r="{r}" fill="none" stroke="#f1e3d2" stroke-opacity="{max(0.04, 0.30 - r / 300):.2f}"/>' for r in range(6, 80, 7)
) + '</svg>'


def runhead(page: str, locale: str, extra: str = "") -> str:
    head, verse = RUNHEADS[page]
    parts = head.split(" · ")
    label = f'<span>{" · ".join(parts[:-1])}</span><br><b>{parts[-1]}</b>' if len(parts) > 1 else head
    return (
        f'<aside class="margin"><div class="runhead">{RINGS}{label}</div>'
        f'<p class="epigraph">{e(verse).replace(" / ", "<br>")}<small>Dante</small></p>{extra}</aside>'
    )


def document(locale: str, page: str, body: str, fragment: bool = False) -> str:
    title = f"{PAGE_TITLES[locale][page]} · {BRAIN} · empireo" if page not in ("landing", "projects") else (
        "empireo" if page == "landing" else f"{PAGE_TITLES[locale][page]} · empireo")
    head = f'<title>{e(title)}</title><link rel="stylesheet" href="{FONTS}"><style>{CSS}</style>'
    if fragment:
        return head + ICONS + body + SCRIPT
    return (
        f'<!doctype html><html lang="{locale}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
        f'{head}</head><body>{ICONS}{body}{SCRIPT}</body></html>'
    )


# --------------------------------------------------------------------------------------------- pieces


def stamp(kind: str, k: str, v: str, why: str, icon: str = "") -> str:
    return f'<div class="stamp {kind}"><span class="k">{e(k)}</span><span class="seal">{e(v)}</span><p class="why">{e(why)}</p></div>'


def verdict_stamps(locale: str) -> str:
    t = T[locale]
    sig = AUTH["signatures"][0]
    return (
        '<div class="stamps">'
        + stamp("ok", t["integrity"], t["intact"], t["intact_why"], "check")
        + stamp("ok", t["authenticity"], AUTH["state"], f'{t["authorized_why"]}: {sig["subject"]} ({", ".join(sig["claimed_scopes"])})', "key")
        + "</div>"
    )


def chip(kind: str, text: str, icon: str | None = None) -> str:
    return f'<span class="chip {kind}">{ic(icon) if icon else ""}{e(text)}</span>'


def copy_cmd(cmd: str, locale: str, pre: bool = False, primary: bool = False, label: str | None = None) -> str:
    t = T[locale]
    tag = "pre" if pre else "div"
    cls = "btn primary" if primary else "btn sm"
    return (
        f'<{tag} class="cmd{" stack" if (pre or primary) else ""}"><code>{e(cmd)}</code>'
        f'<button class="{cls}" type="button" data-copy="{e(cmd)}" data-copied="{e(t["copied"])}">{ic("copy")} {e(label or t["copy"])}</button></{tag}>'
    )


def trust_gloss(locale: str) -> str:
    t = T[locale]
    k = TRUST["keys"][0]
    scopes = " ".join(chip("", s) for s in k["scopes"])
    return (
        f'<section><h2 class="sc">{t["trust_root"]}</h2><dl>'
        f'<dt>digest</dt><dd class="digest" title="{e(TRUST["trust_root"]["digest"])}">{short(TRUST["trust_root"]["digest"], 12)}…</dd>'
        f'<dt>{t["revision"]}</dt><dd>{TRUST["trust_root"]["revision"]} · {t["quorum"]} {TRUST["trust_root"]["govern_quorum"]}</dd>'
        f'<dt>{t["signed_by"]}</dt><dd><span class="handle">{HANDLE}</span> <span class="muted">{e(k["subject"])}</span><br>'
        f'<span class="digest" title="{e(k["fingerprint"])}">{e(k["fingerprint"][:19])}…</span></dd>'
        f'<dt>{t["scopes"]}</dt><dd>{scopes}</dd></dl>'
        f'<p style="margin-top:.6rem"><a href="trust.html">{t["tabs"][4]} {ic("chev")}</a></p></section>'
    )


def commit_line(c: dict, locale: str, link: bool = True) -> str:
    t = T[locale]
    actors = ", ".join(a["id"] for a in c.get("actors", [])) or "—"
    auth_kind = "ok" if c.get("authenticity") == "authorized" else ("warn" if c.get("authenticity") in ("unsigned", "attributable") else "bad")
    label = f'<a class="digest" href="history.html" title="{e(c["digest"])}"><b>{short(c["digest"])}</b></a>' if link else f'<span class="digest"><b>{short(c["digest"])}</b></span>'
    return (
        f'<div class="line">{label}<span class="muted">{when(c.get("created_at"), locale)}</span>'
        f'{chip(auth_kind, c.get("authenticity", "unknown"))}<span class="muted who" style="overflow-wrap:anywhere">{e(actors)}</span></div>'
    )


# --------------------------------------------------------------------------------------------- pages


def page_brain(locale: str) -> str:
    t = T[locale]
    desc = PROJECT["brains"][2]["description"]
    modules = "".join(
        f'<tr><td class="t"><a href="blocks.html">{m}</a><span class="detail">{e(t["module_desc"][m])}</span></td>'
        f'<td class="num">{HEAD["modules"][m]["block_count"]}</td>'
        f'<td><span class="digest" title="{e(HEAD["modules"][m]["root"])}">{short(HEAD["modules"][m]["root"], 12)}…</span></td>'
        f'<td class="muted">{("vector · " + HEAD["modules"][m]["embedding_model"].split("@")[0]) if HEAD["modules"][m].get("embedding_model") else t["none"]}</td></tr>'
        for m in MODULES
    )
    head_c = CHAIN[0]
    latest = "".join(f'<div class="row">{commit_line(c, locale)}</div>' for c in CHAIN[:3])
    tags_html = "".join(
        f'<li>{ic("branch") if en["kind"] == "branch" else ""}<span class="mono">{e(en["tag"])}</span> <span class="muted">· {e(en["kind"])}{(" · " + en["branch"]) if en.get("branch") else ""}</span></li>'
        for en in TAGS["entries"]
    )
    pull = f"vitruvio dist pull {REPO} --tag latest"
    text = (
        f'<div class="entry"><div class="titleline"><h1>{BRAIN}</h1>{chip("", t["visibility_public"], "globe")}</div><p class="read">{e(desc)}</p></div>'
        f'<div class="entry"><span class="no">{t["head"]}</span>'
        f'<div class="line"><span class="digest" title="{e(HEAD["digest"])}"><b>{short(HEAD["digest"], 16)}</b>…</span> '
        f'<span class="muted">{when(head_c.get("created_at"), locale)} · {HEAD["block_count"]} {t["blocks"]} · {len(head_c.get("parents") or [])} {t["parent"] if len(head_c.get("parents") or []) == 1 else t["parents"]}</span></div></div>'
        f"{verdict_stamps(locale)}"
        f'<div class="scroll"><table class="tbl"><thead><tr><th>{t["module"]}</th><th class="num">{t["blocks"]}</th><th>{t["root"]}</th><th>{t["index"]}</th></tr></thead><tbody>{modules}</tbody></table></div>'
    )
    gloss = (
        f'<section><h2 class="sc">{t["pull"]}</h2>{copy_cmd(pull, locale, primary=True, label=t["copy_pull"])}</section>'
        + trust_gloss(locale)
        + f'<section><h2 class="sc">{t["latest"]}</h2>{latest}<p style="margin-top:.6rem"><a href="history.html">{t["all_history"]} · {len(HISTORY["commits"])} {ic("chev")}</a></p></section>'
        + f'<section><h2 class="sc">{t["tags"]}</h2><ul style="margin:0;padding-left:1.1rem">{tags_html}</ul></section>'
    )
    body = topbar(locale, "brain") + tabs(locale, "brain") + f'<main class="folio">{runhead("brain", locale)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "brain", body)


def page_blocks(locale: str) -> str:
    t = T[locale]
    sem = BLOCKS["semantic"]
    rows = sem["rows"][:30]
    module_tabs = "".join(
        f'<a class="btn sm{" primary" if m == "semantic" else ""}" href="blocks.html">{m} <span class="mono">{HEAD["modules"][m]["block_count"]}</span></a>'
        for m in MODULES
    )
    trs = []
    for r in rows:
        claim = (r.get("authorship") or {}).get("claims") or [{}]
        actor = claim[0].get("actor", {}).get("id", "—")
        verified = claim[0].get("actor_verified")
        a_chip = chip("ok", t["verified"], "check") if verified else chip("warn", t["claimed"])
        trs.append(
            f'<tr><td class="t w"><a href="block.html">{e(r.get("title") or "untitled")}</a><span class="detail">{e((r.get("detail") or "")[:140])}{"…" if len(r.get("detail") or "") > 140 else ""}</span></td>'
            f'<td>{chip("", r.get("kind") or "—")}</td><td class="muted">{e(r.get("subject")) if r.get("subject") else "<span class=faint>·</span>"}</td>'
            f'<td class="num">{r.get("evidence_count", 0)}</td>'
            f'<td><span class="muted" style="font-size:.85rem">{e(actor)}</span> {a_chip}</td>'
            f'<td><span class="digest" title="{e(r["block_id"])}">{short(r["block_id"])}</span></td></tr>'
        )
    text = (
        f'<div class="entry"><h1>semantic</h1><p class="read">{e(t["module_desc"]["semantic"])}</p>'
        f'<p class="meta"><span class="digest" title="{e(sem["root"])}">root {short(sem["root"], 12)}…</span><span>{sem["block_count"]} {t["blocks"]}</span></p></div>'
        f'<div class="rowtools">{module_tabs}</div>'
        f'<div class="rowtools"><label class="search">{ic("search")}<input id="q-blocks-f" type="search" placeholder="{e(t["filter"])}"></label>'
        f'<span class="pager">{t["showing"]} 1–{len(rows)} {t["of"]} {sem["matched"]} <a class="btn sm" href="#">{ic("chev")}</a></span></div>'
        f'<div class="scroll"><table class="tbl"><thead><tr><th>{t["title"]}</th><th>{t["kind"]}</th><th>{t["subject"]}</th><th class="num">{t["evidence"]}</th><th>{t["author"]}</th><th>{t["identity"]}</th></tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
    )
    kinds = {}
    for r in sem["rows"]:
        kinds[r.get("kind") or "—"] = kinds.get(r.get("kind") or "—", 0) + 1
    kinds_html = "".join(f'<dt>{e(k)}</dt><dd>{v}</dd>' for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]))
    gloss = (
        f'<section><h2 class="sc">{t["pull_module"]}</h2>{copy_cmd(f"vitruvio dist pull {REPO} --tag latest --module semantic", locale, primary=True, label=t["copy"])}</section>'
        f'<section><h2 class="sc">kinds</h2><dl>{kinds_html}</dl><p class="muted" style="margin-top:.5rem;font-size:.8rem">{"of the first 80 rows" if locale == "en" else "de las primeras 80 filas"}</p></section>'
        f'<section><h2 class="sc">{"Resolvable" if locale == "en" else "Resolubles"}</h2><dl>'
        + "".join(f'<dt>{m}</dt><dd>{len(RESOLV["resolvable"].get(m, []))} / {HEAD["modules"][m]["block_count"]}</dd>' for m in MODULES)
        + "</dl></section>"
        + trust_gloss(locale)
    )
    body = topbar(locale, "blocks") + tabs(locale, "blocks") + f'<main class="folio">{runhead("blocks", locale)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "blocks", body)


def page_block(locale: str) -> str:
    t = T[locale]
    r = BLOCK
    links = LINKS["records"]
    derivation = next((x["record"] for x in links if x["record"]["record_type"] == "derivation"), {})
    validation = next((x["record"] for x in links if x["record"]["record_type"] == "validation"), {})
    src_id = (derivation.get("derived_from") or [""])[0]
    src = CANON_BY_ID.get(src_id, {})
    claim = ((r.get("authorship") or {}).get("claims") or [{}])[0]
    recs = []
    for x in links:
        rec = x["record"]
        kind = rec["record_type"]
        assisted = ", ".join(a["id"] for a in rec.get("assisted_by", []))
        extra = ""
        if kind == "derivation":
            extra = f'<span>{t["derived_from"]} <span class="digest" title="{e(src_id)}">{short(src_id)}</span></span>'
        if kind == "validation":
            extra = f'<span>{t["verdict"]} {chip("ok", rec.get("verdict", ""), "check")} · {t["checks"]} <code>{e(", ".join(rec.get("checks", [])))}</code></span>'
        recs.append(
            f'<div class="rec"><span class="type{" v" if kind == "validation" else ""}">{e(kind)} · {t["record"]} {short(x["block_id"])}</span>'
            f'{extra}<span class="muted">{e(rec["actor"]["id"])} ({e(rec["actor"]["kind"])})'
            f'{(" · " + t["assisted"] + " " + e(assisted)) if assisted else ""}</span>'
            f'<span class="muted">{when(rec.get("at"), locale)} · {t["task"]} <span class="digest">{e(rec.get("task", "")[:28])}…</span></span></div>'
        )
    raw = json.dumps(
        {"boltzmann": 1, "memory_type": "semantic", "schema_version": 1, "serialization": "jcs/1",
         "payload": {"kind": r.get("kind"), "label": r.get("title"), "statement": r.get("detail"), "subject": r.get("subject"), "evidence": [src_id]}},
        ensure_ascii=False, indent=2)
    media = src.get("media_type", "")
    icon = "img" if media.startswith("image/") else "doc"
    text = (
        f'<div class="entry"><h1>{e(r.get("title") or "")}</h1>'
        f'<p class="meta"><span>semantic</span>{chip("", r.get("kind") or "")}<span class="digest" title="{e(r["block_id"])}">{short(r["block_id"], 16)}…</span>'
        f'<button class="btn primary sm" type="button" data-copy="{e(r["block_id"])}" data-copied="{e(t["copied"])}">{ic("copy")} {e(t["copy_id"])}</button></p></div>'
        f'<div class="entry"><h2 class="sc">{t["statement"]}</h2><p class="read">{e(r.get("detail") or "")}</p>'
        f'<p class="muted" style="margin-top:.4rem">{t["subject"]}: <span class="lit">{e(r.get("subject") or "—")}</span></p></div>'
        f'<div class="entry"><h2 class="sc">{t["cites"]} · {len(derivation.get("derived_from") or [])}</h2>'
        f'<div class="cite"><span class="ico">{ic(icon)}</span><div><a href="#source">{e(src.get("title") or short(src_id))}</a> '
        f'<span class="muted">· {e(media or "canonical")}{(" · " + kb(src["size"])) if src.get("size") else ""}</span>'
        f'<div class="muted" style="font-size:.85rem;overflow-wrap:anywhere">{e(src.get("origin") or "")}</div>'
        f'<div class="digest" title="{e(src_id)}">{short(src_id, 16)}…</div></div></div></div>'
        f'<div class="entry" id="source"><h2 class="sc">{t["source"]} · normalized view</h2>'
        f'<div class="source-view">{markdown_lite(TP2_MD)}</div>'
        f'<p class="muted" style="font-size:.8rem">{"This viewer shows a markdown canonical source from the same brain (tp2-prueba-escritorio) so the layout can be judged; the PDF the block cites opens as a document." if locale == "en" else "Este visor muestra una fuente canónica en markdown del mismo brain (tp2-prueba-escritorio) para juzgar el layout; el PDF que cita el bloque se abre como documento."}</p></div>'
        f'<details><summary>{t["raw"]}</summary><pre class="raw">{e(raw)}</pre></details>'
    )
    gloss = (
        f'<section><h2 class="sc">{t["provenance"]} · {LINKS["count"]}</h2><div class="apparatus">{"".join(recs)}</div></section>'
        f'<section><h2 class="sc">{t["author"]}</h2><dl><dt>actor</dt><dd><span class="handle">{HANDLE}</span><br><span class="muted">{e(claim.get("actor", {}).get("id", ""))}</span></dd>'
        f'<dt>{t["identity"]}</dt><dd>{chip("ok", t["verified"], "check")}</dd>'
        f'<dt>snapshot</dt><dd class="digest">{short(claim.get("snapshot", ""), 12)}… · {chip("ok", claim.get("snapshot_authenticity", ""))}</dd></dl></section>'
        f'<section><h2 class="sc">{t["membership"]}</h2><p class="muted">{e(t["membership_text"])}</p>'
        f'<p class="digest" style="margin-top:.4rem">root <b>{short(BLOCKS["semantic"]["root"], 12)}</b>…</p></section>'
    )
    marginal = f'<div class="marginal"><a href="blocks.html">{ic("chev-l")} semantic</a></div>'
    body = topbar(locale, "block") + tabs(locale, "blocks") + f'<main class="folio">{runhead("block", locale, marginal)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "block", body)


def markdown_lite(md: str) -> str:
    out, in_list = [], False
    for line in md.splitlines():
        s = line.strip()
        if not s:
            if in_list:
                out.append("</ul>"); in_list = False
            continue
        if s.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            item = e(s[2:])
            while "**" in item:
                item = item.replace("**", "<b>", 1).replace("**", "</b>", 1)
            out.append(f"<li>{item}</li>")
            continue
        if in_list:
            out.append("</ul>"); in_list = False
        if s.startswith("# "):
            out.append(f'<h3>{e(s[2:])}</h3>')
        elif s.startswith("## "):
            out.append(f'<h3>{e(s[3:])}</h3>')
        else:
            out.append(f"<p>{e(s)}</p>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def page_catalog(locale: str) -> str:
    t = T[locale]
    axes = []
    chosen = None
    for scheme in CATALOG["schemes"]:
        classes = []
        for c in scheme["classes"]:
            n = len(c.get("sources") or [])
            on = chosen is None and n >= 5
            if on:
                chosen = c
            classes.append(f'<div class="cls{" on" if on else ""}"><a href="#class">{e(c["label"])}</a><span class="n">{n} {t["sources"]}</span></div>')
        axes.append(f'<div class="axis"><h2 class="sc">{e(scheme["name"])} · {len(scheme["classes"])} {t["classes"].lower()}</h2>{"".join(classes)}</div>')
    srcs = []
    if chosen:
        for sid in chosen.get("sources", []):
            s = CANON_BY_ID.get(sid, {})
            srcs.append(
                f'<tr><td class="t">{e(s.get("title") or short(sid))}</td><td class="muted">{e(s.get("media_type") or "—")}</td>'
                f'<td class="num">{kb(s["size"]) if s.get("size") else "—"}</td><td><span class="digest" title="{e(sid)}">{short(sid)}</span></td></tr>'
            )
    text = (
        f'<div class="entry"><h1>{t["schemes"]}</h1>'
        f'<p class="read">{"Classifications are semantic blocks: a scheme declares an axis, a class is a node on it, a placement files one canonical source. Reorganising moves no evidence." if locale == "en" else "Las clasificaciones son bloques semánticos: un scheme declara un eje, una class es un nodo y un placement archiva una fuente canónica. Reorganizar no mueve evidencia."}</p></div>'
        f'<div class="axes">{"".join(axes)}</div>'
    )
    gloss = ""
    if chosen:
        gloss = (
            f'<section id="class"><h2 class="sc">{e(CATALOG["schemes"][0]["name"])} / {e(chosen["label"])}</h2>'
            f'{copy_cmd(f"vitruvio --project facultad --brain simulacion catalog browse {CATALOG["schemes"][0]["name"]}/{chosen["label"]}", locale, primary=True, label=t["copy"])}'
            f'<p class="digest" title="{e(chosen["class_id"])}">class {short(chosen["class_id"], 12)}…</p>'
            f'<div class="scroll" style="margin-top:.6rem"><table class="tbl"><thead><tr><th>{t["source"]}</th><th>media</th><th class="num">size</th><th>id</th></tr></thead><tbody>{"".join(srcs)}</tbody></table></div></section>'
        )
    body = topbar(locale, "catalog") + tabs(locale, "catalog") + f'<main class="folio">{runhead("catalog", locale)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "catalog", body)


def page_history(locale: str) -> str:
    t = T[locale]
    rows = []
    for i, c in enumerate(CHAIN):
        gov = c.get("trust_root") and i > 0 and c.get("trust_root") != CHAIN[i - 1].get("trust_root")
        cls = "head" if c.get("head") else ("gov" if gov else "")
        parents = " ".join(f'<span class="digest" title="{e(p)}">{short(p)}</span>' for p in (c.get("parents") or [])) or "genesis"
        assisted = ", ".join(a["id"] for a in c.get("assisted_by", []) or [])
        integ = chip("ok", "intact", "check") if c.get("integrity") else chip("bad", "integrity failed", "x")
        rows.append(
            f'<div class="dot {cls}"></div><div class="row">{commit_line(c, locale, link=False)}'
            f'<div class="line"><span class="muted">{t["parents"]}: {parents}</span><span class="muted">{c.get("block_count", "")} {t["blocks"]}</span>{integ}'
            f'{("<span class=muted>" + t["assisted_by"] + " " + e(assisted) + "</span>") if assisted else ""}'
            f'{chip("", t["head_marker"]) if c.get("head") else ""}</div></div>'
        )
    text = (
        f'<div class="entry"><h1>{len(HISTORY["commits"])} snapshots</h1>'
        f'<p class="read">{"Every snapshot names its parents by digest; the chain is the proof of order. The first parent is the history a change was made onto." if locale == "en" else "Cada snapshot nombra a sus parents por digest; la cadena es la prueba del orden. El first parent es la historia sobre la que se hizo un cambio."}</p></div>'
        f'<div class="rowtools"><select class="sel"><option>latest · main</option></select><span class="pager">{t["showing"]} 1–{len(CHAIN)} {t["of"]} {len(HISTORY["commits"])}</span></div>'
        f'<div class="rail">{"".join(rows)}</div>'
    )
    gloss = (
        f'<section><h2 class="sc">{t["from_cli"]}</h2>{copy_cmd("vitruvio --project facultad --brain simulacion history --graph", locale, primary=True, label=t["copy"])}</section>'
        f'<section><h2 class="sc">retained</h2><p class="muted">{count(HISTORY.get("retained"))} {"retained roots" if locale == "en" else "roots retenidos"} · {count(HISTORY.get("reachable"))} {"reachable" if locale == "en" else "alcanzables"}</p></section>'
        + trust_gloss(locale)
    )
    body = topbar(locale, "history") + tabs(locale, "history") + f'<main class="folio">{runhead("history", locale)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "history", body)


def page_trust(locale: str) -> str:
    t = T[locale]
    keys = "".join(
        f'<tr><td><span class="digest" title="{e(k["fingerprint"])}"><b>{e(k["fingerprint"][:23])}</b>…</span><span class="detail mono">{e(k["key_type"])}</span></td>'
        f'<td><span class="handle">{HANDLE}</span><span class="detail">{e(k.get("subject") or "")}</span></td>'
        f'<td>{" ".join(chip("", s) for s in k["scopes"])}</td>'
        f'<td class="num">{k["since"]}</td><td>{chip("ok", t["active"], "check") if k.get("active") else chip("warn", t["retired"])}</td></tr>'
        for k in TRUST["keys"]
    )
    sigs = "".join(
        f'<tr><td><span class="digest" title="{e(s["key"])}"><b>{e(s["key"][:23])}</b>…</span></td><td><span class="handle">{HANDLE}</span><span class="detail">{e(s.get("subject") or "")}</span></td>'
        f'<td>{" ".join(chip("", x) for x in s["claimed_scopes"])}</td><td class="muted">{e(", ".join(s["held_scopes"]))}</td><td>{chip("ok", s["outcome"], "check")}</td></tr>'
        for s in AUTH["signatures"]
    )
    tr = TRUST["trust_root"]
    text = (
        f'<div class="entry"><h1>{t["trust_root"]}</h1>'
        f'<p class="read">{"The keys authorised to sign for this brain travel inside every snapshot. A verifier asks one question per signature: was this key authorised, with the scope the change required, at this position in the chain?" if locale == "en" else "Las claves autorizadas a firmar este brain viajan dentro de cada snapshot. El verificador hace una pregunta por firma: ¿estaba esta clave autorizada, con el scope que el cambio requería, en esta posición de la cadena?"}</p></div>'
        f'<div class="stamps">{stamp("ok", t["authenticity"], AUTH["state"], f"{t["signatures_head"].lower()}: {len(AUTH["signatures"])} · required {AUTH["signatures_required"]}", "key")}'
        f'{stamp("ok", t["pin"], "pinned", t["pinned_text"], "lock")}</div>'
        f'<div class="entry"><h2 class="sc">{t["keys"]} · {t["revision"]} {tr["revision"]}</h2><div class="scroll"><table class="tbl"><thead><tr><th>{t["fingerprint"]}</th><th>{t["subject_k"]}</th><th>{t["scopes"]}</th><th class="num">{t["since"]}</th><th></th></tr></thead><tbody>{keys}</tbody></table></div></div>'
        f'<div class="entry"><h2 class="sc">{t["signatures_head"]}</h2><div class="scroll"><table class="tbl"><thead><tr><th>key</th><th>{t["subject_k"]}</th><th>{t["claimed_scopes"]}</th><th>{t["held_scopes"]}</th><th>{t["outcome"]}</th></tr></thead><tbody>{sigs}</tbody></table></div></div>'
    )
    verified = ", ".join(ATTR.get("verified", [])) or "—"
    gloss = (
        f'<section><h2 class="sc">{t["trust_root"]}</h2><dl><dt>digest</dt><dd class="digest" title="{e(tr["digest"])}">{short(tr["digest"], 16)}…</dd>'
        f'<dt>namespace</dt><dd class="mono">{e(tr["namespace"])}</dd><dt>{t["quorum"]}</dt><dd>{tr["govern_quorum"]}</dd>'
        f'<dt>required scopes</dt><dd>{" ".join(chip("", s) for s in AUTH["required_scopes"])}</dd></dl></section>'
        f'<section><h2 class="sc">{t["from_cli"]}</h2>{copy_cmd("vitruvio --project facultad --brain simulacion auth status", locale, primary=True, label=t["copy"])}</section>'
        f'<section><h2 class="sc">{t["attribution"]}</h2><p class="muted">{e(t["attribution_text"])}</p><dl style="margin-top:.5rem"><dt>{t["verified"]}</dt><dd>{e(verified)}</dd><dt>asserted</dt><dd>{len(ATTR.get("asserted", []))}</dd><dt>legacy</dt><dd>{len(ATTR.get("legacy", []))}</dd></dl></section>'
    )
    body = topbar(locale, "trust") + tabs(locale, "trust") + f'<main class="folio">{runhead("trust", locale)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "trust", body)


def page_proposal(locale: str) -> str:
    t = T[locale]
    sem = BLOCKS["semantic"]["rows"]
    offered = "sha256:3c9e4f1a7b2d8e5c6a0f9d4b1e7c2a8f5d3b6e9c0a1f4d7b2e8c5a9f3d6b1e4c"
    ancestor = HEAD["digest"]
    verdict_rows = [
        ("validated", sem[5], "ok"), ("validated", sem[9], "ok"), ("contradicted", sem[12], "bad"),
        ("pending_review", sem[17], "warn"), ("validated", sem[21], "ok"), ("rejected", sem[25], "bad"),
    ]
    vr = "".join(
        f'<tr><td class="t">{e(r.get("title") or "")}<span class="detail">{e((r.get("detail") or "")[:110])}…</span></td><td>{chip("", r.get("kind") or "")}</td>'
        f'<td>{chip(k, v, "check" if k == "ok" else ("warn" if k == "warn" else "x"))}</td>'
        f'<td class="muted" style="font-size:.85rem">{"conflicts with " + short(sem[3]["block_id"]) if v == "contradicted" else ("duplicate of " + short(sem[7]["block_id"]) if v == "rejected" else ("needs a person" if v == "pending_review" and locale == "en" else ("necesita una persona" if v == "pending_review" else "")))}</td></tr>'
        for v, r, k in verdict_rows
    )
    strategies = "".join(
        f'<tr><td class="t">{s}</td><td class="num">{p}</td><td>{chip("ok" if keep else "warn", "yes" if keep else "no")}</td><td>{chip("ok" if sig else "warn", "yes" if sig else "no")}</td></tr>'
        for s, p, keep, sig in (("merge", 2, True, True), ("rebase", 1, False, False), ("squash", 1, False, False))
    )
    merge_cmd = (
        "vitruvio --project facultad --brain simulacion \\\n"
        "  dist fetch empireo.sh/lucia/facultad-simulacion --tag latest --no-reconcile\n"
        f"vitruvio --project facultad --brain simulacion reconcile plan {short(offered, 12)}\n"
        "vitruvio --project facultad --brain simulacion reconcile merge\n"
        "vitruvio --project facultad --brain simulacion dist push"
    )
    text = (
        f'<div class="entry"><div class="titleline"><h1>#1 · {"Episodes and procedures from the class of 8 September" if locale == "en" else "Episodios y procedimientos de la clase del 8 de septiembre"}</h1>{chip("warn", t["open"])}{chip("", t["label_example"])}</div>'
        f'<p class="meta"><span><span class="handle">lucia</span> {t["from"]} <span class="mono">empireo.sh/lucia/facultad-simulacion</span></span><span><span class="mono">latest</span> {ic("arrow")} <span class="mono">main</span></span></p></div>'
        f'<div class="notice">{e(t["synthetic"])}</div>'
        f'<div class="stamps">{stamp("ok", t["integrity"], t["intact"], "every offered block hashes to its id and every module recomputes to the root the offered snapshot names" if locale == "en" else "cada bloque ofrecido hashea a su id y cada módulo recalcula al root que nombra el snapshot ofrecido")}'
        f'{stamp("warn", t["authenticity"], "attributable", "signed by SHA256:Q2r8…mLk9 (lucia@frba.utn.edu.ar), a key this trust root does not list: identified, no authority" if locale == "en" else "firmado por SHA256:Q2r8…mLk9 (lucia@frba.utn.edu.ar), una clave que este trust root no lista: identificada, sin autoridad")}</div>'
        f'<div class="entry"><h2 class="sc">{t["diff"]}</h2><div class="scroll"><table class="tbl"><thead><tr><th>{t["module"]}</th><th class="num">{t["added_them"]}</th><th class="num">{t["added_us"]}</th><th class="num">{t["removed"]}</th></tr></thead><tbody>'
        f'<tr><td class="t">canonical</td><td class="num">2</td><td class="num">0</td><td class="num">0</td></tr>'
        f'<tr><td class="t">episodic</td><td class="num">3</td><td class="num">0</td><td class="num">0</td></tr>'
        f'<tr><td class="t">semantic</td><td class="num">6</td><td class="num">0</td><td class="num">0</td></tr>'
        f'<tr><td class="t">procedural</td><td class="num">2</td><td class="num">0</td><td class="num">0</td></tr>'
        f'<tr><td class="t">provenance</td><td class="num">26</td><td class="num">0</td><td class="num">0</td></tr></tbody></table></div></div>'
        f'<div class="entry"><h2 class="sc">{t["verdicts"]}</h2><div class="scroll"><table class="tbl"><thead><tr><th>block</th><th>kind</th><th>{t["verdict"]}</th><th>issue</th></tr></thead><tbody>{vr}</tbody></table></div></div>'
        f'<div class="entry"><h2 class="sc">{t["strategy"]}</h2><div class="scroll"><table class="tbl"><thead><tr><th>strategy</th><th class="num">parents</th><th>{t["snapshots_kept"]}</th><th>{t["their_sig"]}</th></tr></thead><tbody>{strategies}</tbody></table></div></div>'
        f'<div class="entry"><h2 class="sc">{t["merge_cli"]}</h2><p class="read" style="font-size:.98rem">{e(t["merge_text"])}</p>{copy_cmd(merge_cmd, locale, pre=True, primary=True, label=t["copy_merge"])}</div>'
    )
    gloss = (
        f'<section><h2 class="sc">{t["offered"]}</h2><dl><dt>digest</dt><dd class="digest" title="{e(offered)}">{short(offered, 16)}…</dd><dt>parents</dt><dd class="digest">{short(ancestor)}</dd>'
        f'<dt>{t["ancestor"].lower()}</dt><dd><span class="digest">{short(ancestor)}</span><br><span class="muted">{"descends from the current head: a clean three-way reconciliation" if locale == "en" else "desciende del head actual: una reconciliación a tres vías limpia"}</span></dd>'
        f'<dt>blocks</dt><dd>+39</dd><dt>{t["stance"]}</dt><dd>offered</dd></dl></section>'
        f'<section><h2 class="sc">{t["members"]}</h2><dl><dt>{t["owner"]}</dt><dd><span class="handle">{HANDLE}</span></dd><dt>contributor</dt><dd><span class="handle">lucia</span> <span class="muted">(no role; own repository)</span></dd></dl></section>'
    )
    body = topbar(locale, "proposal") + tabs(locale, "proposal") + f'<main class="folio">{runhead("proposal", locale)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "proposal", body)


def page_settings(locale: str) -> str:
    t = T[locale]
    k = TRUST["keys"][0]
    text = (
        f'<div class="entry"><h1>{t["ssh_keys"]}</h1><p class="read">{e(t["ssh_text"])}</p></div>'
        f'<div class="list"><div class="it"><div><span class="digest"><b>{e(k["fingerprint"])}</b></span><div class="d">{e(k["key_type"])} · facultad · {t["since"]} 7 sep 2026 · {chip("ok", t["verified"], "check")}</div></div><button class="btn sm" type="button">{ic("x")} remove</button></div></div>'
        f'<form class="form" onsubmit="return false"><label>{"public key" if locale == "en" else "clave pública"}<textarea id="ssh-key" placeholder="ssh-ed25519 AAAA… you@host"></textarea></label>'
        f'<div class="row"><button class="btn primary" type="submit">{ic("plus")} {t["add_key"]}</button><button class="btn" type="button">{ic("github")} {t["import_github"]}</button></div></form>'
        f'<hr><div class="entry"><h2>{t["tokens"]}</h2><p class="read">{e(t["tokens_text"])}</p></div>'
        f'<div class="list"><div class="it"><div><span class="lit">laptop · vitruvio</span> <span class="mono muted">empi_a9f3…</span><div class="d">{t["scope_read"]} · {t["scope_write"]} · {t["last_used"]} {when("2026-10-21T13:58:00Z", locale)} · {t["expires"]} 2027-04-19</div></div><button class="btn sm" type="button">{ic("x")} revoke</button></div>'
        f'<div class="it"><div><span class="lit">ci · github actions</span> <span class="mono muted">empi_77c1…</span><div class="d">{t["scope_read"]} · {t["last_used"]} {t["never"]}</div></div><button class="btn sm" type="button">{ic("x")} revoke</button></div></div>'
        f'<p><button class="btn" type="button">{ic("plus")} {t["new_token"]}</button></p>'
    )
    gloss = (
        f'<section><h2 class="sc">{t["login_cli"]}</h2>{copy_cmd("vitruvio registry login empireo.sh --username " + HANDLE + " --token-stdin", locale)}</section>'
        f'<section><h2 class="sc">{t["registries"]}</h2><p class="muted">{e(t["registries_text"])}</p><dl style="margin-top:.6rem"><dt>{t["host"]}</dt><dd class="mono">docker.io</dd><dt>{t["user"]}</dt><dd>alexfiorenza</dd></dl></section>'
    )
    body = topbar(locale, "settings") + tabs(locale, "settings") + f'<main class="folio">{runhead("settings", locale)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "settings", body)


def page_projects(locale: str) -> str:
    t = T[locale]
    brains = []
    for b in PROJECT["brains"]:
        vis = t["visibility_public"] if b["name"] == BRAIN else t["visibility_private"]
        vicon = "globe" if b["name"] == BRAIN else "lock"
        href = "brain.html" if b["name"] == BRAIN else "#"
        head = HEAD["digest"] if b["name"] == BRAIN else None
        brains.append(
            f'<div class="brainrow"><div class="name"><a href="{href}">{e(b["name"])}</a><div class="desc">{e(b.get("description") or "—")}</div></div>'
            f'<div>{chip("", vis, vicon)}</div>'
            f'<div class="digest">{("<b>" + short(head, 12) + "</b>… · " + str(HEAD["block_count"]) + " " + t["blocks"]) if head else ("not pushed yet" if locale == "en" else "sin push todavía")}</div>'
            f'<div class="verdicts">{(chip("ok", "intact", "check") + chip("ok", "authorized", "key")) if head else chip("", "—")}</div></div>'
        )
    text = (
        f'<div class="entry"><h1>{t["projects"]}</h1></div>'
        f'<div class="rowtools"><button class="btn primary" type="button">{ic("plus")} {t["new_project"]}</button></div>'
        f'<div class="projects"><div class="project"><header><h2>{e(PROJECT["name"])}</h2><span class="muted">{e(PROJECT["description"])}</span><span class="spacer"></span><span class="muted">{len(PROJECT["brains"])} {t["brains"]}</span></header>{"".join(brains)}</div></div>'
    )
    gloss = (
        f'<section><h2 class="sc">{t["your_keys"]}</h2><p><span class="digest"><b>{e(KEY_FP[:23])}</b>…</span><br><span class="muted">ssh-ed25519 · facultad</span></p><p style="margin-top:.5rem"><a href="settings.html">{t["ssh_keys"]} {ic("chev")}</a></p></section>'
        f'<section><h2 class="sc">{t["your_tokens"]}</h2><p class="muted">2 · {t["last_used"]} {when("2026-10-21T13:58:00Z", locale)}</p></section>'
        f'<section><h2 class="sc">{t["activity"]}</h2><div class="row" style="display:grid;gap:.5rem">{"".join(commit_line(c, locale) for c in CHAIN[:3])}</div></section>'
    )
    body = topbar(locale, "projects", with_crumbs=False) + f'<main class="folio">{runhead("projects", locale)}<div class="text">{text}</div><div class="gloss">{gloss}</div></main>'
    return document(locale, "projects", body)


def page_landing(locale: str) -> str:
    t = T[locale]
    rings = '<svg class="rings" viewBox="0 0 400 400" aria-hidden="true">' + "".join(
        f'<circle cx="200" cy="200" r="{r}" fill="none" stroke="#f1e3d2" stroke-opacity="{0.26 - r / 900:.2f}" stroke-width="{1 if r > 60 else 1.4}"/>'
        for r in range(14, 200, 11)
    ) + '<circle cx="200" cy="200" r="5" fill="#f1e3d2"/></svg>'
    facts = "".join(
        f'<div class="fact"><b>{e(t[f"fact{i}"])}</b><span class="muted">{e(t[f"fact{i}_t"])}</span></div>'
        for i in (1, 2, 3)
    )
    body = (
        topbar(locale, "landing", with_crumbs=False, with_search=False)
        + f'<main class="landing"><section class="hero">{rings}<div class="runhead">{RUNHEADS["landing"][0]}</div>'
        f'<div class="big">emp<i>i</i>reo</div><p class="read lit" style="font-size:1.25rem">{e(t["landing_tag"])}</p>'
        f'<p class="read">{e(t["landing_lede"])}</p>'
        f'<p class="epigraph" style="max-width:30rem">{e(RUNHEADS["landing"][1]).replace(" / ", "<br>")}<small>Paradiso I, 1–2</small></p>'
        f'<div class="facts">{facts}</div>'
        f'<div style="margin-top:1.4rem;max-width:36rem"><h3 style="margin-bottom:.5rem">{t["try"]}</h2>{copy_cmd("curl -fsSL https://vitruvio.sh/install.sh | sh && vitruvio registry login empireo.sh", locale)}</div></section>'
        f'<section class="signin" aria-label="{e(t["sign_in"])}"><h2>{t["sign_in"]}</h2>'
        f'<button class="btn" type="button">{ic("github")} {t["with_github"]}</button><button class="btn" type="button">{ic("google")} {t["with_google"]}</button>'
        f'<span class="or">·</span><button class="btn primary" type="button">{ic("passkey")} {t["with_passkey"]}</button>'
        f'<p class="muted" style="font-size:.8rem;text-align:center">{"Identity by Clerk. empireo keeps only your handle and your public keys." if locale == "en" else "Identidad por Clerk. empireo guarda solo tu handle y tus claves públicas."}</p></section></main>'
    )
    return document(locale, "landing", body)


PAGES = {
    "landing": page_landing, "projects": page_projects, "brain": page_brain, "blocks": page_blocks,
    "block": page_block, "catalog": page_catalog, "history": page_history, "trust": page_trust,
    "proposal": page_proposal, "settings": page_settings,
}

HUB_DESC = {
    "en": {
        "landing": "Sign in. The one Persuade surface: what a brain is, in three facts, and the install command.",
        "projects": "Your projects and their brains, each with its head and its two verdicts.",
        "brain": "The repository page: head snapshot, verdict stamps, five modules, trust and commits in the gloss.",
        "blocks": "A module as a table: title, kind, subject, evidence count, who claims it and whether a signature vouches.",
        "block": "The glossed page proper: the claim, the evidence it cites, the source itself, and the apparatus in the margin.",
        "catalog": "Schemes, classes and what is filed under each, without touching any canonical root.",
        "history": "The chain of snapshots as a rail: parents, actors, assistants, verdicts, the head.",
        "trust": "The trust root in force, its keys with scopes and positions, the signatures over the head, the pin.",
        "proposal": "A knowledge pull request: an offered snapshot, its per-block verdicts and what each merge strategy keeps.",
        "settings": "SSH keys matched to trust roots, personal access tokens for the registry, external registries.",
    },
    "es": {
        "landing": "Inicio de sesión. La única superficie Persuade: qué es un brain, en tres hechos, y el comando de instalación.",
        "projects": "Tus proyectos y sus brains, cada uno con su head y sus dos veredictos.",
        "brain": "La página de repositorio: snapshot head, sellos de veredicto, cinco módulos, trust y commits en la glosa.",
        "blocks": "Un módulo como tabla: título, kind, subject, evidencia, quién lo declara y si una firma lo respalda.",
        "block": "La página glosada propiamente: la afirmación, la evidencia que cita, la fuente misma y el aparato al margen.",
        "catalog": "Schemes, classes y qué está archivado en cada una, sin tocar ningún root canónico.",
        "history": "La cadena de snapshots como riel: parents, actores, asistentes, veredictos, el head.",
        "trust": "El trust root vigente, sus claves con scopes y posiciones, las firmas sobre el head, el pin.",
        "proposal": "Un pull request de conocimiento: un snapshot ofrecido, sus veredictos por bloque y qué conserva cada estrategia.",
        "settings": "Claves SSH cruzadas con trust roots, personal access tokens para el registry, registries externos.",
    },
}


def page_index() -> str:
    order = ["landing", "projects", "brain", "blocks", "block", "catalog", "history", "trust", "proposal", "settings"]
    cols = []
    for locale in LOCALES:
        items = "".join(
            f'<li><a href="{locale}/{p}.html"><b>{e(PAGE_TITLES[locale][p])}</b></a><span class="muted"> · {e(HUB_DESC[locale][p])}</span></li>'
            for p in order
        )
        cols.append(f'<section><h2>{"English" if locale == "en" else "Español"}</h2><ol class="hub">{items}</ol></section>')
    swatches = "".join(
        f'<span class="sw" style="background:{c}" title="{n} {c}"></span>'
        for n, c in (("pitch", "#14100d"), ("soot", "#1b1714"), ("smoke", "#25211d"), ("ash", "#383430"), ("lit", "#f1e3d2"), ("veiled", "#bcaf9e"), ("muted", "#9a8f83"),
                     ("vermilion", "#e32418"), ("robe", "#ba2619"), ("verdigris", "#7d9177"), ("sphere", "#2d3f29"), ("ochre", "#ae8554"))
    )
    body = (
        '<style>.hubwrap{max-width:1100px;margin:0 auto;padding:2rem var(--gutter) 4rem;display:grid;gap:1.6rem}.hub{margin:0;padding-left:1.4rem;display:grid;gap:.55rem;font-family:var(--text);font-size:1.02rem}.hub b{font-weight:500}.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(20rem,1fr));gap:2rem}.sw{display:inline-block;width:1.6rem;height:1.6rem;border-radius:3px;border:1px solid var(--ash);margin-right:.3rem}</style>'
        '<meta charset="utf-8"><meta name="claude:viewport-fit-sides" content="cover">'
        + f'<main class="hubwrap"><div class="runhead">PARADISO · XXX · <b>EMPIREO</b></div><h1 style="font-size:2.2rem">emp<i style="font-style:normal;color:var(--vermilion-lit)">i</i>reo · mocks</h1>'
        f'<p class="read">Ten surfaces of the empireo POC, built on the real <code>simulacion</code> brain (988 blocks, 67 snapshots, one governed trust root). '
        f'Every digest, title and verdict is real except the proposal, which says so. Desktop and phone; English and Spanish.</p>'
        f'<div class="cols">{"".join(cols)}</div>'
        f'<section><h2>Palette</h2><p style="margin:.5rem 0 .4rem">{swatches}</p><p class="muted" style="font-size:.85rem">Measured by k-means in CIELab from Delacroix, the Oktubre cover and Michelino; rules and provenance in DESIGN.md.</p></section></main>'
    )
    return document("en", "landing", body, fragment=True).replace("<title>empireo</title>", "<title>empireo mocks</title>")


def main() -> None:
    for locale in LOCALES:
        out = ROOT / locale
        out.mkdir(exist_ok=True)
        for name, fn in PAGES.items():
            (out / f"{name}.html").write_text(fn(locale), encoding="utf-8")
    (ROOT / "index.html").write_text(page_index(), encoding="utf-8")
    print(f"built {len(PAGES) * len(LOCALES)} pages + index into {ROOT}")


if __name__ == "__main__":
    main()
