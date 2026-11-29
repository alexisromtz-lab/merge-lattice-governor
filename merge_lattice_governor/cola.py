"""Cola: la promesa de lotes sobre una cola viva, sin clonar el repositorio ajeno.

El gobernador mide soportes con ``diff(merge-base, rama)`` sobre un clon efímero
(``scripts/recibo_cola.py``). Esta vía los lee de la API —``gh pr list --json
files``— y no necesita disco, porque la aritmética que decide los lotes es la
misma función pura de :mod:`merge_lattice_governor.lotes`: aquí no se duplica
una sola regla.

Medido el 28-Nov-2026 sobre ``github/gh-stack`` (6 PRs abiertos): los seis
conjuntos de la API son **idénticos** a los del recibo de git, y la partición
sale 15 pares → 7 seguros → 4 lotes en 0,2 ms. Dos oráculos independientes
sobre la misma cola; n=1.

Límite declarado, y es la razón de que el trinquete exista: la API **trunca**
``files`` en 300 rutas y reporta un rename como una entrada con
``previousFilename``. Truncar produce pares «independientes» falsos —el error
peligroso, porque promete un lote que choca—, así que un PR truncado no entra
en ningún lote compartido: se declara en ``sin_medir`` y corre solo. Un rename
aporta las **dos** rutas, así que el soporte queda como superconjunto: la misma
dirección conservadora que ``--no-renames`` en la vía de git.
"""

from __future__ import annotations

import argparse
import itertools
import json
import subprocess
import sys
from pathlib import Path

from . import lotes as L

ESQUEMA = "merge-lattice-governor/cola/1"
TOPE_FILES = 300
RC_OK = 0
RC_MEDICION = 1
RC_ENTRADA = 2


