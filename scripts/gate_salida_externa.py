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
pertenencia a una lista de agregados, y cada cifra respaldada viaja con el **locus** que la
sostiene (``--mapa``). Es la clase que habría bloqueado el comentario de ``gh-stack#395``
que citaba ``76.4 %`` de locks de Terraform con un recibo que no los contiene.

Sin recibo, un borrador con cifras no está en verde: es ``NO_MEDIDO`` (``RC 2``). El verde
sin procedencia era el falso verde en la dirección peligrosa — nadie había mirado el número.

Uso:
    python scripts/gate_salida_externa.py --archivo borrador.md --repo owner/nombre
    python scripts/gate_salida_externa.py --archivo borrador.md --recibo evidencia/x.json
    python scripts/gate_salida_externa.py --archivo borrador.md --recibo evidencia/x.json --mapa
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
RC_ATRIBUCION = 6
RC_ARGUMENTOS = 20

# El perfil es todo lo que cambia entre un comentario de GitHub y un informe cualquiera:
# cómo se reconoce un identificador y qué se le exige a la apertura. El núcleo —el mapa
# cifra -> locus, el sintagma, la unicidad— no depende de él, y por eso se puede cambiar
# de perfil sin tocar una regla de medición.
PERFIL_GITHUB = "github"
PERFIL_INFORME = "informe"
PERFILES = (PERFIL_GITHUB, PERFIL_INFORME)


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


def _nombres_del_recibo(recibo: dict) -> set[str]:
    """Palabras con las que el recibo nombra su sujeto: claves raíz y valores de texto."""
    nombres: set[str] = set()
    for clave, valor in recibo.items():
        for bruto in (clave, valor if isinstance(valor, str) else ""):
            nombres.update(
                t for t in re.split(r"[^0-9a-z]+", str(bruto).lower()) if len(t) > 3
            )
    return nombres


def sujeto(
    texto: str, recibo: dict | None = None, perfil: str = PERFIL_GITHUB
) -> list[str]:
    """La primera capa tiene que hablar de su repositorio, no de este.

    En ``github`` el sujeto se nombra entre acentos graves, que es la sintaxis del hilo.
    Un informe no tiene esa sintaxis: su sujeto es el que el recibo describe, así que se
    mide contra las palabras de sus claves raíz. Sin recibo no hay sujeto que exigir, y
    esa ausencia ya la cobra ``FUERA_PROCEDENCIA`` cuando el borrador trae cifras.
    """
    parrafos = [p.strip() for p in re.split(r"\n\s*\n", texto.strip()) if p.strip()]
    if not parrafos:
        return ["texto vacío"]
    # La apertura es titular + primer párrafo de datos: lo que se ve sin desplazar.
    apertura = " ".join(parrafos[:2])
    defectos: list[str] = []
    if not re.search(r"\d", apertura):
        defectos.append("las dos primeras líneas no traen ninguna cifra del destinatario")
    if perfil == PERFIL_INFORME:
        nombres = _nombres_del_recibo(recibo or {})
        if nombres and not any(
            re.search(rf"(?<![0-9a-z]){re.escape(nombre)}", apertura.lower())
            for nombre in nombres
        ):
            defectos.append("las dos primeras líneas no nombran el sujeto que el recibo describe")
    elif not re.search(r"`[^`]+`", apertura):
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
#
# El cierre no es un conjunto de números: es un **mapa** ``valor -> [locus]``. Un conjunto
# dice «esta cifra existe en algún sitio del recibo»; el mapa dice **dónde**, y eso es lo
# que convierte un veredicto en una evidencia que se puede citar:
#
#   valor:<ruta>                     el escalar del recibo en esa ruta
#   len:<ruta>                       la longitud de esa lista o de ese diccionario
#   cuenta:<ruta>[*].<campo>=<valor> cuántos registros traen ese campo con ese valor
#   incluye:<ruta>[*].<campo>~<x>    cuántos registros incluyen ``x`` en ese campo de lista
#   unico:<ruta>[*].<campo>=<x>      cuántos lo traen como único elemento
#   dentro:<ruta>.<x>                cuántas listas de ese diccionario incluyen ``x``
#   porcentaje:<ruta>.<campo>        esa parte sobre la suma de su diccionario
#
# Cada valor guarda hasta ``MAX_LOCI`` locus y **cuenta** el resto (``…+N loci``): un locus
# prueba que la cifra existe, no que sea la única. El tope es una decisión, no un olvido.
MAX_LOCI = 8

