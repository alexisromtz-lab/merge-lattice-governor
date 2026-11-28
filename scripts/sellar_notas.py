"""Sella las notas de un release con lo que el árbol etiquetado puede probar.

Una página de Releases que no dice el hash del artefacto ni el comando exacto
de instalación envejece respecto al `README.md`, que sí los cita. Este script
no adivina ninguno de los dos: la versión sale del paquete, el nombre del
artefacto de `dist/`, y la URL de la etiqueta que se está publicando.

Uso:
    python scripts/sellar_notas.py v0.10.0 [--previo NOTAS.md] [--dist dist]

Imprime por stdout las notas completas (las previas, si se pasan, más el
bloque). Si las previas ya traen el sello, se devuelven intactas: correr el
flujo dos veces sobre la misma etiqueta no duplica nada.

RC 0 notas emitidas · RC 1 la etiqueta no cuadra con el artefacto · RC 2 uso.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from merge_lattice_governor import __version__  # noqa: E402

REPO_DEFECTO = "alexisromtz-lab/merge-lattice-governor"
MARCA = "<!-- sello-artefacto -->"


def wheel_esperado(version: str) -> str:
    return f"merge_lattice_governor-{version}-py3-none-any.whl"


def url_de_etiqueta(repo: str, etiqueta: str) -> str:
    return f"https://github.com/{repo}/releases/download/{etiqueta}"


def sha256(ruta: pathlib.Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for trozo in iter(lambda: f.read(1 << 16), b""):
            h.update(trozo)
    return h.hexdigest()


def bloque(version: str, wheel: str, hash_: str, url_base: str) -> str:
    return (
        f"\n{MARCA}\n"
        "## Artefacto de esta etiqueta\n\n"
        "```\n"
        f"{hash_}  {wheel}\n"
        "```\n\n"
        "Instalación sin cuenta, desde este mismo release —el hash se recalcula "
        "del wheel que construyó el flujo, no se copia:\n\n"
        "```bash\n"
        f"$ uvx --from {url_base}/{wheel} merge-lattice-governor --version\n"
        f"$ pip install {url_base}/{wheel}\n"
        "```\n\n"
        "Requiere Python 3.11 o posterior. Cero dependencias.\n"
    )


def notas(etiqueta: str, dist: pathlib.Path, previo: str, repo: str) -> tuple[int, str]:
    """(RC, notas completas). RC 1 cuando el artefacto no es el de la etiqueta."""
    if etiqueta != f"v{__version__}":
        return 1, f"la etiqueta {etiqueta} no es v{__version__}"
    wheels = sorted(dist.glob("*.whl"))
    if len(wheels) != 1:
        return 1, f"esperaba un wheel en {dist}, encontré {len(wheels)}"
    wheel = wheels[0]
    if wheel.name != wheel_esperado(__version__):
        return 1, f"el artefacto {wheel.name} no es {wheel_esperado(__version__)}"
    digest = sha256(wheel)
    if MARCA in previo:
        # Un sello que ya no cuadra con el artefacto construido es un defecto,
        # no un empate: correr dos veces la misma etiqueta no debe duplicar
        # nada, y reconstruir la etiqueta no debe dejar un hash viejo escrito.
        if digest in previo and wheel.name in previo:
            return 0, previo
        return 1, "el sello previo no cuadra con el artefacto construido"
    sello = bloque(__version__, wheel.name, digest, url_de_etiqueta(repo, etiqueta))
    return 0, previo.rstrip("\n") + "\n" + sello


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("etiqueta")
    p.add_argument("--previo", type=pathlib.Path, default=None)
    p.add_argument("--dist", type=pathlib.Path, default=RAIZ / "dist")
    p.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", REPO_DEFECTO))
    args = p.parse_args(argv)

    previo = args.previo.read_text(encoding="utf-8") if args.previo else ""
    rc, texto = notas(args.etiqueta, args.dist, previo, args.repo)
    salida = sys.stdout if rc == 0 else sys.stderr
    salida.write(texto if texto.endswith("\n") else texto + "\n")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