def cola(slug: str, limite: int) -> list[dict]:
    """Los PRs abiertos con sus rutas, tal como los publica la API."""
    cmd = [
        "gh", "pr", "list", "--repo", slug, "--state", "open",
        "--limit", str(limite), "--json", "number,title,files",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        lineas = (proc.stderr or proc.stdout).strip().splitlines()
        raise RuntimeError(lineas[-1] if lineas else f"RC {proc.returncode} · gh pr list")
    return json.loads(proc.stdout)


def soportes_de(prs: list[dict]) -> tuple[dict[str, tuple[str, ...]], list[str]]:
    """``(soportes, sin_medir)`` desde ``gh pr list --json number,files``.

    ``sin_medir`` no es un cero: es la lista de PRs cuyo conjunto de rutas la API
    no declara completo. Se nombran y no se mezclan.
    """
    soportes: dict[str, tuple[str, ...]] = {}
    sin_medir: list[str] = []
    for pr in prs:
        ref = f"pr-{pr['number']}"
        rutas = pr.get("files") or []
        if len(rutas) >= TOPE_FILES:
            sin_medir.append(ref)
            continue
        conjunto: set[str] = set()
        for ficha in rutas:
            conjunto.add(ficha["path"])
            if ficha.get("previousFilename"):
                conjunto.add(ficha["previousFilename"])
        soportes[ref] = tuple(sorted(conjunto))
    return soportes, sorted(sin_medir)


def plan(slug: str, soportes: dict[str, tuple[str, ...]], sin_medir: list[str] | None = None) -> dict:
    """El recibo: pares, lotes y cota, sobre las funciones puras de :mod:`lotes`."""
    sin_medir = list(sin_medir or [])
    refs = sorted(soportes)
    grafo = L.choques(soportes)
    pares = itertools.combinations(refs, 2)
    total = len(refs) * (len(refs) - 1) // 2
    no_seguros = sum(1 for a, b in pares if b in grafo[a])
    grupos = [list(g) for g in (L.colorear(grafo) if grafo else ())]
    grupos += [[ref] for ref in sin_medir]
    numero = len(grupos)
    return {
        "schema": ESQUEMA,
        "repo": slug,
        "prs_abiertos": len(refs) + len(sin_medir),
        "prs_medidos": len(refs),
        "sin_medir": sin_medir,
        "pares": {"total": total, "seguros": total - no_seguros, "no_seguros": no_seguros},
        "lotes": grupos,
        "numero_de_lotes": numero,
        "cota_inferior": L.cota_inferior(soportes),
        "minimo_probado": numero == L.cota_inferior(soportes),
        "corridas_seriales": len(refs) + len(sin_medir),
        "reduccion_ci_pct": (
            round(100 * (len(refs) + len(sin_medir) - numero) / (len(refs) + len(sin_medir)), 1)
            if refs or sin_medir else 0.0
        ),
        "soportes": {ref: list(rutas) for ref, rutas in soportes.items()},
    }


def resumen(r: dict) -> str:
    """Lo que un humano lee, en vocabulario que viaja.

    Dos contratos a la vez: cada cifra de aquí existe en el recibo (RC 5
    ``FUERA_PROCEDENCIA`` lo exige) y ninguna palabra del vocabulario interno
    aparece (RC 2 ``FUERA_VOCABULARIO``). Por eso dice «reparto» y no *partición*
    y «el mínimo posible» y no *cota inferior*: el texto nace publicable.
    """
    p = r["pares"]
    lineas = [
        f"`{r['repo']}`: {r['prs_abiertos']} PRs abiertos, {r['prs_medidos']} con rutas declaradas.",
        f"De {p['total']} pares, {p['seguros']} no comparten archivo y {p['no_seguros']} sí.",
        f"El reparto da {r['numero_de_lotes']} lotes que pueden correr a la vez "
        f"({r['cota_inferior']} es el mínimo posible) frente a {r['corridas_seriales']} "
        f"corridas seriales: {r['reduccion_ci_pct']} de ahorro.",
    ]
    if r["sin_medir"]:
        lineas.append(
            f"Sin medir, cada uno corre solo: {', '.join(r['sin_medir'])} "
            f"(la API no declara completo su conjunto de rutas)"
        )
    for i, grupo in enumerate(r["lotes"], 1):
        lineas.append(f"  lote {i}: {', '.join(grupo)}")
    return "\n".join(lineas)


def desde_recibo(ruta: Path) -> dict:
    """Recalcula la partición desde un recibo ya publicado, sin red ni git."""
    crudo = json.loads(ruta.read_text(encoding="utf-8"))
    soportes = crudo.get("soportes") or (crudo.get("medicion") or {}).get("soportes") or {}
    if not soportes:
        raise ValueError("el recibo no publica `soportes`: sin población no hay denominador")
    sujeto = crudo.get("sujeto") or crudo.get("repo")
    slug = sujeto if sujeto not in (None, "", ".") else ruta.parent.name
    return plan(slug, {k: tuple(v) for k, v in soportes.items()})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="mlg queue",
        description="Plan exacto de lotes de CI sobre la cola abierta, sin clonar.",
    )
    p.add_argument("--repo", default="", help="owner/repo de la cola (o --recibo)")
    p.add_argument("--recibo", default="", help="recalcula desde un recibo.json: cero red, cero git")
    p.add_argument("--limite", type=int, default=200, help="tope de PRs a enumerar")
    p.add_argument("--json", action="store_true", help="sólo el recibo, compacto")
    args = p.parse_args(argv)

    if args.recibo:
        try:
            r = desde_recibo(Path(args.recibo))
        except (OSError, ValueError) as error:
            print(f"RC {RC_MEDICION} · {error}", file=sys.stderr)
            return RC_MEDICION
    elif args.repo:
        try:
            prs = cola(args.repo, args.limite)
        except (RuntimeError, json.JSONDecodeError) as error:
            print(f"RC {RC_MEDICION} · {error}", file=sys.stderr)
            return RC_MEDICION
        if not prs:
            print(f"RC {RC_MEDICION} · {args.repo} no tiene PRs abiertos: sin población no hay denominador",
                  file=sys.stderr)
            return RC_MEDICION
        r = plan(args.repo, *soportes_de(prs))
    else:
        print("RC 2 · falta --repo owner/nombre (o --recibo <ruta>)", file=sys.stderr)
        return RC_ENTRADA

    if args.json:
        print(json.dumps(r, ensure_ascii=False))
        return RC_OK
    print(resumen(r))
    return RC_OK


if __name__ == "__main__":
    sys.exit(main())