# La rama ISO va primero y consume la fecha entera: si no, el extractor de rangos leería
# ``2026-11`` como un intervalo y exigiría el año 2026 en cualquier recibo.
# El cierre de cifra no puede ser un punto cualquiera: ``76.4`` es un decimal y su entero no
# es una cifra. Pero un punto que **cierra frase** sí — ``4 of the 6.`` —, y excluirlo dejaba
# invisible la cifra más común de un borrador, la que termina la oración.
_NUMERO = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
_FIN_CIFRA = r"(?!\w|\.\d)"
IDENTIFICADOR = re.compile(
    r"\d{4}-\d{2}-\d{2}"                                        # fecha ISO: identificador
    rf"|(?<![\w.,/#-])(?P<izq>{_NUMERO})\s*-\s*(?P<der>{_NUMERO}){_FIN_CIFRA}"
    rf"|(?<![\w.#/-])(?P<cifra>{_NUMERO}){_FIN_CIFRA}"
)

# Un periodo (``2026-Q3``) es el identificador del informe, no una cifra suya: el año no
# lo sostiene el recibo y pedirlo sería un falso rojo. Se consume entero, como la fecha.
_PERIODO = r"\d{4}-Q[1-4]|Q[1-4][/-]\d{4}|[Ff][Yy]\d{4}"
IDENTIFICADOR_INFORME = re.compile(_PERIODO + "|" + IDENTIFICADOR.pattern)


def _identificador(perfil: str) -> re.Pattern[str]:
    return IDENTIFICADOR_INFORME if perfil == PERFIL_INFORME else IDENTIFICADOR


def _valor(token: str) -> float:
    return float(token.replace(",", ""))


def _apariciones(
    texto: str, perfil: str = PERFIL_GITHUB
) -> list[tuple[int, str, float, int, int, str]]:
    """Cifras con su sitio: ``(línea, token, valor, inicio, fin, línea_cruda)``.

    El sitio es lo que permite leer el **sintagma**: dos cifras de la misma línea pueden
    pertenecer a cláusulas distintas, y una cifra cierta pegada a la etiqueta de otra fila
    es exactamente el error que un conjunto de números no puede ver.
    """
    hallados: list[tuple[int, str, float, int, int, str]] = []
    patron = _identificador(perfil)
    for numero, linea in enumerate(texto.splitlines(), start=1):
        for coincidencia in patron.finditer(linea):
            izquierda = coincidencia.group("izq")
            if izquierda is not None:
                derecha = coincidencia.group("der")
                for extremo, nombre in ((izquierda, "inferior"), (derecha, "superior")):
                    token = (
                        extremo
                        if izquierda == derecha
                        else f"{extremo} (extremo {nombre} de {izquierda}-{derecha})"
                    )
                    hallados.append(
                        (numero, token, _valor(extremo),
                         coincidencia.start(), coincidencia.end(), linea)
                    )
                continue
            cifra = coincidencia.group("cifra")
            if cifra is None:
                continue
            hallados.append(
                (numero, cifra, _valor(cifra), coincidencia.start(), coincidencia.end(), linea)
            )
    return hallados


def literales(texto: str, perfil: str = PERFIL_GITHUB) -> list[tuple[int, str, float]]:
    """Cifras del borrador como ``(línea, token, valor)``. Una fecha no es una cifra.

    Un rango ``95-100`` aporta **los dos extremos**: validar sólo el primero deja pasar el
    techo inventado, que es la mitad falsa de un rango. El separador de rango es el guion
    ASCII; la raya de puntuación (—) no lo es, porque en un párrafo separa frases.
    """
    return [
        (numero, token, valor) for numero, token, valor, _, _, _ in _apariciones(texto, perfil)
    ]


_CLAVE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _ruta(padre: str, clave: object) -> str:
    """Ruta legible hasta el nodo: ``particion.AL_DIA``, ``soportes[pr-651]``."""
    tramo = str(clave)
    if _CLAVE.fullmatch(tramo):
        return f"{padre}.{tramo}" if padre else tramo
    return f"{padre}[{tramo}]" if padre else f"[{tramo}]"


