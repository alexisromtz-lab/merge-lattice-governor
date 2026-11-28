#!/usr/bin/env python3
"""Recibo de cola: convierte los PRs abiertos de un repositorio ajeno en una medición.

Tres actos, en este orden: enumerar la cola viva (``gh pr list``), materializarla como
refs en un clon efímero, y preguntarle al gobernador en modo ``--lotes --prescribir``.
Emite ``recibo.json`` (crudo + procedencia, para recalcular sin volver a clonar) y
``recibo.md`` (lo que se despacha). El clon se purga siempre: el árbol de quien invoca
no gana ni una ruta.

El clon es completo por defecto. Un clon parcial (``--filtro blob:none``) ahorra disco
pero obliga a pedir cada blob por red; si el gobernador no puede leerlo para con RC 2
nombrando el blob faltante, que es la conducta honesta y no un falso limpio.

Uso:
    python scripts/recibo_cola.py --slug python-poetry/poetry
    python scripts/recibo_cola.py --slug owner/repo --limite 300 --salida evidencia/2026-11-28
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

RAIZ_PAQUETE = Path(__file__).resolve().parent.parent
ESQUEMA = "platino/recibo-de-cola/1"


def correr(cmd: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    """Sale con la última línea de stderr en el mensaje: es la que nombra la causa."""
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    if proc.returncode != 0:
        lineas = (proc.stderr or proc.stdout).strip().splitlines()
        ultima = lineas[-1] if lineas else "sin salida"
        raise RuntimeError(f"RC {proc.returncode} · {' '.join(cmd[:4])}… · {ultima}")
    return proc.stdout


def cola(slug: str, limite: int) -> list[dict]:
    salida = correr(
        [
            "gh", "pr", "list", "--repo", slug, "--state", "open",
            "--limit", str(limite), "--json", "number,createdAt,isDraft",
        ]
    )
    return json.loads(salida)


def tronco(repo: Path) -> str:
    """El tronco del repositorio ajeno lo declara el repositorio, no este script."""
    try:
        ref = correr(["git", "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"], cwd=repo)
        return ref.strip().split("/", 1)[1]
    except RuntimeError:
        for candidato in ("main", "master"):
            sonda = subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{candidato}"],
                cwd=repo, capture_output=True,
            )
            if sonda.returncode == 0:
                return candidato
        raise RuntimeError("RC 2 · origin no declara tronco: ni main ni master existen") from None


def antiguedad(prs: list[dict], ahora: datetime) -> dict:
    """Días que lleva abierta la cola. Sin cola no hay mediana: ``null``, no cero."""
    if not prs:
        return {"mediana": None, "p90": None, "maxima": None}
    dias = sorted(
        (ahora - datetime.fromisoformat(p["createdAt"].replace("Z", "+00:00"))).total_seconds() / 86400
        for p in prs
    )
    return {
        "mediana": round(statistics.median(dias), 1),
        "p90": round(dias[min(len(dias) - 1, int(0.9 * len(dias)))], 1),
        "maxima": round(dias[-1], 1),
    }


def cuellos(medicion: dict) -> list[dict]:
    """Rutas que bloquean, por número de ramas. ``chocan=[]`` es medido y limpio."""
    cuenta: dict[str, int] = {}
    for fila in medicion.get("prescripcion") or []:
        for ruta in fila.get("chocan") or []:
            cuenta[ruta] = cuenta.get(ruta, 0) + 1
    return [{"ruta": ruta, "ramas": n} for ruta, n in sorted(cuenta.items(), key=lambda kv: (-kv[1], kv[0]))]


def medir(repo: Path, base: str, refs: list[str], jobs: int) -> tuple[dict, float, str]:
    """``base`` es el ref tal cual lo va a resolver git: ``origin/main`` o ``main``."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(RAIZ_PAQUETE) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    cmd = [
        sys.executable, "-m", "merge_lattice_governor",
        "--repo", str(repo), "--base", base,
        *[arg for ref in refs for arg in ("--ref", ref)],
        "--lotes", "--prescribir", "--jobs", str(jobs), "--json",
    ]
    inicio = time.monotonic()
    crudo = correr(cmd, cwd=repo, env=env)
    transcurrido = time.monotonic() - inicio
    return json.loads(crudo), transcurrido, " ".join(cmd)


def recibo(slug: str, medicion: dict, prs: list[dict], sha_tronco: str, base: str,
           transcurrido: float, comando: str, ahora: datetime) -> dict:
    corte = medicion.get("particion") or {}
    medido = (corte.get("REBASE_LIMPIO", 0) + corte.get("BLOQUEADO_POR_TRONCO", 0)) or 1
    crudo = json.dumps(medicion, sort_keys=True, ensure_ascii=False).encode()
    return {
        "schema": ESQUEMA,
        "sujeto": slug,
        "medido_en": ahora.isoformat(timespec="seconds"),
        "gobernador": {
            "version": medicion.get("version"),
            "comando": comando,
            "segundos": round(transcurrido, 2),
            "segundos_por_rama": round(transcurrido / max(1, len(prs)), 3),
        },
        "tronco": {"base": base, "sha": sha_tronco},
        "cola": {
            "abiertos": len(prs),
            "borradores": sum(1 for p in prs if p.get("isDraft")),
            "antiguedad_dias": antiguedad(prs, ahora),
        },
        "corte": corte,
        "tasa_bloqueo": round(corte.get("BLOQUEADO_POR_TRONCO", 0) / medido, 4),
        "lotes": {
            "numero": medicion.get("numero_de_lotes"),
            "cota_inferior": medicion.get("cota_inferior"),
            "minimo_probado": medicion.get("minimo_probado"),
            "pares": medicion.get("pares"),
        },
        "cuellos": cuellos(medicion)[:10],
        "procedencia": {"md5_crudo": hashlib.md5(crudo).hexdigest(), "bytes_crudo": len(crudo)},
        "medicion": medicion,
    }


