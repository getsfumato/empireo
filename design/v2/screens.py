"""Empireo design v2, phase 2: every surface in the chosen direction (B, the forge), desktop and phone.

Run `python3 design/v2/screens.py`; it writes `design/v2/screens.html`. Each screen is a fixed-width `.screen`
(1440 or 390), so the page imports into Figma as one frame per screen. Data comes from the `simulacion`
fixtures; what is invented says so on the screen (the proposal, the two access tokens).
"""

from __future__ import annotations

import json
from collections import Counter

import brand
import plate
import build as b
from build import HEAD, HANDLE, HISTORY, PROJECT, TRUST, AUTH, chip, digest, e, icon, when

BLOCKS = {m: b.load(f"inspect-blocks-{m}.json") for m, _ in b.MODULES}
CATALOG = b.load("catalog-show.json")
SEARCH = b.load("search-variables-exogenas.json")
RESOLV = b.load("inspect-resolvability.json")
LINKS = b.load("inspect-links-semantic-0206ea09.json")
ATTR = b.load("auth-attribution.json")
TP2_MD = (b.FIX / "canonical-tp2-prueba-escritorio.md").read_text()
DESC = dict(b.MODULES)
BLOCK_ID = "sha256:0206ea09ecafc5880202ba4a23d9fd80b86cea1fecd88a5641a288133606e578"
BLOCK = next(r for r in BLOCKS["semantic"]["rows"] if r["block_id"] == BLOCK_ID)
CANON = {r["block_id"]: r for r in BLOCKS["canonical"]["rows"]}
QUERY = "variables exógenas"
PROJECT_FLAGS = f"--project {PROJECT['name']} --brain"


def size(x: object) -> int:
    return len(x) if isinstance(x, (list, dict)) else int(x or 0)


def kb(n: int) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{n / 1024:.0f} KB"


def clip(text: str, n: int) -> str:
    text = text or ""
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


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


def sw(module: str) -> str:
    return f'<i class="sw {module}"></i>'


def stamp(kind: str, k: str, seal: str, why: str) -> str:
    return f'<div class="stamp {kind}"><span class="k">{k}</span><span class="seal">{e(seal)}</span><p class="why">{why}</p></div>'


def pagehead(title: str, lede: str = "", extra: str = "") -> str:
    read = f'<p class="read">{lede}</p>' if lede else ""
    return f'<header class="pagehead"><div><h2 class="title">{title}</h2>{read}</div>{extra}</header>'


def box(header: str, body: str, cls: str = "") -> str:
    return f'<section class="box {cls}"><header>{header}</header>{body}</section>'


def cmd(text: str) -> str:
    return (
        f'<div class="cmd pre"><code>{e(text)}</code><button class="btn sm" type="button" data-copy="{e(text)}" data-copied="Copiado">'
        f'{icon("copy", 13)}<span>Copiar</span></button></div>'
    )


def auth_kind(state: str) -> str:
    return "ok" if state == "authorized" else "warn" if state in ("unsigned", "attributable") else "bad"


# ——— Modules ———
def modules() -> tuple[str, str]:
    sem = BLOCKS["semantic"]
    seg = "".join(
        f'<a href="#"{" aria-current=page" if m == "semantic" else ""}>{sw(m)}<span>{m}</span>'
        f'<span class="count">{HEAD["modules"][m]["block_count"]}</span></a>'
        for m, _ in b.MODULES
    )
    rows = [r for r in sem["rows"] if r.get("kind") != "class"][:10]
    trs = []
    for r in rows:
        claim = ((r.get("authorship") or {}).get("claims") or [{}])[0]
        who = chip("verificado", "ok", "check") if claim.get("actor_verified") else chip("declarado", "warn")
        n = r.get("evidence_count", 0)
        trs.append(
            f'<tr><td class="t"><a href="#">{e(r.get("title") or "sin título")}</a><span class="detail">{e(clip(r.get("detail"), 132))}</span>'
            f'<span class="rowmeta">{chip(r.get("kind") or "—")}<span>{n} evid.</span>{digest(r["block_id"], 8)}</span></td>'
            f'<td class="c-kind">{chip(r.get("kind") or "—")}</td><td class="c-subject">{e(r.get("subject") or "·")}</td>'
            f'<td class="num c-ev">{n}</td><td class="c-who"><span class="handle">@{HANDLE}</span> {who}</td>'
            f'<td class="c-id">{digest(r["block_id"], 8)}</td></tr>'
        )
    table = (
        '<table class="tbl blocks"><thead><tr><th>Título</th><th class="c-kind">kind</th><th class="c-subject">subject</th>'
        f'<th class="num c-ev">evidencia</th><th class="c-who">autor</th><th class="c-id">id</th></tr></thead><tbody>{"".join(trs)}</tbody></table>'
    )
    toolbar = (
        f'<div class="toolbar"><label class="search grow">{icon("search", 15)}<input type="search" placeholder="Filtrar por título, subject o id" aria-label="Filtrar"></label>'
        f'<button class="sel" type="button"><span>kind: todos</span>{icon("down", 13)}</button>'
        f'<span class="pager"><span>1–{len(rows)} de {sem["matched"]}</span><button class="btn sm sq" type="button" aria-label="Anterior" disabled>{icon("left", 14)}</button>'
        f'<button class="btn sm sq" type="button" aria-label="Siguiente">{icon("right", 14)}</button></span></div>'
    )
    content = (
        f'<nav class="seg" aria-label="Módulos">{seg}</nav>'
        + pagehead("semantic", e(DESC["semantic"]), f'<p class="meta"><span class="muted">root</span> {digest(sem["root"])}<span class="muted">{sem["block_count"]} bloques</span></p>')
        + toolbar
        + box(f'<b>{sem["matched"]} bloques</b><span class="muted">ordenados por id</span>', table)
    )
    kinds = Counter(r.get("kind") or "—" for r in sem["rows"])
    kinds_dl = "".join(f"<dt>{e(k)}</dt><dd class=\"mono\">{v}</dd>" for k, v in kinds.most_common())
    resolv = "".join(
        f'<dt>{sw(m)}{m}</dt><dd class="mono">{size(RESOLV["resolvable"].get(m))} / {HEAD["modules"][m]["block_count"]}</dd>' for m, _ in b.MODULES
    )
    rail = (
        f'<section><h2>Kinds</h2><dl class="kv">{kinds_dl}</dl><p class="muted small">de las primeras {len(sem["rows"])} filas</p></section>'
        f'<section><h2>Resolubles</h2><dl class="kv">{resolv}</dl></section>'
    )
    return content, rail