def _incluir(valor: int, mapa: dict[int, dict[str, int]], locus: str) -> None:
    """Anota que ``locus`` produce ``valor``, y cuántas veces lo produce.

    El índice de una lista es anónimo y se escribe ``[*]``: doscientas rutas
    ``prescripcion[55].atras`` no son doscientos locus, son uno con doscientos registros.
    La clave de un diccionario sí es un nombre (``soportes[pr-651]``) y se conserva.
    """
    loci = mapa.setdefault(valor, {})
    loci[locus] = loci.get(locus, 0) + 1


def _anotar(valor: object, mapa: dict[int, dict[str, int]], locus: str) -> None:
    if isinstance(valor, bool):
        return
    if isinstance(valor, int):
        _incluir(valor, mapa, locus)
    elif isinstance(valor, float):
        truncado, redondeado = int(valor), int(round(valor))
        _incluir(truncado, mapa, locus)
        if redondeado != truncado:
            _incluir(redondeado, mapa, f"{locus}(redondeo)")


def _recorrer(nodo: object, mapa: dict[int, dict[str, int]], ruta: str = "") -> None:
    """Escalares y longitudes, con su ruta. Las longitudes de cadenas **no** entran:
    `len("pr-651")` metía `0..19` contiguo en el cierre y lo convertía en un sello de goma."""
    if isinstance(nodo, dict):
        for clave, valor in nodo.items():
            _recorrer(valor, mapa, _ruta(ruta, clave))
        _anotar(len(nodo), mapa, f"len:{ruta or 'recibo'}")
    elif isinstance(nodo, list):
        for valor in nodo:
            _recorrer(valor, mapa, f"{ruta}[*]")
        _anotar(len(nodo), mapa, f"len:{ruta or 'recibo'}")
    else:
        _anotar(nodo, mapa, f"valor:{ruta or 'recibo'}")


def _conteos_de_campo(registros: list, mapa: dict[int, dict[str, int]], ruta: str) -> None:
    """Cuántas ramas comparten un archivo, cuántas chocan en él, cuántas sólo en él.

    Sale de los datos crudos del recibo, así que el ``33`` del mensaje de Atlantis y el
    ``9`` de «ese archivo es el único bloqueo» se recalculan en vez de creerse.
    """
    if not registros or not all(isinstance(fila, dict) for fila in registros):
        return
    campos: set[str] = set()
    for fila in registros:
        campos.update(fila.keys())
    for campo in sorted(campos):
        escalares: dict[object, int] = {}
        presentes: set[str] = set()
        for fila in registros:
            valor = fila.get(campo)
            if isinstance(valor, list):
                presentes.update(str(x) for x in valor)
            elif not isinstance(valor, dict):
                escalares[valor] = escalares.get(valor, 0) + 1
        for valor, cuenta in escalares.items():
            _anotar(cuenta, mapa, f"cuenta:{ruta}[*].{campo}={valor}")
        for elemento in sorted(presentes):
            _anotar(
                sum(1 for fila in registros
                    if isinstance(fila.get(campo), list) and elemento in fila[campo]),
                mapa,
                f"incluye:{ruta}[*].{campo}~{elemento}",
            )
            _anotar(
                sum(1 for fila in registros if fila.get(campo) == [elemento]),
                mapa,
                f"unico:{ruta}[*].{campo}={elemento}",
            )


def _conteos_en_diccionario(
    diccionario: dict, mapa: dict[int, dict[str, int]], ruta: str
) -> None:
    """Cuántos soportes incluyen una misma ruta (``soportes`` es ``ruta -> [archivos]``)."""
    if not diccionario or not all(isinstance(v, list) for v in diccionario.values()):
        return
    elementos: set[str] = set()
    for lista in diccionario.values():
        elementos.update(str(x) for x in lista)
    for elemento in sorted(elementos):
        _anotar(
            sum(1 for lista in diccionario.values() if elemento in lista),
            mapa,
            f"dentro:{ruta or 'recibo'}.{elemento}",
        )


