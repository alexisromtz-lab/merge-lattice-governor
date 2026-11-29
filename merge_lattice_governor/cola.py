"""Cola: la promesa de lotes sobre una cola viva, sin clonar el repositorio ajeno.

El gobernador mide soportes con ``diff(merge-base, rama)`` sobre un clon efímero
(``scripts/recibo_cola.py``). Esta vía los lee de la API —``gh pr list --json
files``— y no necesita disco, porque la aritmética que decide los lotes es la
misma función pura de :mod:`merge_lattice_governor.lotes`: aquí no se duplica
una sola regla.

Medido el 28-Nov-2026 sobre ``github/gh-stack`` (6 PRs): los seis conjuntos son
**idénticos** a los del recibo de git. Medido ese día sobre ``cli/cli`` (58
PRs): 51 idénticos y **9 no**, siempre en la misma dirección —la API calla, no
inventa: 0 de 1653 pares contradicen ``API ⊆ git``—. Por eso esta vía **no
promete**: es un pre-filtro. Los choques que declara son reales; los que no ve
no están probados, y hay que remedirlos con historia antes de fusionar en lote.

Las dos causas de la diferencia se nombran, y sólo una se arregla aquí:

- **Tope de ``gh pr list --json files``: 100 rutas medidas** (no 300). Dos PRs
  de ``cli/cli`` venían cortados en 100 con 195 y 314 reales. Se recuperan con
  ``--exacto``, que pagina ``/pulls/N/files``; si también topa, el PR se declara
  en ``sin_medir`` y corre solo.
- **Base que publica GitHub ≠ base del rebase.** GitHub difunde el PR contra la
  punta de su base registrada, que puede ser más nueva que el punto de fork: las
  rutas que el tronco ya aplicó desaparecen del conjunto. Se arregla con
  ``--compare``, que difunde desde la base común; la vista por defecto no
  certifica.

Un rename aporta las **dos** rutas en las tres vías (``previousFilename``,
``previous_filename`` y las dos del diff), así que el soporte queda como
superconjunto: la misma dirección conservadora que ``--no-renames`` en la vía de
git.

**La cola no es absoluta: es una sección sobre la fibra de la base.** El grafo de
choques depende del commit de la rama base en el instante de captura, así que un
merge al tronco entre dos corridas recompone las aristas sin que nadie haya
tocado un PR. Por eso ``--compare`` sella ``base_sha`` en el recibo: dos capturas
sólo son comparables si comparten fibra, y el recibo lo dice en vez de suponerlo.
"""

from __future__ import annotations

import argparse
import itertools
import json
import subprocess
import sys
from concurrent import futures
from pathlib import Path

from . import lotes as L

ESQUEMA = "merge-lattice-governor/cola/1"
#: Tope **medido** de `gh pr list --json files`: un PR con 195 y otro con 314
#: rutas se publicaron con 100 exactas el 28-Nov-2026 sobre `cli/cli`.
TOPE_FILES = 100
#: Tope del endpoint paginado `/pulls/N/files`; por encima, no se afirma nada.
TOPE_PAGINADO = 3000
#: Tope de `files` en `/compare/{base}...{cabeza}`; por encima, no se afirma nada.
TOPE_COMPARE = 300
#: Hilos por defecto de la vía `--compare`; el gobernador usa la misma cota.
HILOS_COMPARE = 8
VISTA_API = "base-que-publica-github"
VISTA_COMPARE = "base-comun-que-publica-github"
VISTA_GIT = "base-del-rebase"
GARANTIA = "los choques declarados son reales; los ausentes no están probados"
GARANTIA_COMPARE = "soportes medidos contra la base común, sin clonar"
RC_OK = 0
RC_MEDICION = 1
RC_ENTRADA = 2