def markdown(r: dict) -> str:
    cola_ = r["cola"]
    corte = r["corte"]
    lotes = r["lotes"]
    medido = (corte.get("REBASE_LIMPIO", 0) + corte.get("BLOQUEADO_POR_TRONCO", 0)) or 0
    lineas = [
        f"# Cola de `{r['sujeto']}`",
        "",
        f"Medido con `merge-lattice-governor {r['gobernador']['version']}` el {r['medido_en'][:10]} "
        f"sobre el tronco `{r['tronco']['base']}@{r['tronco']['sha'][:8]}`.",
        "",
        f"- **{cola_['abiertos']} PRs abiertos** ({cola_['borradores']} en borrador) · "
        f"antigüedad mediana {cola_['antiguedad_dias']['mediana']} días · "
        f"p90 {cola_['antiguedad_dias']['p90']} · máxima {cola_['antiguedad_dias']['maxima']}",
        f"- **{corte.get('BLOQUEADO_POR_TRONCO', 0)} de {medido} ({r['tasa_bloqueo']:.1%})** "
        f"chocan contra el tronco **antes** de consumir un segundo de CI",
        f"- **{corte.get('REBASE_LIMPIO', 0)}** rebasan limpias · "
        f"{corte.get('NO_MEDIDO', 0)} no medibles · {corte.get('AL_DIA', 0)} al día",
        f"- **{lotes['numero']} lotes** de CI sin choque posible "
        f"(cota inferior {lotes['cota_inferior']}, mínimo probado: {lotes['minimo_probado']}) "
        f"frente a {cola_['abiertos']} corridas seriales",
        f"- Coste de la medición: **{r['gobernador']['segundos']} s** "
        f"({r['gobernador']['segundos_por_rama']} s/rama), cero runners",
        "",
    ]
    if r["cuellos"]:
        lineas += ["## Archivos cuello de botella", "", "| ruta | ramas que chocan ahí |", "|---|---:|"]
        lineas += [f"| `{c['ruta']}` | {c['ramas']} |" for c in r["cuellos"]]
        lineas.append("")
    lineas += [
        "## Qué no afirma",
        "",
        "- La disyunción de archivos es **cota superior** de paralelismo: dos ramas en archivos "
        "distintos pueden chocar igual por semántica (rename de export, cambio de firma).",
        "- `BLOQUEADO_POR_TRONCO` tiene **0 falsos bloqueos** sobre 340 rebases reales; la "
        "dirección permisiva conserva ~13 % de falsas limpias en ramas con merges internos.",
        "- No es un parche ni un cambio en el repositorio auditado: es lectura sobre un clon "
        "efímero ya purgado.",
        "",
        f"Procedencia: `md5 {r['procedencia']['md5_crudo']}` · "
        f"{r['procedencia']['bytes_crudo']} B de crudo en `recibo.json`.",
        "",
    ]
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="recibo_cola", description=__doc__.splitlines()[0])
    p.add_argument("--slug", required=True, help="owner/repo de la cola a medir")
    p.add_argument("--limite", type=int, default=200, help="tope de PRs a enumerar")
    p.add_argument("--salida", default="", help="directorio destino (por defecto evidencia/<fecha>/<repo>)")
    p.add_argument("--jobs", type=int, default=0, help="hilos del gobernador (0 = auto)")
    p.add_argument("--filtro", default="", help="filtro de parcialidad del clon (p. ej. blob:none)")
    args = p.parse_args(argv)

    ahora = datetime.now(timezone.utc)
    prs = cola(args.slug, args.limite)
    if not prs:
        print(f"RC 1 · {args.slug} no tiene PRs abiertos: sin población no hay denominador", file=sys.stderr)
        return 1

    nombre = args.slug.split("/")[-1]
    destino = Path(args.salida) if args.salida else Path("evidencia") / ahora.strftime("%Y-%m-%d") / nombre
    refs = [f"mlg/pr-{p['number']}" for p in prs]
    refspecs = [f"+refs/pull/{p['number']}/head:refs/heads/{ref}" for p, ref in zip(prs, refs)]

    with tempfile.TemporaryDirectory(prefix="mlg-cola-") as tmp:
        repo = Path(tmp) / "repo"
        print(f"clonando {args.slug}…", file=sys.stderr)
        clon = ["git", "clone", "--quiet", "--no-checkout"]
        if args.filtro:
            clon.append(f"--filter={args.filtro}")
        correr(clon + [f"https://github.com/{args.slug}.git", str(repo)])
        base = tronco(repo)
        sha = correr(["git", "rev-parse", f"origin/{base}"], cwd=repo).strip()
        print(f"tronco {base}@{sha[:8]} · materializando {len(refs)} refs de PR…", file=sys.stderr)
        correr(["git", "fetch", "--quiet", "--no-tags", "origin", *refspecs], cwd=repo)
        medicion, transcurrido, comando = medir(repo, f"origin/{base}", refs, args.jobs)

    r = recibo(args.slug, medicion, prs, sha, base, transcurrido, comando, ahora)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "recibo.json").write_text(json.dumps(r, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (destino / "recibo.md").write_text(markdown(r), encoding="utf-8")
    print(markdown(r))
    print(f"escrito en {destino}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