def _porcentajes(nodo: object, mapa: dict[int, dict[str, int]], ruta: str = "") -> None:
    """Proporciones de un reparto ya medido: cada parte sobre la suma de sus partes.

    ``BLOQUEADO_POR_TRONCO`` 95 sobre un reparto que suma 209 da el ``45 %`` de la
    apertura. No se cruzan cifras de diccionarios distintos: eso llenaría el cierre de
    enteros del 0 al 100 y cualquier porcentaje pasaría.
    """
    if isinstance(nodo, dict):
        valores = {
            clave: valor
            for clave, valor in nodo.items()
            if isinstance(valor, int) and not isinstance(valor, bool)
        }
        if valores and len(valores) == len(nodo):
            total = sum(valores.values())
            if total:
                for clave, valor in valores.items():
                    truncado = int(100 * valor / total)
                    redondeado = int(round(100 * valor / total))
                    _incluir(truncado, mapa, f"porcentaje:{ruta or 'recibo'}.{clave}")
                    if redondeado != truncado:
                        _incluir(
                            redondeado, mapa, f"porcentaje_redondeado:{ruta or 'recibo'}.{clave}"
                        )
        for clave, valor in nodo.items():
            _porcentajes(valor, mapa, _ruta(ruta, clave))
    elif isinstance(nodo, list):
        for valor in nodo:
            _porcentajes(valor, mapa, f"{ruta}[*]")


def _prioridad(locus: str) -> tuple[int, int, str]:
    """Orden de lectura del mapa: primero lo que responde la pregunta, al final el ruido.

    Con ``MAX_LOCI`` el mapa recorta, y quien recorta decide qué se ve. Ordenado por
    inserción, el ``9`` de «ese archivo es el único bloqueo» quedaba detrás de veinticinco
    ``dentro:soportes.<ruta>`` y el locus bueno caía fuera del corte: el mapa declaraba un
    recorte honesto y contestaba otra pregunta. Un locus de registro no es evidencia de una
    cifra agregada, así que va después.
    """
    if locus.startswith("porcentaje"):
        rango = 0
    elif locus.startswith(("unico:", "incluye:", "cuenta:")):
        rango = 1
    elif locus.startswith("dentro:"):
        rango = 4
    elif "[" in locus:
        rango = 3
    else:
        rango = 2
    return (rango, 1 if locus.endswith("(redondeo)") else 0, locus)


def _exportar(mapa: dict[int, dict[str, int]]) -> dict[int, list[str]]:
    """Mapa público, con el tope declarado: se recorta y se cuenta lo recortado.

    Un locus que produce el valor en varios registros se publica con su cuenta (``×6``);
    sin ella, ``prescripcion[*].atras`` parecería una sola fila y no un patrón.
    """
    salida: dict[int, list[str]] = {}
    for valor, cuentas in mapa.items():
        loci = sorted(cuentas.items(), key=lambda par: _prioridad(par[0]))
        lista = [f"{locus} ×{n}" if n > 1 else locus for locus, n in loci]
        if len(lista) > MAX_LOCI:
            lista = lista[:MAX_LOCI] + [f"…+{len(loci) - MAX_LOCI} loci"]
        salida[valor] = lista
    return salida


def _mapa(recibo: dict) -> dict[int, dict[str, int]]:
    """Cifras recalculables del recibo, con la cuenta de cada locus que las produce.

    Sin recortar: la unicidad se lee aquí, y el tope de ``MAX_LOCI`` es de presentación.
    """
    mapa: dict[int, dict[str, int]] = {}
    _recorrer(recibo, mapa)
    _porcentajes(recibo, mapa)

    def _colecciones(nodo: object, ruta: str) -> None:
        if isinstance(nodo, dict):
            _conteos_en_diccionario(nodo, mapa, ruta)
            for clave, valor in nodo.items():
                _colecciones(valor, _ruta(ruta, clave))
        elif isinstance(nodo, list):
            _conteos_de_campo(nodo, mapa, ruta)
            for valor in nodo:
                _colecciones(valor, f"{ruta}[*]")

    _colecciones(recibo, "")
    return mapa


def cierre(recibo: dict) -> dict[int, list[str]]:
    """Cifras que el recibo sostiene, cada una con el locus que la sostiene."""
    return _exportar(_mapa(recibo))


def cargar_recibo(ruta: str) -> dict:
    with open(ruta, encoding="utf-8") as mano:
        return json.load(mano)


def _loci(respaldadas: dict[int, list[str]], valor: float) -> list[str]:
    return respaldadas.get(int(valor)) or respaldadas.get(int(round(valor))) or []


def procedencia(texto: str, recibo: dict, perfil: str = PERFIL_GITHUB) -> list[str]:
    """Defectos por cifra que el recibo no sostiene. Vacío si todas salen de él."""
    respaldadas = cierre(recibo)
    defectos = []
    for linea, token, valor in literales(texto, perfil):
        if _loci(respaldadas, valor):
            continue
        defectos.append(
            f"línea {linea}: «{token}» no sale del recibo "
            f"(sus {len(respaldadas)} cifras recalculables no lo contienen)"
        )
    return defectos


