#!/usr/bin/env python3
"""Compuerta de salida: mide un texto destinado a un hilo ajeno antes de publicarlo.

No juzga si la medición es buena. Juzga si el mensaje **se puede leer**: que hable del
repositorio del otro y no de este, que el markdown no llegue pegado, que la analogía
exista en el árbol del destinatario y que la primera capa quepa en una pantalla.

Cinco clases, un veredicto. ``RC 0`` publica, ``RC 1`` no publica y nombra la clase,
``RC 2`` no midió (falta el árbol del destinatario para el control de analogía): un
``NO_MEDIDO`` nunca degrada a 0.

Con ``--recibo`` se añade una sexta clase, ``FUERA_PROCEDENCIA`` (``RC 5``): cada cifra
del borrador tiene que salir del recibo por **recálculo desde sus datos crudos**, no por
pertenencia a una lista de agregados. Es la clase que habría bloqueado el comentario de
``gh-stack#395`` que citaba ``76.4 %`` de locks de Terraform con un recibo que no los
contiene.

Uso:
    python scripts/gate_salida_externa.py --archivo borrador.md --repo owner/nombre
    python scripts/gate_salida_externa.py --archivo borrador.md --recibo evidencia/x.json
    python scripts/gate_salida_externa.py --archivo borrador.md --json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterable

# Lista canónica. El README apunta aquí: una sola fuente, y la fuente es código.
VOCABULARIO: tuple[str, ...] = (
    # vocabulario del corpus
    "cota superior",
    "cota inferior",
    "falsador",
    "falsacion",
    "falsación",
    "particion",
    "partición",
    "conmutacion",
    "conmutación",
    "commutative",
    "reticulo",
    "retículo",
    "anticadena",
    "antichain",
    "lattice",
    "recibo",
    "receipt",
    "blob identico",
    "blob idéntico",
    "upper bound",
    "lower bound",
    "falsifier",
    "rebase oracle",
    "dominancia",
    # nuestros instrumentos, por nombre
    "merge-lattice",
    "governor",
    "platino",
    "protocol-core",
    "frontera-runner",
    "git-complement-audit",
    "exact-lattice-quantiles",
    "odb",
    # andamios que no viajan
    "uvx",
    "sha256",
    "md5",
    "pip install",
    "zenodo",
    "doi",
)

# Una analogía sólo vale si el árbol del destinatario la sostiene. Aquí se declara qué
# sufijo tendría que existir para que la frase no sea un error factual.
ANALOGIAS: dict[str, tuple[str, ...]] = {
    "terraform": (".tf",),
    "state lock": (".tf",),
    "opentofu": (".tf",),
    "terragrunt": (".hcl",),
    "kubernetes": (".yaml", ".yml"),
    "docker": ("Dockerfile", "docker-compose"),
}

MAX_LINEA = 400
MAX_PRIMER_PARRAFO = 70
MAX_TOTAL = 200
MAX_LINEAS_AJENAS = 0

RC_OK = 0
RC_BLOQUEADO = 1
RC_NO_MEDIDO = 2
RC_PROCEDENCIA = 5
RC_ARGUMENTOS = 20


def _palabras(texto: str) -> int:
    return len(texto.split())


def vocabulario(texto: str) -> list[str]:
    """Términos internos que no viajan. Compara sin distinguir mayúsculas."""
    bajo = texto.lower()
    hallados = []
    for termino in VOCABULARIO:
        patron = r"(?<![a-z0-9])" + re.escape(termino.lower()) + r"(?![a-z0-9])"
        if re.search(patron, bajo):
            hallados.append(termino)
    return hallados


def formato(texto: str) -> list[str]:
    """Markdown que llega roto a la otra pantalla. Cinco defectos medibles."""
    defectos: list[str] = []
    if "\\n" in texto:
        defectos.append("barra-n literal en el cuerpo: los saltos no se materializaron")
    if "\t" in texto:
        defectos.append("tabulador")
    largas = [n for n, linea in enumerate(texto.splitlines(), 1) if len(linea) > MAX_LINEA]
    if largas:
        defectos.append(f"líneas de más de {MAX_LINEA} caracteres: {largas[:3]}")
    # Pegadura: el cierre de una cifra tocando la siguiente (`(%)76.4`), que es cómo se
    # ve una tabla cuyas celdas se concatenaron.
    for patron, nombre in (
        (r"\)\d", "cierre de paréntesis pegado a un dígito"),
        (r"%\d", "signo de porcentaje pegado a un dígito"),
    ):
        pegado = re.search(patron, texto)
        if pegado:
            defectos.append(f"{nombre}: …{texto[max(0, pegado.start() - 12):pegado.end() + 8]}…")
    # Tabla: toda fila empieza y acaba en barra, y hay línea de separación.
    lineas = texto.splitlines()
    filas = [n for n, linea in enumerate(lineas) if linea.count("|") >= 2]
    if filas:
        sin_borde = [n + 1 for n in filas if not lineas[n].strip().startswith("|")]
        if sin_borde:
            defectos.append(f"filas de tabla sin barra inicial: líneas {sin_borde[:3]}")
        bloque = [lineas[n].strip() for n in filas]
        if not any(re.fullmatch(r"\|[\s:|-]+\|", fila) for fila in bloque):
            defectos.append("tabla sin línea de separación: tal vez llegó como una sola línea")
    return defectos


def sujeto(texto: str) -> list[str]:
    """La primera capa tiene que hablar de su repositorio, no de este."""
    parrafos = [p.strip() for p in re.split(r"\n\s*\n", texto.strip()) if p.strip()]
    if not parrafos:
        return ["texto vacío"]
    # La apertura es titular + primer párrafo de datos: lo que se ve sin desplazar.
    apertura = " ".join(parrafos[:2])
    defectos: list[str] = []
    if not re.search(r"\d", apertura):
        defectos.append("las dos primeras líneas no traen ninguna cifra del destinatario")
    if not re.search(r"`[^`]+`", apertura):
        defectos.append("las dos primeras líneas no nombran nada entrecomillado del destinatario")
    if vocabulario(parrafos[0]):
        defectos.append("la primera capa usa vocabulario interno")
    return defectos


def longitud(texto: str) -> list[str]:
    parrafos = [p.strip() for p in re.split(r"\n\s*\n", texto.strip()) if p.strip()]
    defectos: list[str] = []
    if parrafos and _palabras(parrafos[0]) > MAX_PRIMER_PARRAFO:
        defectos.append(
            f"primer párrafo de {_palabras(parrafos[0])} palabras (máximo {MAX_PRIMER_PARRAFO})"
        )
    if _palabras(texto) > MAX_TOTAL:
        defectos.append(f"{_palabras(texto)} palabras en total (máximo {MAX_TOTAL})")
    return defectos


def arbol(repo: str) -> list[str] | None:
    """Rutas del árbol del destinatario. ``None`` cuando no se pudo medir."""
    try:
        salida = subprocess.run(
            ["gh", "api", f"repos/{repo}/git/trees/HEAD?recursive=1", "--jq", ".tree[].path"],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if salida.returncode != 0:
        return None
    return [linea for linea in salida.stdout.splitlines() if linea]


NEGADORES = ("no ", "not ", "none", "nunca", "ni ", "isn't", "is not", "has no", "sin ")


# ─── Procedencia: la cifra sale del recibo o no se publica ────────────────────
#
# Un identificador no es una medición. ``#395``, ``pr-82``, ``v1.5.8``,
# ``python3.11`` y una fecha ISO se quedan fuera del recuento; el resto de literales
# numéricos del borrador tiene que aparecer en el recibo **recalculado**, no en una
# lista de agregados copiados. La diferencia importa: copiar agregados deja pasar una
# cifra que el recibo ya no sostiene; recalcular desde ``soportes``/``chocan`` la ve.
IDENTIFICADOR = re.compile(
    r"\d{4}-\d{2}-\d{2}"                       # una fecha ISO es un identificador, no una cifra
    r"|(?<![\w.#/-])(?P<cifra>\d{1,3}(?:,\d{3})+|\d+)(?:\.(?P<decimal>\d+))?(?![\w.])"
)


def literales(texto: str) -> list[tuple[int, str, float]]:
    """Cifras del borrador como ``(línea, token, valor)``. Una fecha no es una cifra."""
    hallados: list[tuple[int, str, float]] = []
    for numero, linea in enumerate(texto.splitlines(), start=1):
        for coincidencia in IDENTIFICADOR.finditer(linea):
            entero = coincidencia.group("cifra")
            if entero is None:
                continue
            decimal = coincidencia.group("decimal")
            valor = float(entero.replace(",", "") + (f".{decimal}" if decimal else ""))
            hallados.append((numero, coincidencia.group(0), valor))
    return hallados


def _anotar(valor: object, destino: set[int]) -> None:
    if isinstance(valor, bool):
        return
    if isinstance(valor, int):
        destino.add(valor)
    elif isinstance(valor, float):
        destino.add(int(valor))
        destino.add(int(round(valor)))


def _recorrer(nodo: object, destino: set[int]) -> None:
    """Escalares y longitudes. Las longitudes de cadenas **no** entran: `len("pr-651")`
    metía `0..19` contiguo en el cierre y lo convertía en un sello de goma."""
    if isinstance(nodo, dict):
        for valor in nodo.values():
            _recorrer(valor, destino)
        destino.add(len(nodo))
    elif isinstance(nodo, list):
        for valor in nodo:
            _recorrer(valor, destino)
        destino.add(len(nodo))
    else:
        _anotar(nodo, destino)


def _conteos_de_campo(registros: list, destino: set[int]) -> None:
    """Cuántas ramas comparten un archivo, cuántas chocan en él, cuántas sólo en él.

    Sale de los datos crudos del recibo, así que el ``33`` del mensaje de Atlantis y el
    ``9`` de «ese archivo es el único bloqueo» se recalculan en vez de creerse.
    """
    if not registros or not all(isinstance(fila, dict) for fila in registros):
        return
    campos: set[str] = set()
    for fila in registros:
        campos.update(fila.keys())
    for campo in campos:
        escalares: dict[object, int] = {}
        presentes: set[str] = set()
        for fila in registros:
            valor = fila.get(campo)
            if isinstance(valor, list):
                presentes.update(str(x) for x in valor)
            elif not isinstance(valor, dict):
                escalares[valor] = escalares.get(valor, 0) + 1
        for cuenta in escalares.values():
            destino.add(cuenta)
        for elemento in presentes:
            destino.add(
                sum(1 for fila in registros
                    if isinstance(fila.get(campo), list) and elemento in fila[campo])
            )
            destino.add(sum(1 for fila in registros if fila.get(campo) == [elemento]))


def _conteos_en_diccionario(diccionario: dict, destino: set[int]) -> None:
    """Cuántos soportes incluyen una misma ruta (``soportes`` es ``ruta -> [archivos]``)."""
    if not diccionario or not all(isinstance(v, list) for v in diccionario.values()):
        return
    elementos: set[str] = set()
    for lista in diccionario.values():
        elementos.update(str(x) for x in lista)
    for elemento in elementos:
        destino.add(sum(1 for lista in diccionario.values() if elemento in lista))


def _porcentajes(nodo: object, destino: set[int]) -> None:
    """Proporciones de un reparto ya medido: cada parte sobre la suma de sus partes.

    ``BLOQUEADO_POR_TRONCO`` 95 sobre un reparto que suma 209 da el ``45 %`` de la
    apertura. No se cruzan cifras de diccionarios distintos: eso llenaría el cierre de
    enteros del 0 al 100 y cualquier porcentaje pasaría.
    """
    if isinstance(nodo, dict):
        valores = [v for v in nodo.values() if isinstance(v, int) and not isinstance(v, bool)]
        if valores and len(valores) == len(nodo):
            total = sum(valores)
            if total:
                for valor in valores:
                    destino.add(int(100 * valor / total))
                    destino.add(int(round(100 * valor / total)))
        for valor in nodo.values():
            _porcentajes(valor, destino)
    elif isinstance(nodo, list):
        for valor in nodo:
            _porcentajes(valor, destino)


def cierre(recibo: dict) -> set[int]:
    """Cifras que el recibo sostiene, recalculadas desde sus datos crudos."""
    valores: set[int] = set()
    _recorrer(recibo, valores)
    _porcentajes(recibo, valores)

    def _colecciones(nodo: object) -> None:
        if isinstance(nodo, dict):
            _conteos_en_diccionario(nodo, valores)
            for valor in nodo.values():
                _colecciones(valor)
        elif isinstance(nodo, list):
            _conteos_de_campo(nodo, valores)
            for valor in nodo:
                _colecciones(valor)

    _colecciones(recibo)
    return valores


def cargar_recibo(ruta: str) -> dict:
    with open(ruta, encoding="utf-8") as mano:
        return json.load(mano)


def procedencia(texto: str, recibo: dict) -> list[str]:
    """Defectos por cifra que el recibo no sostiene. Vacío si todas salen de él."""
    respaldadas = cierre(recibo)
    defectos = []
    for linea, token, valor in literales(texto):
        if int(valor) in respaldadas or int(round(valor)) in respaldadas:
            continue
        defectos.append(
            f"línea {linea}: «{token}» no sale del recibo "
            f"(sus {len(respaldadas)} cifras recalculables no lo contienen)"
        )
    return defectos



def analogias(texto: str, repo: str | None, rutas: list[str] | None = None) -> tuple[list[str], bool]:
    """Analogías afirmadas y si el árbol del destinatario las sostiene.

    Una analogía **negada** no cuenta: decir «esto no va de Terraform en este repo» es
    precisamente lo que evita el error. Devuelve ``(defectos, medido)``; sin ``repo`` ni
    ``rutas``, o sin red, ``medido`` es ``False`` y el veredicto no puede ser 0.
    """
    usadas = []
    for linea in texto.lower().splitlines():
        for clave in ANALOGIAS:
            pos = linea.find(clave)
            while pos != -1:
                # La negación sólo perdona si precede a lo que niega: «none of this is
                # about Terraform» no afirma nada; «Terraform ... are not in the tree» sí.
                if not any(neg in linea[:pos] for neg in NEGADORES):
                    usadas.append(clave)
                    break
                pos = linea.find(clave, pos + 1)
    usadas = sorted(set(usadas))
    if not usadas:
        return [], True
    if rutas is None:
        if repo is None:
            return [f"analogía con {', '.join(usadas)} sin repositorio que la sostenga"], False
        rutas = arbol(repo)
    if rutas is None:
        return [f"no se pudo leer el árbol de {repo} para validar {', '.join(usadas)}"], False
    defectos = []
    for clave in usadas:
        sufijos = ANALOGIAS[clave]
        if not any(ruta.endswith(sufijos) for ruta in rutas):
            defectos.append(
                f"habla de {clave} y {repo} no tiene ninguna ruta {sufijos[0]}: "
                "la analogía no aplica a este repositorio"
            )
    return defectos, True


def medir(
    texto: str, repo: str | None = None, rutas: list[str] | None = None, recibo: dict | None = None
) -> dict[str, object]:
    """Las cinco clases —seis con recibo—, con su veredicto y el RC que le toca."""
    analogia, medido = analogias(texto, repo, rutas)
    clases = {
        "FUERA_FORMATO": formato(texto),
        "FUERA_VOCABULARIO": [f"término interno: {t}" for t in vocabulario(texto)],
        "FUERA_SUJETO": sujeto(texto),
        "FUERA_ANALOGIA": analogia,
        "FUERA_LONGITUD": longitud(texto),
    }
    if recibo is not None:
        clases["FUERA_PROCEDENCIA"] = procedencia(texto, recibo)
    # Una analogía que no se pudo medir no es un defecto: es un NO_MEDIDO, y no se
    # convierte en RC 1. Sólo un defecto medido bloquea.
    no_medido = [] if medido else clases.pop("FUERA_ANALOGIA")
    bloqueantes = {clase: fallos for clase, fallos in clases.items() if fallos}
    if bloqueantes:
        # Una cifra sin respaldo tiene su propio código: no es forma, es procedencia.
        rc = RC_PROCEDENCIA if "FUERA_PROCEDENCIA" in bloqueantes else 1
    elif not medido:
        rc = 2
    else:
        rc = 0
    return {
        "rc": rc,
        "repo": repo,
        "palabras": _palabras(texto),
        "clases": clases,
        "bloqueantes": sorted(bloqueantes),
        "no_medido": no_medido,
        "analogia_medida": medido,
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compuerta de salida hacia un hilo ajeno.")
    parser.add_argument("--archivo", help="borrador a medir; sin él, lee stdin")
    parser.add_argument("--repo", help="destinatario owner/nombre, para el control de analogía")
    parser.add_argument("--recibo", help="recibo que debe sostener cada cifra del borrador")
    parser.add_argument("--json", action="store_true", help="veredicto crudo")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.archivo:
        with open(args.archivo, encoding="utf-8") as mano:
            texto = mano.read()
    else:
        texto = sys.stdin.read()

    recibo = None
    if args.recibo:
        try:
            recibo = cargar_recibo(args.recibo)
        except (OSError, json.JSONDecodeError) as fallo:
            print(f"RECIBO_ILEGIBLE: {args.recibo}: {fallo}")
            return RC_ARGUMENTOS
    veredicto = medir(texto, args.repo, recibo=recibo)
    if args.json:
        print(json.dumps(veredicto, ensure_ascii=False, indent=2))
    else:
        print(f"palabras={veredicto['palabras']} repo={veredicto['repo']}")
        if veredicto["bloqueantes"]:
            for clase in veredicto["bloqueantes"]:
                print(f"{clase}:")
                for fallo in veredicto["clases"][clase]:  # type: ignore[index]
                    print(f"  - {fallo}")
        elif veredicto["rc"] == 2:
            print("NO_MEDIDO: sin árbol del destinatario no se puede validar la analogía")
        else:
            contra = " · recibo aplicado" if recibo is not None else ""
            print(f"PUBLICABLE: {len(veredicto['clases'])} clases en verde{contra}")
    return int(veredicto["rc"])  # type: ignore[arg-type]


if __name__ == "__main__":
    raise SystemExit(main())
