"""La etiqueta y el manifiesto tienen que ser el mismo objeto.

Publicar es un acto público irreversible —un número de versión en PyPI no se
recicla—, así que la guarda no vive dentro del YAML como una expresión que
nadie ejecuta: vive aquí, se corre **antes** de construir, y un test la
ejercita en los dos sentidos (RC 0 cuando cuadra, RC 1 cuando no).

El nombre que cuadra no basta. Medido el 28-Nov-2026 sobre las etiquetas vivas
de este repositorio: ``v0.2.2``, ``v0.4.1``, ``v0.5.0``, ``v0.5.1`` y ``v0.5.2``
son ligeras —``cat-file -t`` devuelve ``commit``— y esta guarda las dejaba
pasar porque sólo comparaba texto contra ``__version__``. Una ligera no tiene
fecha ni autor propios: el corte se publica sin el acto que dice cuándo se
hizo, y un puntero flotante no puede llevar esa fecha porque al moverse miente.

RC 0 · la etiqueta es ``v<__version__>`` y es un objeto ``tag`` (anotada)
RC 1 · no cuadra el nombre, o cuadra y el objeto es ligero: no se publica nada
RC 2 · no hay etiqueta que verificar, o no hay árbol git que la mida
       (NO_MEDIDO, fail-closed): una corrida sin tag nunca publica
"""

from __future__ import annotations

import argparse
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from merge_lattice_governor import __version__  # noqa: E402

RAIZ = pathlib.Path(__file__).resolve().parent.parent


def tipo_de_etiqueta(raiz: pathlib.Path, etiqueta: str) -> str | None:
    """El tipo del objeto que la ref nombra: ``tag``, ``commit`` o ``None``.

    ``None`` es NO_MEDIDO —sin árbol git, sin la ref, o sin binario—, nunca un
    cero: no haber podido mirar no es haber visto una anotada.
    """
    try:
        r = subprocess.run(
            ["git", "-C", str(raiz), "cat-file", "-t", f"refs/tags/{etiqueta}"],
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if r.returncode != 0:
        return None
    return r.stdout.strip() or None


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="verificar-etiqueta", description=__doc__.splitlines()[0])
    p.add_argument("etiqueta", nargs="?", default=os.environ.get("GITHUB_REF_NAME", ""))
    p.add_argument(
        "--raiz",
        type=pathlib.Path,
        default=RAIZ,
        help="árbol git donde se resuelve el objeto de la etiqueta (por defecto, este repositorio)",
    )
    a = p.parse_args(argv)

    if not a.etiqueta:
        print("RC 2 · sin etiqueta: nada que verificar, nada que publicar")
        return 2

    esperada = f"v{__version__}"
    if a.etiqueta != esperada:
        print(f"RC 1 · la etiqueta {a.etiqueta!r} no es {esperada!r}: no se publica")
        return 1

    tipo = tipo_de_etiqueta(a.raiz, a.etiqueta)
    if tipo is None:
        print(
            f"RC 2 · NO_MEDIDO · sin objeto para refs/tags/{a.etiqueta} en {a.raiz}: "
            "no se publica lo que no se puede medir"
        )
        return 2
    if tipo != "tag":
        print(
            f"RC 1 · {a.etiqueta} es {tipo!r}, no 'tag': una versión exacta se publica "
            "anotada, que es lo único que guarda la fecha y el autor del corte"
        )
        return 1

    print(f"RC 0 · etiqueta {a.etiqueta} == __version__ {__version__} y es un objeto tag")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