def mapa_procedencia(
    texto: str, recibo: dict, perfil: str = PERFIL_GITHUB
) -> list[dict[str, object]]:
    """Manifiesto cifra por cifra: qué ruta del recibo sostiene cada literal del borrador.

    Es lo que se entrega cuando alguien pregunta «¿de dónde salió ese número?»: una fila
    por literal, con la línea del borrador, su sintagma y los locus del recibo. Una fila
    con ``locus`` vacío es una cifra fuera de procedencia, y se ve sin leer el veredicto.
    """
    respaldadas = cierre(recibo)
    filas = []
    for linea, token, valor, inicio, _, crudo in _apariciones(texto, perfil):
        filas.append({
            "linea": linea,
            "token": token,
            "valor": valor,
            "sintagma": _sintagma(crudo, inicio),
            "locus": _loci(respaldadas, valor),
        })
    return filas


# ─── Atribución: la cifra y el sintagma que la etiqueta ──────────────────────
#
# La pertenencia al cierre dice «esa cifra existe en el recibo». No dice que el borrador
# la haya pegado al predicado correcto: ``4`` y ``6`` existen los dos, y «``cmd/utils.go``
# is touched by 6 of the 6» es falso aunque cada dígito esté respaldado. Una permutación de
# filas es un error de **atribución**, y necesita el sintagma, no el conjunto.
#
# El enlace que se mide es el mínimo que no inventa: un token que el recibo usa como valor
# (``=x``, ``~x``, o la clave de ``dentro:``) y que la prosa **nombra** —una ruta de
# archivo o una constante sostenida en mayúsculas— se pega a la cifra más cercana de su
# misma cláusula. Si esa cifra no es una de las que el token sostiene, hay divergencia.
# Los campos (``ramas``, ``total``, ``chocan``) no son tokens: son vocabulario del recibo,
# y leerlos en prosa convertiría la compuerta en un diccionario.

# Un punto sólo corta cláusula cuando cierra frase: el de ``cmd/utils.go`` es parte de la
# ruta, y cortar ahí dejaba el token en una cláusula y su cifra en otra.
_CORTE = re.compile(r"[;:|()\n\u2014\u2013]|\.(?=\s|$)")
_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_./-]*")
_EXTENSION = re.compile(r"\.[A-Za-z]{1,4}$")
_CONSTANTE = re.compile(r"[A-Z][A-Z0-9_]{2,}$")

# La marca de unicidad. Sólo la forma definida —«the only blocker», «the sole file»—
# porque es la que se midió sobre los textos publicados: «only three carry real work»
# califica una cifra escrita en palabras y no toca el universo de los dígitos.
_MARCA_UNICA = re.compile(r"\b(?:the|'s)\s+(?:only|sole)\s+([A-Za-z][A-Za-z0-9_-]*)", re.I)
_PALABRA_NUMERO = frozenset(
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy "
    "eighty ninety hundred thousand".split()
)


def _sintagma(crudo: str, inicio: int) -> str:
    """Tramo de la línea donde vive la cifra, cortado por puntuación fuerte."""
    izquierda, derecha = _limites(crudo, inicio)
    return crudo[izquierda:derecha].strip()


def _tokens_de_locus(locus: str) -> set[str]:
    """Tokens de un locus que un humano puede teclear: archivos y constantes.

    ``valor:particion.REBASE_LIMPIO`` aporta la constante; ``dentro:soportes.cmd/utils.go``
    aporta la ruta —lo que sigue al primer punto, no al último: la ruta trae puntos—;
    ``len:ramas`` no aporta nada, porque nadie escribe «ramas» para decir 6.
    """
    base = re.sub(r" ×\d+$", "", locus.replace("(redondeo)", ""))
    if "=" in base or "~" in base:
        valor = base.split("=")[-1].rsplit("~", 1)[-1]
    elif base.startswith("dentro:"):
        resto = base[len("dentro:"):]
        valor = resto.split(".", 1)[1] if "." in resto else ""
    else:
        valor = base.rsplit(".", 1)[-1]
    if "/" in valor or _EXTENSION.search(valor) or _CONSTANTE.fullmatch(valor):
        return {valor}
    return set()