def cola(slug: str, limite: int) -> list[dict]:
    """Los PRs abiertos con sus rutas, tal como los publica la API."""
    cmd = [
        "gh", "pr", "list", "--repo", slug, "--state", "open",
        "--limit", str(limite),
        "--json", "number,title,files,headRefName,headRepositoryOwner",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        lineas = (proc.stderr or proc.stdout).strip().splitlines()
        raise RuntimeError(lineas[-1] if lineas else f"RC {proc.returncode} · gh pr list")
    return json.loads(proc.stdout)


def rutas_paginadas(slug: str, numero: int) -> list[str]:
    """Las rutas completas de un PR, por ``/pulls/N/files`` paginado.

    Un rename llega como dos fichas con ``previous_filename``: se devuelven las
    dos, igual que en la vía de ``gh pr list``.
    """
    cmd = [
        "gh", "api", f"repos/{slug}/pulls/{numero}/files?per_page=100", "--paginate",
        "--jq", '.[] | .filename, (.previous_filename // "")',
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"RC {proc.returncode} · gh api pulls/{numero}/files")
    return [linea for linea in proc.stdout.splitlines() if linea.strip()]


def soportes_de(
    prs: list[dict], slug: str = "", exacto: bool = False
) -> tuple[dict[str, tuple[str, ...]], list[str]]:
    """``(soportes, sin_medir)`` desde ``gh pr list --json number,files``.

    ``sin_medir`` no es un cero: es la lista de PRs cuyo conjunto de rutas la API
    no declara completo. Se nombran y no se mezclan. Con ``exacto`` se pide el
    conjunto completo por el endpoint paginado antes de renunciar al PR.
    """
    soportes: dict[str, tuple[str, ...]] = {}
    sin_medir: list[str] = []
    for pr in prs:
        ref = f"pr-{pr['number']}"
        rutas = pr.get("files") or []
        if len(rutas) >= TOPE_FILES:
            completo = []
            if exacto and slug:
                try:
                    completo = rutas_paginadas(slug, pr["number"])
                except RuntimeError:
                    completo = []
            if len(completo) < len(rutas) or len(completo) >= TOPE_PAGINADO:
                sin_medir.append(ref)
                continue
            soportes[ref] = tuple(sorted(set(completo)))
            continue
        conjunto: set[str] = set()
        for ficha in rutas:
            conjunto.add(ficha["path"])
            if ficha.get("previousFilename"):
                conjunto.add(ficha["previousFilename"])
        soportes[ref] = tuple(sorted(conjunto))
    return soportes, sorted(sin_medir)



def rama_por_defecto(slug: str) -> str:
    """La rama contra la que GitHub difunde los PRs de ``slug``."""
    proc = subprocess.run(
        ["gh", "api", f"repos/{slug}", "--jq", ".default_branch"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"RC {proc.returncode} · gh api repos/{slug}")
    return proc.stdout.strip()


def rutas_compare(slug: str, base: str, pr: dict) -> list[str]:
    """Las rutas de un PR medidas contra la **base común**, sin clonar.

    ``/compare`` difunde desde el *merge base*, no desde la punta de la base
    registrada: es la diferencia que costaba las rutas que el tronco ya aplicó.
    Un rename aporta las dos rutas, igual que las otras vías.
    """
    cabeza = (pr.get("headRepositoryOwner") or {}).get("login") or slug.split("/")[0]
    ref = pr.get("headRefName") or ""
    cmd = [
        "gh", "api",
        f"repos/{slug}/compare/{base}...{cabeza}:{ref}?per_page=100", "--paginate",
        "--jq", '.files[]? | .filename, (.previous_filename // empty)',
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"RC {proc.returncode} · gh api compare {base}...{cabeza}:{ref}")
    return [linea for linea in proc.stdout.splitlines() if linea.strip()]


def sha_de_base(slug: str, base: str) -> str:
    """El commit de la base en el instante de captura: la fibra del retículo.

    Sin este ancla dos recibos del mismo repositorio y la misma vista no son
    comparables, porque un merge al tronco recompone las aristas de choque sin
    que nadie haya tocado un PR. Si la llamada falla se publica ``NO_MEDIDO``:
    un ancla ausente no se rellena con la fecha ni con un sha adivinado.
    """
    proc = subprocess.run(
        ["gh", "api", f"repos/{slug}/git/ref/heads/{base}", "--jq", ".object.sha"],
        capture_output=True, text=True,
    )
    sha = proc.stdout.strip()
    return sha if proc.returncode == 0 and sha else "NO_MEDIDO"


def _rutas_o_nada(slug: str, base: str, pr: dict) -> list[str] | None:
    """Las rutas del PR, o ``None`` si el endpoint no las publica."""
    try:
        return rutas_compare(slug, base, pr)
    except RuntimeError:
        return None


def soportes_compare(
    slug: str, base: str, prs: list[dict], jobs: int = 0
) -> tuple[dict[str, tuple[str, ...]], list[str]]:
    """``(soportes, sin_medir)`` con una llamada a ``/compare`` por PR.

    Los hilos sólo cambian el tiempo de pared: ``map`` devuelve en el orden de
    ``prs``, así que el recibo es idéntico bit a bit con cualquier ``jobs``.
    """
    trabajadores = jobs or min(HILOS_COMPARE, max(1, len(prs)))
    with futures.ThreadPoolExecutor(max_workers=trabajadores) as pool:
        crudas = list(pool.map(lambda pr: _rutas_o_nada(slug, base, pr), prs))
    soportes: dict[str, tuple[str, ...]] = {}
    sin_medir: list[str] = []
    for pr, rutas in zip(prs, crudas):
        ref = f"pr-{pr['number']}"
        if not rutas or len(rutas) >= TOPE_COMPARE:
            sin_medir.append(ref)
            continue
        soportes[ref] = tuple(sorted(set(rutas)))
    return soportes, sorted(sin_medir)


def plan(
    slug: str,
    soportes: dict[str, tuple[str, ...]],
    sin_medir: list[str] | None = None,
    vista: str = VISTA_GIT,
    base: str = "",
    base_sha: str = "",
) -> dict:
    """El recibo: pares, lotes y cota, sobre las funciones puras de :mod:`lotes`.

    ``base`` y ``base_sha`` son la fibra de la medición. Se publican siempre, con
    ``NO_MEDIDO`` cuando la vía no los conoce: una llave ausente obliga al lector
    a adivinar si el campo no aplica o si no se midió.
    """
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
        "vista": vista,
        "garantia": {
            VISTA_API: GARANTIA,
            VISTA_COMPARE: GARANTIA_COMPARE,
        }.get(vista, "soportes medidos contra el punto de fork"),
        "base": base or "NO_MEDIDO",
        "base_sha": base_sha or "NO_MEDIDO",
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
    api = r.get("vista") == VISTA_API
    lineas = [
        f"`{r['repo']}`: {r['prs_abiertos']} PRs abiertos, {r['prs_medidos']} con rutas declaradas.",
        f"De {p['total']} pares, {p['seguros']} no comparten archivo y {p['no_seguros']} sí.",
        "",
    ]
    if api:
        lineas.append(
            f"Los {p['no_seguros']} choques son reales: la API no inventa rutas. "
            f"Los pares que no marca no están probados — la API puede callar rutas de un PR "
            f"cuando el tronco se movió después de abrirlo, así que antes de fusionar en lote "
            f"hay que remedir con historia."
        )
        lineas.append("")
    lineas.append(
        f"El reparto sobre esas rutas da {r['numero_de_lotes']} lotes frente a "
        f"{r['corridas_seriales']} corridas seriales: {r['reduccion_ci_pct']} de ahorro."
    )
    lineas.append("")
    if r["sin_medir"]:
        lineas.append(
            f"Sin medir, cada uno corre solo: {', '.join(r['sin_medir'])} "
            f"(la API no declara completo su conjunto de rutas)"
        )
    for grupo in r["lotes"]:
        lineas.append(f"  · {', '.join(grupo)}")
    return "\n".join(lineas)


def desde_recibo(ruta: Path) -> dict:
    """Recalcula la partición desde un recibo ya publicado, sin red ni git."""
    crudo = json.loads(ruta.read_text(encoding="utf-8"))
    soportes = crudo.get("soportes") or (crudo.get("medicion") or {}).get("soportes") or {}
    if not soportes:
        raise ValueError("el recibo no publica `soportes`: sin población no hay denominador")
    sujeto = crudo.get("sujeto") or crudo.get("repo")
    slug = sujeto if sujeto not in (None, "", ".") else ruta.parent.name
    # El ancla de la fibra viaja con el recibo: recalcular sin ella sería
    # publicar otra medición bajo el mismo nombre.
    return plan(
        slug,
        {k: tuple(v) for k, v in soportes.items()},
        vista=crudo.get("vista") or VISTA_GIT,
        base=crudo.get("base") or "",
        base_sha=crudo.get("base_sha") or "",
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="mlg queue",
        description="Plan exacto de lotes de CI sobre la cola abierta, sin clonar.",
    )
    p.add_argument("--repo", default="", help="owner/repo de la cola (o --recibo)")
    p.add_argument("--recibo", default="", help="recalcula desde un recibo.json: cero red, cero git")
    p.add_argument("--limite", type=int, default=200, help="tope de PRs a enumerar")
    p.add_argument(
        "--exacto", action="store_true",
        help=f"pide por /pulls/N/files los PRs cortados en {TOPE_FILES} rutas (una llamada por PR)",
    )
    p.add_argument(
        "--compare", action="store_true",
        help="mide cada PR contra la base común con /compare/{base}...{cabeza}: "
             "una llamada por PR y la misma base que la historia",
    )
    p.add_argument(
        "--jobs", type=int, default=0,
        help=f"hilos de la vía --compare (0 = auto, acotado a {HILOS_COMPARE}; 1 = serie)",
    )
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
        if args.compare:
            base = rama_por_defecto(args.repo)
            soportes, sin_medir = soportes_compare(args.repo, base, prs, args.jobs)
            r = plan(
                args.repo, soportes, sin_medir,
                vista=VISTA_COMPARE, base=base, base_sha=sha_de_base(args.repo, base),
            )
        else:
            r = plan(args.repo, *soportes_de(prs, args.repo, args.exacto), vista=VISTA_API)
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