# ——— Block ———
def markdown_lite(md: str, limit: int) -> str:
    out, in_list, used = [], False, 0
    for line in md.splitlines():
        s = line.strip()
        if used > limit:
            break
        if not s:
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        used += len(s)
        if s.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            item = e(s[2:])
            while "**" in item:
                item = item.replace("**", "<b>", 1).replace("**", "</b>", 1)
            out.append(f"<li>{item}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if s.startswith("#"):
            out.append(f"<h3>{e(s.lstrip('# '))}</h3>")
        else:
            out.append(f"<p>{e(s)}</p>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def block() -> tuple[str, str]:
    r = BLOCK
    records = LINKS["records"]
    derivation = next((x["record"] for x in records if x["record"]["record_type"] == "derivation"), {})
    src_id = (derivation.get("derived_from") or [""])[0]
    src = CANON.get(src_id, {})
    claim = ((r.get("authorship") or {}).get("claims") or [{}])[0]
    raw = json.dumps(
        {"boltzmann": 1, "memory_type": "semantic", "schema_version": 1, "serialization": "jcs/1",
         "payload": {"kind": r.get("kind"), "label": r.get("title"), "statement": r.get("detail"), "subject": r.get("subject"), "evidence": [src_id]}},
        ensure_ascii=False, indent=2,
    )
    media = src.get("media_type") or "canonical"
    weight = f' · {kb(src["size"])}' if src.get("size") else ""
    content = (
        f'<a class="back" href="#">{icon("left", 14)}semantic</a>'
        f'<header class="blockhead"><h2 class="title">{e(r.get("title"))}</h2>'
        f'<p class="meta"><span class="chip">{sw("semantic")}semantic</span>{chip(r.get("kind") or "")}{digest(r["block_id"], 16, strong=True)}'
        f'<button class="btn sm" type="button" data-copy="{e(r["block_id"])}" data-copied="Copiado">{icon("copy", 13)}<span>Copiar id</span></button></p></header>'
        f'<section class="plain"><h2>Statement</h2><p class="read big">{e(r.get("detail"))}</p>'
        f'<p class="muted">subject <b class="fg">{e(r.get("subject") or "—")}</b></p></section>'
        f'<section class="plain"><h2>Cita · {len(derivation.get("derived_from") or [])}</h2>'
        f'<a class="cite" href="#">{icon("doc", 20)}<span><b>{e(src.get("title") or b.bare(src_id)[:8])}</b> <span class="muted">{e(media)}{weight}</span>'
        f'<span class="origin">{e(src.get("origin") or "")}</span>{digest(src_id, 16)}</span>{icon("right", 15)}</a></section>'
        + box(
            f'{icon("doc", 15)}<b>Fuente</b><span class="muted">vista normalizada</span>',
            f'<div class="sourceview">{markdown_lite(TP2_MD, 900)}</div>'
            '<footer class="muted small">Este visor muestra una fuente canónica en markdown del mismo brain (tp2-prueba-escritorio) para juzgar el layout; el PDF que cita el bloque se abre como documento.</footer>',
            "source",
        )
        + f'<details class="rawblock"><summary>{icon("right", 14)}Bloque crudo</summary><pre>{e(raw)}</pre></details>'
    )
    recs = []
    for x in records:
        rec = x["record"]
        kind = rec["record_type"]
        assisted = ", ".join(a["id"] for a in rec.get("assisted_by", []))
        extra = ""
        if kind == "derivation":
            extra = f'<span>derivado de {digest(src_id, 8)}</span>'
        if kind == "validation":
            extra = f'<span>{chip(rec.get("verdict", ""), "ok", "check")} <code>{e(", ".join(rec.get("checks", [])))}</code></span>'
        recs.append(
            f'<li><i class="dot"></i><span class="rtype">{e(kind)}</span>{digest(x["block_id"], 8)}{extra}'
            f'<span class="muted">{e(rec["actor"]["id"])}{" · asistido por " + e(assisted) if assisted else ""}</span>'
            f'<span class="muted">{when(rec["at"]) if rec.get("at") else ""}</span></li>'
        )
    rail = (
        f'<section><h2>Provenance · {LINKS.get("count", len(records))}</h2><ul class="records">{"".join(recs)}</ul></section>'
        f'<section><h2>Autor</h2><dl><dt>actor</dt><dd><span class="handle">@{HANDLE}</span><br><span class="muted">{e(claim.get("actor", {}).get("id", ""))}</span></dd>'
        f'<dt>identidad</dt><dd>{chip("verificado", "ok", "check")}</dd>'
        f'<dt>snapshot</dt><dd>{digest(claim.get("snapshot", ""), 12)} {chip(claim.get("snapshot_authenticity", ""), "ok")}</dd></dl></section>'
        '<section><h2>Membership</h2><p class="muted small">Probada contra el root semántico con una inclusion proof de 9 hermanos.</p>'
        f'<p><span class="muted">root</span> {digest(BLOCKS["semantic"]["root"], 12, strong=True)}</p></section>'
    )
    return content, rail


# ——— Catalog ———
def catalog() -> tuple[str, str]:
    axes, chosen, chosen_scheme = [], None, ""
    for scheme in CATALOG["schemes"]:
        items = []
        for c in scheme["classes"]:
            n = len(c.get("sources") or [])
            on = chosen is None and n >= 5
            if on:
                chosen, chosen_scheme = c, scheme["name"]
            items.append(f'<li><a href="#"{" aria-current=true" if on else ""}><span>{e(c["label"])}</span><span class="num">{n}</span></a></li>')
        axes.append(f'<section><h2>{e(scheme["name"])} · {len(scheme["classes"])} classes</h2><ul>{"".join(items)}</ul></section>')
    srcs = []
    for sid in (chosen or {}).get("sources", []):
        s = CANON.get(sid, {})
        srcs.append(
            f'<tr><td class="t"><a href="#">{e(s.get("title") or b.bare(sid)[:8])}</a><span class="detail origin">{e(s.get("origin") or "")}</span></td>'
            f'<td class="c-kind muted">{e(s.get("media_type") or "—")}</td><td class="num">{kb(s["size"]) if s.get("size") else "—"}</td>'
            f'<td class="c-id">{digest(sid, 8)}</td></tr>'
        )
    table = (
        '<table class="tbl"><thead><tr><th>Fuente</th><th class="c-kind">media</th><th class="num">tamaño</th><th class="c-id">id</th></tr></thead>'
        f'<tbody>{"".join(srcs)}</tbody></table>'
    )
    content = (
        pagehead("Catalog", "Las clasificaciones son bloques semánticos: un scheme declara un eje, una class es un nodo y un placement archiva una fuente canónica. Reorganizar no mueve evidencia.")
        + f'<div class="catalog"><nav class="axes" aria-label="Schemes">{"".join(axes)}</nav>'
        + box(
            f'<b>{e(chosen_scheme)} / {e(chosen["label"])}</b><span class="muted">{len(srcs)} fuentes</span>'
            f'<span class="seg"><a href="#" aria-current="true">Efectivas</a><a href="#">Directas</a></span>'
            f'<span class="pager"><span>1–{len(srcs)} de {len(srcs)}</span>'
            f'<button class="btn sm sq" type="button" aria-label="Anterior" disabled>{icon("left", 14)}</button>'
            f'<button class="btn sm sq" type="button" aria-label="Siguiente" disabled>{icon("right", 14)}</button></span>'
            f'<span class="push">{digest(chosen["class_id"], 12)}</span>',
            table,
        )
        + "</div>"
    )
    return content, ""


# ——— Search ———
def search() -> tuple[str, str]:
    items = []
    for m in SEARCH["matches"]:
        c = m["content"]
        title = c.get("label") or clip(c.get("summary", ""), 84)
        body = c.get("statement") or c.get("goal") or (c.get("summary") if c.get("label") else c.get("context")) or ""
        if not isinstance(body, str):
            body = json.dumps(body, ensure_ascii=False)
        verified = chip("verificado", "ok", "check") if m.get("verified") else chip("sin verificar", "warn")
        items.append(
            f'<li><div class="rhead"><span class="chip">{sw(m["memory_type"])}{m["memory_type"]}</span>'
            f'<span class="score mono" title="score">{e(m["score"])}</span></div>'
            f'<a class="rtitle" href="#">{e(title)}</a><p class="excerpt">{e(clip(body, 230))}</p>'
            f'<p class="rmeta">{verified}<span>{size(m.get("sources"))} fuentes</span>{digest(m["block_id"], 8)}'
            f'<a class="more" href="#">Abrir evidencia {icon("right", 13)}</a></p></li>'
        )
    verdict = chip("todo verificado", "ok", "check") if SEARCH.get("all_verified") else chip("no todo verificado", "warn")
    content = (
        f'<label class="search big">{icon("search", 18)}<input type="search" value="{e(QUERY)}" aria-label="Buscar en este brain"><kbd>/</kbd></label>'
        f'<p class="resultline"><b>{len(SEARCH["matches"])} resultados</b>{verdict}</p>'
        f'<ol class="results">{"".join(items)}</ol>'
    )
    against = SEARCH.get("verified_against") or {}
    pairs = against.items() if isinstance(against, dict) else []
    roots = "".join(f"<dt>{sw(k)}{e(k)}</dt><dd>{digest(v, 10) if isinstance(v, str) else e(v)}</dd>" for k, v in pairs)
    plan = SEARCH.get("plan") or {}
    consulted = "".join(
        f'<dt>{sw(k)}{e(k)}</dt><dd class="chips">{" ".join(chip(i) for i in v)}</dd>' for k, v in (plan.get("indices_consulted") or {}).items()
    )
    rail = (
        '<section><h2>Cómo responde</h2><p class="muted small">La búsqueda responde con evidencia: cada resultado trae las fuentes canónicas en las que se apoya y si verificó contra los roots de los módulos.</p></section>'
        + (f'<section><h2>Verificado contra</h2><dl class="kv">{roots}</dl></section>' if roots else "")
        + f'<section><h2>Plan</h2><dl><dt>intent</dt><dd class="mono">{e(plan.get("intent", "—"))}</dd><dt>signature</dt><dd class="mono">{e(plan.get("signature", "—"))}</dd></dl>'
        f'<dl class="stack">{consulted}</dl></section>'
    )
    return content, rail


# ——— History ———
def history() -> tuple[str, str]:
    rows = []
    for c in CHAIN:
        state = c.get("authenticity", "unknown")
        parents = " ".join(digest(p, 8) for p in (c.get("parents") or [])) or "genesis"
        assisted = ", ".join(a["id"] for a in c.get("assisted_by") or [])
        integ = chip("intacto", "ok", "check") if c.get("integrity") else chip("integrity failed", "bad", "x")
        who = ", ".join(a["id"] for a in c.get("actors") or []) or "—"
        rows.append(
            f'<li><i class="dot{" head" if c.get("head") else ""}"></i>'
            f'<div class="l1"><a class="digest" href="#" title="{e(c["digest"])}"><b>{b.bare(c["digest"])[:12]}</b></a>'
            f'{chip("head") if c.get("head") else ""}{chip(state, auth_kind(state))}{integ}<time>{when(c["created_at"])}</time></div>'
            f'<div class="l2"><span>{e(who)}</span>{"<span>asistido por " + e(assisted) + "</span>" if assisted else ""}'
            f'<span>{c.get("block_count", "")} bloques</span><span>parents {parents}</span></div></li>'
        )
    content = (
        pagehead(f"{len(HISTORY['commits'])} snapshots", "Cada snapshot nombra a sus parents por digest; la cadena es la prueba del orden. El first parent es la historia sobre la que se hizo un cambio.")
        + f'<div class="toolbar">{b.tag_select()}<span class="pager"><span>1–{len(CHAIN)} de {len(HISTORY["commits"])}</span>'
        f'<button class="btn sm sq" type="button" aria-label="Anterior" disabled>{icon("left", 14)}</button>'
        f'<button class="btn sm sq" type="button" aria-label="Siguiente">{icon("right", 14)}</button></span></div>'
        f'<ul class="hist">{"".join(rows)}</ul>'
    )
    rail = (
        f'<section><h2>Retención</h2><dl><dt>retenidos</dt><dd class="mono">{size(HISTORY.get("retained"))}</dd>'
        f'<dt>alcanzables</dt><dd class="mono">{size(HISTORY.get("reachable"))}</dd></dl></section>{b.trust_section()}'
    )
    return content, rail


# ——— Trust ———
def trust() -> tuple[str, str]:
    tr = TRUST["trust_root"]
    keys = "".join(
        f'<tr><td class="t"><span class="digest" title="{e(k["fingerprint"])}"><b>{e(k["fingerprint"][:23])}</b>…</span><span class="detail mono">{e(k["key_type"])}</span>'
        f'<span class="rowmeta">{" ".join(chip(s) for s in k["scopes"])}</span></td>'
        f'<td><span class="handle">@{HANDLE}</span><span class="detail">{e(k.get("subject") or "")}</span></td>'
        f'<td class="c-subject chips">{" ".join(chip(s) for s in k["scopes"])}</td><td class="num c-ev">{k["since"]}</td>'
        f'<td>{chip("activa", "ok", "check") if k.get("active") else chip("retirada", "warn")}</td></tr>'
        for k in TRUST["keys"]
    )
    sigs = "".join(
        f'<tr><td class="t"><span class="digest" title="{e(s["key"])}"><b>{e(s["key"][:23])}</b>…</span>'
        f'<span class="rowmeta">claimed {" ".join(chip(x) for x in s["claimed_scopes"])}</span></td>'
        f'<td><span class="handle">@{HANDLE}</span><span class="detail">{e(s.get("subject") or "")}</span></td>'
        f'<td class="c-kind chips">{" ".join(chip(x) for x in s["claimed_scopes"])}</td><td class="c-subject muted">{e(", ".join(s["held_scopes"]))}</td>'
        f'<td>{chip(s["outcome"], "ok", "check")}</td></tr>'
        for s in AUTH["signatures"]
    )
    content = (
        pagehead("Trust root", "Las claves autorizadas a firmar este brain viajan dentro de cada snapshot. El verificador hace una pregunta por firma: ¿estaba esta clave autorizada, con el scope que el cambio requería, en esta posición de la cadena?")
        + '<section class="headbar"><div class="stamps">'
        + stamp("ok", "Authenticity", AUTH["state"], f'firmas sobre el head: {len(AUTH["signatures"])} · requeridas {AUTH["signatures_required"]}')
        + stamp("ok", "Pin", "pinned", "anclado por este lector; un root de reemplazo sería rechazado")
        + "</div></section>"
        + box(
            f'<b>Claves</b><span class="muted">revisión {tr["revision"]}</span>',
            '<table class="tbl stack"><thead><tr><th>Fingerprint</th><th>subject</th><th class="c-subject">scopes</th><th class="num c-ev">desde rev.</th><th>estado</th></tr></thead>'
            f"<tbody>{keys}</tbody></table>",
        )
        + box(
            f'<b>Firmas sobre el head</b><span class="muted">{digest(HEAD["digest"], 12)}</span>',
            '<table class="tbl stack"><thead><tr><th>Clave</th><th>subject</th><th class="c-kind">claimed scopes</th><th class="c-subject">held scopes</th><th>outcome</th></tr></thead>'
            f"<tbody>{sigs}</tbody></table>",
        )
    )
    verified = ", ".join(ATTR.get("verified", [])) or "—"
    rail = (
        f'<section><h2>Trust root</h2><dl><dt>digest</dt><dd>{digest(tr["digest"], 16)}</dd><dt>namespace</dt><dd class="mono">{e(tr["namespace"])}</dd>'
        f'<dt>govern quorum</dt><dd class="mono">{tr["govern_quorum"]}</dd>'
        f'<dt>required scopes</dt><dd class="chips">{" ".join(chip(s) for s in AUTH["required_scopes"])}</dd></dl></section>'
        '<section><h2>Attribution</h2><p class="muted small">Actores nombrados en provenance, comparados con los subjects de las claves que firmaron.</p>'
        f'<dl><dt>verificado</dt><dd>{e(verified)}</dd><dt>asserted</dt><dd class="mono">{len(ATTR.get("asserted", []))}</dd>'
        f'<dt>legacy</dt><dd class="mono">{len(ATTR.get("legacy", []))}</dd></dl></section>'
    )
    return content, rail


# ——— Proposal (invented data, and it says so) ———
def proposal() -> tuple[str, str]:
    sem = BLOCKS["semantic"]["rows"]
    offered = "sha256:3c9e4f1a7b2d8e5c6a0f9d4b1e7c2a8f5d3b6e9c0a1f4d7b2e8c5a9f3d6b1e4c"
    issue = {
        "contradicted": f"contradice a {b.bare(sem[3]['block_id'])[:8]}",
        "rejected": f"duplicado de {b.bare(sem[7]['block_id'])[:8]}",
        "pending_review": "necesita una persona",
        "validated": "",
    }
    kinds = {"validated": "ok", "contradicted": "bad", "pending_review": "warn", "rejected": "bad"}
    verdicts = "".join(
        f'<tr><td class="t">{e(r.get("title") or "")}<span class="detail">{e(clip(r.get("detail"), 104))}</span>'
        f'<span class="rowmeta">{chip(v, kinds[v])}<span>{issue[v]}</span></span></td><td class="c-kind">{chip(r.get("kind") or "")}</td>'
        f'<td class="c-who">{chip(v, kinds[v])}</td><td class="c-subject muted">{issue[v]}</td></tr>'
        for v, r in (("validated", sem[5]), ("validated", sem[9]), ("contradicted", sem[12]), ("pending_review", sem[17]), ("validated", sem[21]), ("rejected", sem[25]))
    )
    diff = "".join(
        f'<tr><td class="t">{sw(m)}{m}</td><td class="num">+{n}</td><td class="num">0</td><td class="num">0</td></tr>'
        for m, n in (("canonical", 2), ("episodic", 3), ("semantic", 6), ("procedural", 2), ("provenance", 26))
    )
    yes, no = chip("sí", "ok"), chip("no", "warn")
    strategies = "".join(
        f'<tr><td class="t mono">{s}</td><td class="num">{p}</td><td>{yes if keep else no}</td><td>{yes if keep else no}</td></tr>'
        for s, p, keep in (("merge", 2, True), ("rebase", 1, False), ("squash", 1, False))
    )
    merge = (
        f"vitruvio {PROJECT_FLAGS} simulacion \\\n  dist fetch empireo.studio/lucia/facultad-simulacion --tag latest --no-reconcile\n"
        f"vitruvio {PROJECT_FLAGS} simulacion reconcile plan {b.bare(offered)[:12]}\n"
        f"vitruvio {PROJECT_FLAGS} simulacion reconcile merge\nvitruvio {PROJECT_FLAGS} simulacion dist push"
    )
    content = (
        f'<a class="back" href="#">{icon("left", 14)}Proposals</a>'
        '<header class="blockhead"><h2 class="title"><span class="muted">#1</span> Episodios y procedimientos de la clase del 8 de septiembre</h2>'
        f'<p class="meta">{chip("abierto", "warn")}{chip("ejemplo")}<span><span class="handle">@lucia</span> <span class="muted">desde</span> <span class="mono">empireo.studio/lucia/facultad-simulacion</span></span>'
        f'<span class="mono">latest {icon("arrow", 13)} main</span></p></header>'
        '<p class="notice">Datos de ejemplo: el snapshot ofrecido y sus veredictos son inventados para este diseño; todo lo demás en la página es real.</p>'
        '<section class="headbar"><div class="stamps">'
        + stamp("ok", "Integrity", "intacto", "cada bloque ofrecido hashea a su id y cada módulo recalcula al root que nombra el snapshot ofrecido")
        + stamp("warn", "Authenticity", "attributable", "firmado por SHA256:Q2r8…mLk9 (lucia@frba.utn.edu.ar), una clave que este trust root no lista: identificada, sin autoridad")
        + "</div></section>"
        + box(
            '<b>Qué cambia</b><span class="muted">39 bloques ofrecidos</span>',
            '<table class="tbl"><thead><tr><th>Módulo</th><th class="num">+ ellos</th><th class="num">+ nosotros</th><th class="num">quitados</th></tr></thead>'
            f"<tbody>{diff}</tbody></table>",
        )
        + box(
            '<b>Veredicto por bloque</b><span class="muted">6 bloques</span>',
            '<table class="tbl"><thead><tr><th>Bloque</th><th class="c-kind">kind</th><th class="c-who">veredicto</th><th class="c-subject">problema</th></tr></thead>'
            f"<tbody>{verdicts}</tbody></table>",
        )
        + box(
            "<b>Estrategia</b>",
            '<table class="tbl"><thead><tr><th>strategy</th><th class="num">parents</th><th>conserva snapshots</th><th>conserva su firma</th></tr></thead>'
            f"<tbody>{strategies}</tbody></table>",
        )
        + '<section class="plain"><h2>Merge desde la CLI</h2><p class="muted">Empireo nunca firma por vos. Fetch, reconcile y push desde tu máquina; esta página se cierra sola cuando el head contiene el snapshot ofrecido.</p>'
        + cmd(merge)
        + "</section>"
    )
    rail = (
        f'<section><h2>Snapshot ofrecido</h2><dl><dt>digest</dt><dd>{digest(offered, 16)}</dd><dt>parents</dt><dd>{digest(HEAD["digest"], 8)}</dd>'
        f'<dt>ancestro</dt><dd>{digest(HEAD["digest"], 8)}<br><span class="muted small">desciende del head actual: una reconciliación a tres vías limpia</span></dd>'
        '<dt>bloques</dt><dd class="mono">+39</dd><dt>stance</dt><dd class="mono">offered</dd></dl></section>'
        f'<section><h2>Miembros</h2><dl><dt>owner</dt><dd><span class="handle">@{HANDLE}</span></dd>'
        '<dt>contributor</dt><dd><span class="handle">@lucia</span><br><span class="muted small">sin rol; repositorio propio</span></dd></dl></section>'
    )
    return content, rail


# ——— Brain settings ———
def brain_settings() -> tuple[str, str]:
    login = f"vitruvio registry login empireo.studio --username {HANDLE} --token-stdin"
    push = f"vitruvio {PROJECT_FLAGS} simulacion dist push"
    content = (
        pagehead("Configuración", "La visibilidad decide a quién deja hacer pull el registry; los miembros del proyecto siempre pueden, y solo su owner y maintainers pueden hacer push.")
        + '<form class="form" onsubmit="return false"><h3>General</h3>'
        f'<label class="field"><span>Descripción</span><textarea rows="2">{e(b.BRAIN["description"])}</textarea></label>'
        '<fieldset class="field"><legend>Visibilidad</legend><div class="choices">'
        f'<label class="choice"><input type="radio" name="vis" checked><span>{icon("globe", 16)}<b>público</b><small>cualquiera puede hacer pull</small></span></label>'
        f'<label class="choice"><input type="radio" name="vis"><span>{icon("lock", 16)}<b>privado</b><small>miembros del proyecto</small></span></label></div>'
        '<p class="hint">Un cambio de visibilidad rige desde el próximo token del registry, en minutos.</p></fieldset>'
        f'<label class="field short"><span>Tag por defecto</span><button class="sel wide" type="button"><span>latest</span>{icon("down", 13)}</button></label>'
        f'<div class="formrow"><button class="btn primary" type="submit">Guardar</button><button class="btn" type="button">{icon("history", 15)}<span>Releer el registry</span></button></div></form>'
        '<section class="plain"><h2>Publicar desde la CLI</h2><p class="muted">Iniciá sesión una vez con un token de acceso y hacé push. La página se actualiza cuando el registry reporta el push.</p>'
        + cmd(login) + cmd(push) + "</section>"
        '<section class="plain"><h2>Borrar el brain</h2><p class="muted">Es definitivo y para todos los miembros del proyecto. Libera su almacenamiento en el momento.</p>'
        '<div class="formrow"><button class="btn" type="button">Borrar este brain…</button></div></section>'
    )
    return content, ""


# ——— States ———
def empty_brain() -> tuple[str, str]:
    login = f"vitruvio registry login empireo.studio --username {HANDLE} --token-stdin"
    push = f"vitruvio {PROJECT_FLAGS} analisis-numerico dist push"
    content = (
        f'<section class="emptystate">{plate.plate("void")}<h2 class="title">Todavía no hay nada publicado</h2>'
        '<p class="read">Iniciá sesión una vez con un token de acceso y hacé push. La página se actualiza cuando el registry reporta el push.</p>'
        f'{cmd(login)}{cmd(push)}<p><a class="more" href="#">Crear un token de acceso {icon("right", 13)}</a></p></section>'
    )
    rail = (
        '<section><h2>Acerca de</h2><p class="read">Analisis numerico: metodos, error, estabilidad</p>'
        f'<dl><dt>proyecto</dt><dd><a href="#">{HANDLE}/{e(PROJECT["name"])}</a></dd><dt>repositorio</dt><dd class="mono wrap">empireo.studio/{HANDLE}/facultad-analisis-numerico</dd></dl></section>'
    )
    return content, rail


def loading() -> tuple[str, str]:
    row = '<div class="skrow"><i class="sk w30"></i><i class="sk w8"></i><i class="sk w16"></i><i class="sk w20"></i></div>'
    content = (
        '<section class="headbar" aria-busy="true"><div class="who"><i class="sk circle"></i><i class="sk w12"></i><i class="sk w20"></i><i class="sk w30"></i></div>'
        '<div class="stamps"><div class="stamp"><i class="sk w16"></i><i class="sk w12 seal"></i><i class="sk w70 why"></i></div>'
        '<div class="stamp"><i class="sk w16"></i><i class="sk w12 seal"></i><i class="sk w70 why"></i></div></div></section>'
        f'<section class="box" aria-busy="true"><header><i class="sk w12"></i><i class="sk w20"></i></header>{row * 5}</section>'
        f'<p class="installing">{brand.orbit(26)}Instalando el head para leerlo en profundidad…</p>'
    )
    rail = "".join(
        f'<section aria-busy="true"><i class="sk w30 h"></i><i class="sk w{a}"></i><i class="sk w{c}"></i><i class="sk w{d}"></i></section>'
        for a, c, d in ((90, 70, 40), (60, 80, 50), (40, 30, 20))
    )
    return content, rail


def plain_shell(mobile: bool, name: str, body: str, scope: str = "Empireo") -> str:
    side = "m" if mobile else "d"
    return (
        f'<article class="screen B {side}" data-name="{e(name)} · {"390" if mobile else "1440"}">'
        f'{b.topbar(crumbs=False, mobile=mobile, scope=scope)}{body}</article>'
    )


def not_found(mobile: bool) -> str:
    body = (
        f'<main class="lone">{plate.plate("lost")}<h1>Esta página no está</h1>'
        '<p class="read">Esa dirección no corresponde a un proyecto ni a un brain. Puede haber cambiado de nombre, o nunca se publicó.</p>'
        f'<div class="formrow"><a class="btn" href="#">Tus proyectos</a><a class="btn ghost" href="#">{icon("history", 15)}<span>Reintentar</span></a></div>'
        '<p class="muted mono small">empireo.studio/afiorenza/facultad/simulasion</p></main>'
    )
    return plain_shell(mobile, "No encontrada", body)


# ——— Account ———
def projects(mobile: bool) -> str:
    rows = []
    for br in PROJECT["brains"]:
        live = br["name"] == b.BRAIN["name"]
        vis = chip("público", with_icon="globe") if live else chip("privado", with_icon="lock")
        head = (
            f'<span class="headcol">{digest(HEAD["digest"], 12, strong=True)}<span class="muted">{HEAD["block_count"]} bloques · {when(HEAD["created_at"])}</span></span>'
            f'<span class="verdicts">{chip("intacto", "ok", "check")}{chip("authorized", "ok", "key")}</span>'
            if live
            else '<span class="headcol muted">sin push todavía</span><span class="verdicts"></span>'
        )
        rows.append(
            f'<li><span class="name"><a href="#">{e(br["name"])}</a>{vis}<span class="detail">{e(br.get("description") or "Sin descripción")}</span></span>{head}</li>'
        )
    key = TRUST["keys"][0]
    body = (
        '<main class="forge page"><div class="content">'
        + pagehead(
            "Proyectos",
            f"Sesión iniciada como {HANDLE}. Un proyecto agrupa brains; cada brain es un repositorio en el registry.",
            f'<button class="btn primary" type="button">{icon("plus", 15)}<span>Proyecto nuevo</span></button>',
        )
        + f'<section class="box project"><header><a class="pname" href="#">{e(PROJECT["name"])}</a><span class="muted">{e(PROJECT["description"])}</span>'
        f'<span class="push muted">{len(PROJECT["brains"])} brains</span></header><ul class="brains">{"".join(rows)}</ul>'
        f'<footer><a class="more" href="#">{icon("plus", 13)}Registrar un brain</a><a class="more" href="#">Linkear un brain externo</a></footer></section></div>'
        '<aside class="rail"><section><h2>Cuenta</h2>'
        f'<dl><dt>handle</dt><dd><span class="handle">@{HANDLE}</span></dd><dt>namespace</dt><dd class="mono">empireo.studio/{HANDLE}</dd></dl></section>'
        f'<section><h2>Claves SSH</h2><p><span class="digest" title="{e(key["fingerprint"])}"><b>{e(key["fingerprint"][:23])}</b>…</span><br>'
        f'<span class="muted small">{e(key["key_type"])} · {e(key["subject"])}</span></p><a class="more" href="#">Claves SSH {icon("right", 13)}</a></section>'
        f'<section><h2>Tokens de acceso</h2><p class="muted small">Lo que la CLI de vitruvio presenta al registry como contraseña.</p><a class="more" href="#">Tokens de acceso {icon("right", 13)}</a></section>'
        "</aside></main>"
    )
    return plain_shell(mobile, "Projects", body)


def account(mobile: bool) -> str:
    key = TRUST["keys"][0]
    nav = "".join(
        f'<a href="#"{" aria-current=page" if cur else ""}>{icon(ic, 15)}{label}</a>'
        for label, ic, cur in (("Claves SSH", "key", True), ("Tokens de acceso", "lock", False), ("Registries", "layers", False))
    )
    tokens = "".join(
        f'<li><span class="name"><b>{name}</b> <span class="mono muted">{prefix}</span>{chip("ejemplo")}<span class="detail">{meta}</span></span>'
        f'<button class="btn sm" type="button">Revocar</button></li>'
        for name, prefix, meta in (
            ("laptop", "empi_a9f3…", "registry:read · registry:write · usado 21 oct 2026 · vence 19 abr 2027"),
            ("ci", "empi_77c1…", "registry:read · nunca usado"),
        )
    )
    body = (
        f'<main class="forge page settings"><nav class="sidenav" aria-label="Configuración">{nav}</nav><div class="content">'
        + pagehead("Claves SSH", "Las claves públicas con las que firmás snapshots. Cuando un trust root o una firma nombra una de ellas, la página dice @vos.")
        + f'<ul class="items"><li><span class="name"><span class="digest"><b>{e(key["fingerprint"])}</b></span>{chip("verificada", "ok", "check")}'
        f'<span class="detail">{e(key["key_type"])} · {e(key["subject"])}</span></span><button class="btn sm" type="button">Quitar</button></li></ul>'
        '<form class="form" onsubmit="return false"><h3>Agregar una clave</h3>'
        '<label class="field short"><span>Título</span><input type="text" placeholder="laptop"></label>'
        '<label class="field"><span>Clave pública</span><textarea rows="3" placeholder="ssh-ed25519 AAAA… vos@host"></textarea></label>'
        f'<div class="formrow"><button class="btn primary" type="submit">Agregar clave</button><button class="btn" type="button">{icon("github", 15)}<span>Importar desde GitHub</span></button></div></form>'
        + pagehead("Tokens de acceso", "Lo que la CLI de vitruvio presenta al registry como contraseña. Un token se muestra una sola vez.")
        + f'<ul class="items">{tokens}</ul>'
        '<form class="form" onsubmit="return false"><h3>Token nuevo</h3>'
        '<label class="field short"><span>Nombre</span><input type="text" placeholder="laptop"></label>'
        '<label class="check"><input type="checkbox" checked><span>Permitir push <code>registry:write</code></span></label>'
        '<div class="formrow"><button class="btn primary" type="submit">Crear token</button></div></form></div></main>'
    )
    return plain_shell(mobile, "Account settings", body)


# ——— The page ———
def brain_screen(label: str, tab: str, parts: tuple[str, str], layout: str = "", **kw: object) -> list[str]:
    content, rail = parts
    return [b.shell_b(mobile, label, tab, content, rail, layout, **kw) for mobile in (False, True)]


def sets() -> list[tuple[str, str, str, list[str]]]:
    import more  # late: more builds on the helpers above

    overview = b.overview_parts()
    base = [
        ("overview", "Overview", "La portada del brain: head, los dos veredictos, módulos y actividad.", brain_screen("Overview", "Overview", overview)),
        ("modules", "Modules", "Un módulo y sus bloques. El selector cambia de tipo de memoria sin salir de la pantalla.", brain_screen("Modules", "Modules", modules())),
        ("block", "Block", "Un bloque: qué afirma, qué fuente cita y quién lo escribió.", brain_screen("Block", "Modules", block())),
        ("catalog", "Catalog", "Los ejes del conocimiento a la izquierda; las fuentes de la class elegida a la derecha.", brain_screen("Catalog", "Catalog", catalog(), "wide")),
        ("search", "Search", "Resultados con su módulo, su score y si verificaron. No tiene tab propia: se entra desde el buscador.", brain_screen("Search", "", search(), query=QUERY)),
        ("history", "History", "La cadena de snapshots sobre el first parent.", brain_screen("History", "History", history())),
        ("trust", "Trust", "Quién puede firmar y qué firmó el head.", brain_screen("Trust", "Trust", trust())),
        ("proposal", "Proposal", "Un snapshot ofrecido desde otro brain, juzgado bloque por bloque.", brain_screen("Proposal", "Proposals", proposal())),
        ("brain-settings", "Brain settings", "Descripción, visibilidad y tag por defecto.", brain_screen("Brain settings", "Settings", brain_settings(), "narrow")),
        ("projects", "Projects", "La entrada después de iniciar sesión.", [projects(False), projects(True)]),
        ("account", "Account settings", "Claves SSH y tokens de acceso.", [account(False), account(True)]),
        (
            "empty", "Brain sin publicar", "Registrado, todavía sin push. La lámina es el trazado de la rosa, antes de la tinta.",
            brain_screen("Vacío", "Overview", empty_brain(), name="analisis-numerico", public=False, lead="Analisis numerico: metodos, error, estabilidad", published=False),
        ),
        ("loading", "Cargando", "El esqueleto del overview mientras se instala el head.", brain_screen("Cargando", "Overview", loading())),
        ("not-found", "No encontrada", "Una dirección que no corresponde a nada. La lámina es la rosa sin su centro.", [not_found(False), not_found(True)]),
    ]
    by_id = {entry[0]: entry for entry in base} | {entry[0]: entry for entry in more.sets()}
    order = (
        "overview modules block catalog search history trust proposals proposal brain-settings "
        "projects project new-project onboarding account empty loading errors not-found layers"
    ).split()
    assert set(order) == set(by_id), set(order) ^ set(by_id)
    return [by_id[sid] for sid in order]


JS = b.JS + brand.FRAME_JS + """
const only = new URLSearchParams(location.search).get('only');
if (only) for (const el of document.body.children) if (el.tagName !== 'SCRIPT' && el.id !== only) el.style.display = 'none';
if (new URLSearchParams(location.search).get('check')) document.fonts.ready.then(() => {
  const skip = '.pop, .tabs, .seg, .sidenav';
  const bad = [...document.querySelectorAll('.screen, .spec')].map((s) => {
    const b = s.getBoundingClientRect();
    const n = [...s.querySelectorAll('*')].filter((el) => { const q = el.getBoundingClientRect(); return q.width > 0 && q.height > 0 && (q.right > b.right + 1 || q.left < b.left - 1) && !el.closest(skip); });
    return n.length ? `${s.dataset.name || s.querySelector('figcaption')?.textContent}:${n.length}:${n[0].className || n[0].tagName}` : null;
  }).filter(Boolean);
  const faces = [...document.fonts].filter((f) => f.status === 'loaded').map((f) => f.family.replace(/"/g, ''));
  document.documentElement.dataset.overflow = `screens=${document.querySelectorAll('.screen').length} bad=${bad.join('|') || 'none'} fonts=${[...new Set(faces)].join(',')}`;
});
const GO = {Overview: 'overview', Modules: 'modules', Catalog: 'catalog', History: 'history', Trust: 'trust', Proposals: 'proposals', Settings: 'brain-settings'};
const dest = (a) => {
  const label = [...a.childNodes].filter((n) => n.nodeType === 3 || (n.nodeType === 1 && !n.matches('.count, svg'))).map((n) => n.textContent).join('').trim();
  if (a.closest('.tabs.line')) return GO[label];
  if (a.matches('.back')) return GO[label] || 'modules';
  if (a.closest('.lockup-d') || a.querySelector('.lockup-d') || /^Tus proyectos$/.test(label)) return 'projects';
  if (a.matches('.avatar') || a.closest('.sidenav') || /^(Claves SSH|Tokens de acceso|Crear un token de acceso)/.test(label)) return 'account';
  if (a.matches('.pname')) return 'project';
  if (/^(Registrar un brain|Linkear un brain externo)$/.test(label)) return 'project';
  if (a.closest('.brains')) return label === 'simulacion' ? 'overview' : 'empty';
  if (a.matches('.rtitle') && a.closest('#proposals')) return 'proposal';
  if (a.closest('#overview') && a.closest('.tbl')) return 'modules';
  if (a.closest('#modules') && a.closest('.tbl')) return 'block';
  if (a.closest('#search') && a.matches('.rtitle')) return 'block';
  if (/^Toda la historia/.test(label)) return 'history';
  if (/^Proyecto nuevo$/.test(label)) return 'new-project';
  if (/^Cancelar$/.test(label) && a.closest('#new-project')) return 'projects';
};
document.addEventListener('click', (ev) => {
  const a = ev.target.closest('.screen a, .screen button');
  if (!a) return;
  const id = dest(a), set = id && document.getElementById(id);
  if (a.matches('a')) ev.preventDefault();
  if (!set) return;
  const mobile = !!a.closest('.screen.m'), canvas = set.querySelector('.canvas'), frame = set.querySelector(mobile ? '.screen.m' : '.screen.d');
  set.scrollIntoView({block: 'start'});
  if (canvas && frame) canvas.scrollLeft = Math.max(0, frame.offsetLeft - canvas.offsetLeft - 24);
});
const shift = +new URLSearchParams(location.search).get('x');
if (shift) for (const c of document.querySelectorAll('.canvas')) c.scrollLeft = shift;
for (const strip of document.querySelectorAll('.screen.m .tabs .in')) {
  const cur = strip.querySelector('[aria-current]');
  if (cur) strip.scrollLeft = Math.max(0, cur.offsetLeft - 16);
}
"""


def page() -> str:
    b.LOCKUP, b.MARK = brand.lockup(), brand.inline(64, small=False, cls="mark")
    all_sets = sets()
    nav = "".join(f'<a href="#{sid}">{e(title)}</a>' for sid, title, _, _ in all_sets)
    body = "".join(
        f'<div class="set" id="{sid}"><h2>{e(title)}</h2><p class="muted">{e(note)}</p><div class="canvas">{"".join(screens)}</div></div>'
        for sid, title, note, screens in all_sets
    )
    css = b.CSS + "".join((b.HERE / name).read_text() for name in ("screens.css", "type.css", "brand.css", "ui.css")) + brand.ORBIT_CSS + plate.css()
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Empireo · v2 · pantallas</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Geist:wght@100..900&family=Geist+Mono:wght@400;500&display=swap">
<style>{css}</style></head>
<body>
<div class="doc">
  <h1>Empireo, pantalla por pantalla</h1>
  <p class="lede">La estructura elegida (B, forge) llevada a {len(all_sets)} superficies y sus estados, a 1440 y 390, con los datos reales del brain <code>simulacion</code>. Lo que ningún fixture respalda lleva la marca <span class="chip">ejemplo</span>. Las pestañas, el logo, los nombres de brain y los enlaces llevan a su pantalla.</p>
</div>
<nav class="jump" aria-label="Pantallas">{nav}</nav>
{body}
<script>{JS}{plate.JS}</script>
</body></html>
"""


if __name__ == "__main__":
    out = b.HERE / "screens.html"
    out.write_text(page())
    print(f"wrote {out} ({out.stat().st_size} bytes)")