def token_de_prosa(recibo: dict) -> dict[str, set[int]]:
    """``token -> cifras que ese token sostiene``, leído del mapa de locus del recibo."""
    indice: dict[str, set[int]] = {}
    for valor, loci in cierre(recibo).items():
        for locus in loci:
            for token in _tokens_de_locus(locus):
                indice.setdefault(token, set()).add(valor)
    return indice


def _denominador(crudo: str, inicio: int) -> bool:
    """«33 of 209» : el 209 cuenta el universo, no es el sujeto del token."""
    return re.search(r"\bof\s+$", crudo[:inicio], re.IGNORECASE) is not None


def _proporcion(crudo: str, fin: int) -> bool:
    """«45%» es razón entre dos cifras, nunca cuenta de archivos."""
    return re.match(r"\s*(?:%|percent)", crudo[fin:], re.IGNORECASE) is not None


# Un enumerador de ítems dentro de la cláusula. No es puntuación decorativa: es la marca
# de que lo que sigue a la cifra ya es otra fila del recibo.
_SEPARADOR_ITEM = re.compile(r"[,;]|\b(?:y|e|and|o|u|or)\b", re.IGNORECASE)


def _mismo_item(crudo: str, desde: int, hasta: int) -> bool:
    """El tramo entre cifra y token no enumera otro ítem de la misma cláusula."""
    return _SEPARADOR_ITEM.search(crudo, desde, hasta) is None


def atribucion(texto: str, recibo: dict, perfil: str = PERFIL_GITHUB) -> list[str]:
    """Defectos por cifra pegada al sintagma de otra fila del recibo.

    Sólo condena un enlace **medido**: el token aparece en la misma cláusula y hay una
    cifra candidata a la que pegarse. Sin token, la cláusula es neutra y pasa: la compuerta
    mide, no adivina qué quiso decir el autor.

    Dos cifras de una misma cláusula no son un conjunto: el **orden** y la **coma** dicen a
    quién pertenece cada una. «12 unidades en CEDIS_NORTE, 9 en CEDIS_SUR» tiene el 9 a dos
    caracteres de la etiqueta anterior, así que una regla de cercanía lo pega a la etiqueta
    equivocada y bloquea una frase correcta. Por eso el tramo entre cifra y token no puede
    enumerar otro ítem —coma, punto y coma, «y»/«e»/«and»/«o»/«or»—, y entre los candidatos
    que sobreviven gana el más cercano, desempatando a la izquierda, que es como se escribe.
    """
    indice = token_de_prosa(recibo)
    crudo_mapa = _mapa(recibo)
    cifras: list[tuple[str, int, int, int, int, int, float]] = []
    for linea, _, valor, inicio, fin, crudo in _apariciones(texto, perfil):
        if _denominador(crudo, inicio) or _proporcion(crudo, fin):
            continue
        izquierda, derecha = _limites(crudo, inicio)
        cifras.append((crudo, linea, izquierda, derecha, inicio, fin, valor))
    defectos: dict[tuple[int, float, str], str] = {}
    for crudo, linea in _lineas(cifras):
        for clave, valores in indice.items():
            for hallado in re.finditer(re.escape(clave), crudo, re.IGNORECASE):
                if not _nombre_deliberado(crudo, hallado.start(), hallado.end(), clave):
                    continue
                dentro = [
                    (
                        hallado.start() - fin if fin <= hallado.start()
                        else inicio - hallado.end(),
                        0 if fin <= hallado.start() else 1,  # desempate: la izquierda
                        valor,
                    )
                    for otro, _, otra_izq, otra_der, inicio, fin, valor in cifras
                    if otro == crudo
                    and otra_izq <= hallado.start()
                    and otra_der >= hallado.end()
                    and _mismo_item(
                        crudo,
                        fin if fin <= hallado.start() else hallado.end(),
                        hallado.start() if fin <= hallado.start() else inicio,
                    )
                ]
                if not dentro:
                    continue
                vecina = min(dentro)[2]
                if vecina in valores:
                    continue
                defectos.setdefault(
                    (linea, vecina, clave),
                    f"línea {linea}: «{vecina:g}» se lee pegado a «{clave}», que en el "
                    f"recibo sostiene {', '.join(str(v) for v in sorted(valores))} "
                    f"y no {vecina:g}",
                )
        for clave, valores in indice.items():
            defectos.update(_unicidad(crudo, linea, cifras, clave, valores, crudo_mapa))
    return sorted(defectos.values())


def _lineas(
    cifras: list[tuple[str, int, int, int, int, int, float]],
) -> list[tuple[str, int]]:
    """Cada línea una vez: la cláusula se analiza por línea, no por cifra."""
    vistas: set[int] = set()
    salida = []
    for crudo, linea, *_ in cifras:
        if id(crudo) in vistas:
            continue
        vistas.add(id(crudo))
        salida.append((crudo, linea))
    return salida


def _unicidad(
    crudo: str,
    linea: int,
    cifras: list[tuple[str, int, int, int, int, int, float]],
    clave: str,
    valores: set[int],
    crudo_mapa: dict[int, dict[str, int]],
) -> dict[tuple[int, float, str], str]:
    """«…is the only blocker»: la cifra que la marca cuantifica debe ser suya.

    El recibo ya dice cuál es el enlace bueno, y no es «la cifra tiene algún ``unico:``»:
    ``unico:prescripcion[*].chocan=<archivo>`` afirma que **ese archivo** es el único
    elemento del campo, y la cifra que lo acompaña cuenta cuántos registros lo tienen así.
    Por eso la marca exige ``unico:`` **con el mismo token**: con sólo «algún ``unico:``»,
    el intercambio 33↔9 de ``atlantis`` pasaría, que es justo el caso que se mide.
    """
    defectos: dict[tuple[int, float, str], str] = {}
    for hallado in re.finditer(re.escape(clave), crudo, re.IGNORECASE):
        if not _nombre_deliberado(crudo, hallado.start(), hallado.end(), clave):
            continue
        _, derecha = _limites(crudo, hallado.start())
        marca = _MARCA_UNICA.search(crudo, hallado.end(), derecha)
        if marca is None or marca.group(1).lower() in _PALABRA_NUMERO:
            continue
        antes = [
            (fin, valor)
            for otro, _, otra_izq, otra_der, _, fin, valor in cifras
            if otro == crudo
            and fin <= marca.start()
            and otra_izq <= marca.start()
            and otra_der >= marca.end()
        ]
        if not antes:
            continue
        valor = max(antes)[1]
        sostiene = any(
            clave in _tokens_de_locus(locus)
            for locus in crudo_mapa.get(int(round(valor)), {})
            if locus.startswith("unico:")
        )
        if sostiene:
            continue
        defectos.setdefault(
            (linea, valor, clave),
            f"línea {linea}: «{valor:g}» lleva «the only {marca.group(1)}» sobre "
            f"«{clave}», y ningún locus unico: del recibo le da esa unicidad "
            f"(«{clave}» sostiene {', '.join(str(v) for v in sorted(valores))})",
        )
    return defectos


def _limites(crudo: str, inicio: int) -> tuple[int, int]:
    """Cláusula que contiene el carácter ``inicio``: lo que queda entre dos cortes."""
    izquierda, derecha = 0, len(crudo)
    for corte in _CORTE.finditer(crudo):
        if corte.end() <= inicio:
            izquierda = corte.end()
        elif corte.start() > inicio:
            derecha = corte.start()
            break
    return izquierda, derecha


def _nombre_deliberado(crudo: str, inicio: int, fin: int, clave: str) -> bool:
    """Una ruta se cita entre acentos graves; una constante se nombra en mayúsculas.

    Sin esta condición, la palabra «go.mod» suelta en una frase en inglés enlazaría cifras
    por parecido, y un enlace que no se puede leer no se puede refutar.
    """
    if _CONSTANTE.fullmatch(clave):
        return True
    return (
        inicio > 0
        and fin < len(crudo)
        and crudo[inicio - 1] in "`\""
        and crudo[fin] in "`\""
    )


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
    texto: str,
    repo: str | None = None,
    rutas: list[str] | None = None,
    recibo: dict | None = None,
    perfil: str = PERFIL_GITHUB,
) -> dict[str, object]:
    """Las siete clases, con su veredicto y el RC que le toca.

    ``FUERA_PROCEDENCIA`` está siempre en la lista: un borrador con cifras y sin recibo no
    es una clase en verde, es un ``NO_MEDIDO`` — la procedencia no se midió. Un borrador
    sin ninguna cifra no tiene nada que sostener y pasa sin recibo. ``FUERA_ATRIBUCION``
    sólo existe con recibo: sin él no hay fila contra la que comparar el sintagma.
    """
    analogia, medido = analogias(texto, repo, rutas)
    cifras = literales(texto, perfil)
    clases = {
        "FUERA_FORMATO": formato(texto),
        "FUERA_VOCABULARIO": [f"término interno: {t}" for t in vocabulario(texto)],
        "FUERA_SUJETO": sujeto(texto, recibo, perfil),
        "FUERA_ANALOGIA": analogia,
        "FUERA_LONGITUD": longitud(texto),
    }
    procedencia_sin_medir: list[str] = []
    if recibo is not None:
        clases["FUERA_PROCEDENCIA"] = procedencia(texto, recibo, perfil)
        clases["FUERA_ATRIBUCION"] = atribucion(texto, recibo, perfil)
    elif cifras:
        procedencia_sin_medir = [
            f"FUERA_PROCEDENCIA: el borrador trae {len(cifras)} cifra(s) y no se pasó recibo"
        ]
        clases["FUERA_PROCEDENCIA"] = procedencia_sin_medir
    else:
        clases["FUERA_PROCEDENCIA"] = []
    # Una analogía que no se pudo medir no es un defecto: es un NO_MEDIDO, y no se
    # convierte en RC 1. Sólo un defecto medido bloquea.
    no_medido = procedencia_sin_medir + ([] if medido else clases.pop("FUERA_ANALOGIA"))
    bloqueantes = {clase: fallos for clase, fallos in clases.items() if fallos}
    if procedencia_sin_medir:
        bloqueantes.pop("FUERA_PROCEDENCIA", None)
    if bloqueantes:
        # Una cifra sin respaldo tiene su propio código, y una cifra mal pegada el suyo:
        # no es forma, es procedencia o atribución.
        if "FUERA_PROCEDENCIA" in bloqueantes:
            rc = RC_PROCEDENCIA
        elif "FUERA_ATRIBUCION" in bloqueantes:
            rc = RC_ATRIBUCION
        else:
            rc = RC_BLOQUEADO
    elif no_medido:
        rc = RC_NO_MEDIDO
    else:
        rc = RC_OK
    return {
        "rc": rc,
        "repo": repo,
        "perfil": perfil,
        "palabras": _palabras(texto),
        "cifras": len(cifras),
        "clases": clases,
        "bloqueantes": sorted(bloqueantes),
        "no_medido": no_medido,
        "analogia_medida": medido,
        "procedencia_medida": recibo is not None,
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compuerta de salida hacia un hilo ajeno.")
    parser.add_argument("--archivo", help="borrador a medir; sin él, lee stdin")
    parser.add_argument("--repo", help="destinatario owner/nombre, para el control de analogía")
    parser.add_argument("--recibo", help="recibo que debe sostener cada cifra del borrador")
    parser.add_argument(
        "--perfil",
        choices=PERFILES,
        default=PERFIL_GITHUB,
        help="qué sintaxis se reconoce: `github` (hilo) o `informe` (JSON cualquiera)",
    )
    parser.add_argument("--json", action="store_true", help="veredicto crudo")
    parser.add_argument(
        "--mapa", action="store_true", help="manifiesto cifra -> locus del recibo; exige --recibo"
    )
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
    if args.mapa:
        if recibo is None:
            print("RECIBO_FALTANTE: --mapa exige --recibo; sin él no hay locus que publicar")
            return RC_ARGUMENTOS
        print(json.dumps({"recibo": args.recibo, "perfil": args.perfil,
                          "cifras": mapa_procedencia(texto, recibo, args.perfil)},
                         ensure_ascii=False, indent=2))
        return RC_OK
    veredicto = medir(texto, args.repo, recibo=recibo, perfil=args.perfil)
    if args.json:
        print(json.dumps(veredicto, ensure_ascii=False, indent=2))
    else:
        print(f"palabras={veredicto['palabras']} repo={veredicto['repo']} perfil={args.perfil}")
        if veredicto["bloqueantes"]:
            for clase in veredicto["bloqueantes"]:
                print(f"{clase}:")
                for fallo in veredicto["clases"][clase]:  # type: ignore[index]
                    print(f"  - {fallo}")
        elif veredicto["rc"] == 2:
            print("NO_MEDIDO: " + " · ".join(veredicto["no_medido"]))
        else:
            contra = " · recibo aplicado" if recibo is not None else ""
            print(f"PUBLICABLE: {len(veredicto['clases'])} clases en verde{contra}")
    return int(veredicto["rc"])  # type: ignore[arg-type]


if __name__ == "__main__":
    raise SystemExit(main())
