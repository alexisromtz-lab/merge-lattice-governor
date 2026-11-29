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

El mismo invariante sirve para juzgar un portafolio entero, y ahí el censo
existe porque la guarda de un solo tag no ve lo que no está publicando. Los
cinco lectores son excluyentes y comparten clasificador —dos lectores distintos
del mismo sujeto divergen—:

    --censo   el árbol local (``--raiz``): tipo de objeto de cada ref
    --slug    un repositorio por API: tipo **y** paridad release ↔ tag
    --owner   todos los repositorios públicos propios de un propietario
    --pypi    la rueda publicada: commit de la atestación PEP 740 ↔ su etiqueta
    --asset   el quinto eslabón, junto a ``--pypi``: el asset del release de
              GitHub contra el archivo del mismo nombre que sirve PyPI

``--ls-remote`` cambia el lector del eje de etiquetas de ``--slug``/``--owner``:
una petición por repositorio en vez de una por ref, sin bajar el árbol. Cuenta
2 845 refs de ``tenstorrent/tt-metal`` en 1,4 s, donde la API no terminaba. Su
coste es que no abre el contenido de cada anotación, y eso lo publica en la
línea ``ANOTACIONES_NO_ABIERTAS``: un modo que reduce el control lo dice.

``--solo-integridad`` recorta el otro eje caro: el ``compare`` de la rama que el
formulario del release dejó escrita (~2 s por release, y lo que hacía que
``tt-metal`` tardara 7m51s). Medido el 28-Nov-2026 con los dos recortes juntos:
``tt-metal`` cierra en **11,9 s** —189 releases, 1 478 refs— con el eje de
integridad medido entero y ``CONVENCION_NO_MEDIDA=189``. Es el modo con el que
se puede censar hacia afuera; el que se queda en casa no recorta nada.

``--direccion`` responde la pregunta que sigue a un defecto de integridad: **cuánto** se
separó el release de su etiqueta, y hacia dónde. Sólo se pregunta donde el censo barato ya
encontró una deriva —un ``compare`` por *anomalía*, no por release—, así que en un sujeto
limpio cuesta cero (medido: ``explodinggradients/ragas``, 2,5 s con el eje pedido y 0
``compare`` pagados). Medido el 28-Nov-2026 sobre ``BerriAI/litellm``: 620 derivas de 1 604
releases, y con el eje pedido 619 se resuelven —413 con la **etiqueta** por detrás del
destino que el release declara, 169 con linajes divergidos y 37 con el **release** por
detrás de su etiqueta— y 1 se declara ``NO_MEDIDO``. Sin este eje el veredicto dice «dos
commits distintos»; con él dice cuál de los dos es el viejo.

Una primera versión de este eje publicó esa respuesta **al revés** y con el sumando
equivocado: leía ``behind`` como «el release va por detrás» y contaba ``ahead_by``. El
contraste con un campo independiente —``git/commits/<sha>``, fechas de committer— sobre
``v1.78.4-nightly`` lo refutó: la etiqueta ``8780b1a`` es del 01:55 y el destino del
release ``bbb7b75`` del 06:55 del mismo día, 5 commits después. El volcado de las 620
derivas sirvió de falsador: las 413 «por detrás» salían todas con ``0`` commits, que es
justo el valor del campo que no era.

El censo separa dos cosas que no son la misma y que se confundieron al salir a
la calle: el objeto que **miente** (un release publicado cuyo nombre no resuelve,
o que apunta a un commit distinto del que su etiqueta fija) y el objeto que no
firma **nuestra costumbre** (la exacta se anota, la anotación declara el corte,
el release nombra la rama de la que sale). Medido el 28-Nov-2026 en tres
repositorios ajenos de primer nivel: 145 de 145 «anomalías» eran convención y
cero eran integridad. Por eso la convención se publica en su contador propio y
no reprueba a quien no es de la casa —salvo con ``--estricto``, que es el modo
del CI de este repositorio, donde la costumbre sí obliga.

RC 0 · cada etiqueta cumple su tipo, su anotación declara el corte, y cada
       release publicado apunta a su commit (con ``--estricto``, además la
       convención se exige entera)
RC 1 · al menos una ref o un release incumple, o una atestación de PyPI desmiente
       a su etiqueta (el defecto viaja con su motivo)
RC 2 · algo no se pudo medir: no se declara limpio lo que no se miró
RC 20 · se declararon dos lectores a la vez, o un argumento no cuadra
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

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


# --------------------------------------------------------------------- censo
#
# El tipo del objeto dice qué promete una ref; la paridad release ↔ tag dice
# si lo publicado apunta al commit que la etiqueta resuelve. Las dos cosas se
# miden con el mismo clasificador, en el árbol (`--censo`) o por API
# (`--slug`, `--owner`): el sujeto es el mismo, el alcance no.

ETIQUETA = "refs/tags/"
EXACTA = re.compile(r"^v\d+\.\d+\.\d+$")
FLOTANTE = re.compile(r"^(v\d*|latest)$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
CLASES = {"exacta": "exactas", "flotante": "flotantes", "otra": "otras"}


def clase(ref: str) -> str | None:
    """``exacta``, ``flotante`` u ``otra``; ``None`` si no cuelga de ``refs/tags/``.

    El prefijo se compara por **segmento**, no por texto: ``refs/tags-retirados/v0.1.1``
    no es una etiqueta viva. El endpoint de GitHub sí casa por texto y la
    devuelve como si lo fuera —así apareció en el censo del 28-Nov-2026—.
    """
    if not ref.startswith(ETIQUETA):
        return None
    nombre = ref[len(ETIQUETA):]
    if EXACTA.match(nombre):
        return "exacta"
    if FLOTANTE.match(nombre):
        return "flotante"
    return "otra"


def defecto_de_tipo(etiqueta: str, tipo: str) -> str | None:
    """Por qué la ref incumple su promesa, o ``None`` si la cumple.

    Una exacta se anota: sólo el objeto ``tag`` guarda fecha y autor del corte.
    Un flotante es ligero: si llevara fecha propia, al moverse mentiría. Una
    marca con fecha en el nombre (``arch-index-20261028-v1``) no promete un
    release: el identificador ya lleva la fecha, y no se le exige otra.
    """
    c = clase(ETIQUETA + etiqueta)
    if c == "exacta" and tipo != "tag":
        return (
            f"exacta {tipo!r}: una versión exacta se publica anotada, "
            "que es lo único que sella la fecha del corte"
        )
    if c == "flotante" and tipo != "commit":
        return f"flotante {tipo!r}: un puntero que se mueve no puede llevar fecha propia"
    return None


def _juzgar(informe: dict, etiqueta: str, clase_ref: str, detalle: str, *, integridad: bool) -> None:
    """Un objeto que miente y un objeto que no sigue nuestra costumbre no comparten contador.

    Medido el 28-Nov-2026 al salir del portafolio propio: 145 «anomalías» en tres
    repositorios ajenos de primer nivel y **cero** de ellas eran un objeto roto. Eran
    nuestra convención —la exacta se anota, la anotación declara el corte, el release
    nombra la rama de la que sale— aplicada a quien no la firmó. Una puerta que
    reprueba a todo el que no es de la casa no mide: estorba, y se apaga.
    """
    destino = "anomalias" if integridad else "convencion"
    informe[destino].append({"etiqueta": etiqueta, "clase": clase_ref, "detalle": detalle})


def defecto_de_release(objetivo: str, commit_de_la_etiqueta: str) -> str | None:
    """Cuando el release fija un sha, tiene que ser el que la etiqueta resuelve."""
    if not HEX40.match(objetivo) or objetivo == commit_de_la_etiqueta:
        return None
    return (
        f"release apunta a {objetivo[:7]} y refs/tags resuelve {commit_de_la_etiqueta[:7]}: "
        "instalar por etiqueta y descargar por release dan dos commits distintos"
    )


def veredicto_de_rama(estado: str) -> str | None:
    """Un ``target_commitish`` de rama contiene el commit de la etiqueta, o no."""
    if estado in ("identical", "ahead"):
        return None
    return f"la rama no contiene el commit de la etiqueta (compare: {estado})"


def _gh(*args: str) -> tuple[int, str]:
    """``gh`` sin red de seguridad: quien no puede mirar devuelve RC 127."""
    try:
        r = subprocess.run(["gh", *args], capture_output=True, text=True)
    except OSError:
        return 127, "gh no ejecutable en este entorno"
    if r.returncode == 0:
        return 0, r.stdout.strip()
    return r.returncode, (r.stderr.strip() or r.stdout.strip())


def _json_de_api(slug: str, ruta: str, vacio: tuple[str, ...] = ()) -> tuple[list[dict] | None, str]:
    """Lista paginada de la API; ``None`` cuando la respuesta no se puede leer."""
    rc, salida = _gh("api", "--paginate", f"repos/{slug}/{ruta}")
    if rc != 0:
        if any(pista in salida for pista in vacio):
            return [], ""
        return None, salida.splitlines()[0][:160] if salida else f"rc {rc}"
    try:
        datos = json.loads(salida) if salida else []
    except ValueError:
        return None, "respuesta ilegible"
    if isinstance(datos, dict):
        datos = [datos]
    return datos, ""


def _repo_existe(slug: str) -> bool | None:
    """Segunda sonda: `git/refs/tags` responde 404 tanto por lista vacía como por repo ajeno.

    ``True``/``False`` medido; ``None`` cuando la sonda no distingue (sin red, sin token):
    ahí el 404 sigue siendo NO_MEDIDO.
    """
    rc, salida = _gh("api", f"repos/{slug}", "--jq", ".full_name")
    if rc == 0 and salida:
        return True
    if "HTTP 404" in salida or "Not Found" in salida:
        return False
    return None


def anotacion_de(slug: str, sha: str) -> tuple[str | None, str | None, str | None]:
    """Abre el objeto ``tag``: el commit que resuelve, su mensaje y su sello.

    El tipo ``tag`` acredita que el objeto guarda fecha propia, no que la guarde
    con algo dentro: medido el 28-Nov-2026, el censo se detenía en el tipo y un
    ``git tag -a -m ""`` habría pasado en verde con la anotación vacía. Abrir el
    objeto cuesta una llamada —ya se hacía para el ``^{commit}``— y mide lo que
    el tipo sólo promete. ``None`` es NO_MEDIDO en los tres campos; la cadena
    vacía es el cero del objeto y no se confunde con él.
    """
    rc, salida = _gh(
        "api", f"repos/{slug}/git/tags/{sha}", "--jq",
        "{sha: .object.sha, mensaje: .message, sello: .tagger.date}",
    )
    if rc != 0:
        return None, None, None
    try:
        datos = json.loads(salida)
    except ValueError:
        return None, None, None
    if not isinstance(datos, dict):
        return None, None, None
    commit = str(datos.get("sha") or "")
    return (
        commit if HEX40.match(commit) else None,
        str(datos.get("mensaje") or ""),
        str(datos.get("sello") or ""),
    )


def estado_de_rama(slug: str, commit: str, rama: str) -> str:
    """``compare`` del commit de la etiqueta contra la rama que el release declara.

    Tres desenlaces que no se confunden: el estado que devuelve la API
    (``identical``, ``ahead``, ``behind``, ``diverged``), ``NO_EXISTE`` cuando la
    rama ya no está, y ``SIN_MEDIR`` cuando no se pudo preguntar. Medido el
    28-Nov-2026 sobre ``explodinggradients/ragas``: su release ``v0.1.21`` fija la
    rama ``v0.1``, que fue borrada — ``compare`` da 404 y la primera versión de
    este lector publicaba ese fallo como «la rama no contiene el commit de la
    etiqueta», que es un veredicto sobre el sujeto fabricado por el observador.
    """
    rc, salida = _gh("api", f"repos/{slug}/compare/{commit}...{rama}", "--jq", ".status")
    if rc == 0 and salida:
        return salida
    if "HTTP 404" in salida or "Not Found" in salida:
        return "NO_EXISTE"
    return "SIN_MEDIR"


def direccion_de_la_deriva(slug: str, del_release: str, de_la_etiqueta: str) -> tuple[str, str] | None:
    """Cuánto y hacia dónde se separó el release del commit que su etiqueta resuelve.

    ``compare/<release>...<etiqueta>`` describe la posición de la **etiqueta** respecto del
    release, que es el orden en que se pasan los argumentos: ``behind`` significa que la
    etiqueta se quedó atrás —el corte se selló antes de que la rama llegara al destino que
    el release declara, y ``behind_by`` cuenta esos commits—; ``ahead``, que es el release
    el que apunta hacia atrás y su artefacto es el viejo; ``diverged``, que son dos linajes
    y ninguno contiene al otro. La clase nombra **quién es el viejo**, que es la pregunta
    que sigue a «son dos commits distintos».

    Devuelve ``None`` cuando no se pudo preguntar: un 404 aquí no dictamina. Medido el
    28-Nov-2026 en ``BerriAI/litellm``: la etiqueta ``v1.61.13.rc`` resuelve al commit
    ``4c9517f``, que ``git/commits`` devuelve con su árbol y ``commits`` responde «No
    commit found»; un observador apresurado lo lee como divergencia y es ceguera del
    endpoint.
    """
    rc, salida = _gh(
        "api", f"repos/{slug}/compare/{del_release}...{de_la_etiqueta}",
        "--jq", '.status+" "+(.ahead_by|tostring)+" "+(.behind_by|tostring)',
    )
    partes = salida.split() if rc == 0 else []
    if len(partes) != 3:
        return None
    estado, delante, detras = partes[0], partes[1], partes[2]
    if estado == "behind":
        return "etiqueta_vieja", (
            f"la etiqueta va {detras} commit(s) por detrás del destino que el release "
            f"declara: el corte se selló antes de que la rama llegara ahí"
        )
    if estado == "diverged":
        return "divergido", (
            f"linajes divergidos: la etiqueta tiene {delante} commit(s) que el release no "
            f"tiene, y el release {detras} que la etiqueta no tiene"
        )
    if estado == "identical":
        return "identico", "compare los declara idénticos pese a shas distintos"
    return "release_viejo", (
        f"el release declara un destino {delante} commit(s) por detrás de su etiqueta: "
        f"el artefacto del release es el viejo"
    )


def refs_por_ls_remote(slug: str) -> tuple[dict[str, tuple[str, str]] | None, str]:
    """Tipo y commit de todas las etiquetas, en una sola petición y sin bajar el árbol.

    La API cuesta una lectura por ref: medido el 28-Nov-2026, ``tenstorrent/tt-metal``
    —2 845 refs— por API no terminaba a los 1 253 s y ``git ls-remote`` devuelve el mismo
    par en un viaje: 2 845 refs en 1,4 s. (Un censo del mismo día publicó aquí ``ragas``
    con 224,6 s por API; re-medido después son 2,11 s — la cifra de un sujeto pequeño mide
    la latencia de la red, no el coste del lector, y por eso el número que se conserva es
    el del sujeto grande.) El tipo se lee del protocolo, no de una
    llamada extra: la ref pelada ``<etiqueta>^{}`` sólo existe cuando la etiqueta es un
    objeto ``tag``; sin ella, el sha es el del commit y la etiqueta es ligera.

    Devuelve ``(etiqueta -> (tipo, commit), "")`` o ``(None, causa)``: un ``ls-remote`` que
    no corre es ignorancia declarada, nunca un cero.
    """
    try:
        r = subprocess.run(
            ["git", "ls-remote", "--tags", f"https://github.com/{slug}"],
            capture_output=True, text=True, timeout=180,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"git ls-remote no ejecutable: {exc}"
    if r.returncode != 0:
        lineas = r.stderr.strip().splitlines() or [f"RC {r.returncode}"]
        return None, f"git ls-remote falló: {lineas[-1][:160]}"

    objetos: dict[str, str] = {}
    pelados: dict[str, str] = {}
    for linea in r.stdout.splitlines():
        sha, _, ref = linea.partition("\t")
        if not ref.startswith(ETIQUETA):
            continue
        nombre = ref[len(ETIQUETA):]
        if nombre.endswith("^{}"):
            pelados[nombre[:-3]] = sha
        else:
            objetos[nombre] = sha
    medidos: dict[str, tuple[str, str]] = {}
    for nombre, sha in objetos.items():
        if nombre in pelados:
            medidos[nombre] = ("tag", pelados[nombre])
        elif HEX40.match(sha):
            medidos[nombre] = ("commit", sha)
    return medidos, ""


# ------------------------------------------------------ frontera PyPI (PEP 740)
#
# El eje ``release ↔ tag`` mide lo que GitHub publica; no mide lo que PyPI
# *construyó*. Son dos actos con relojes distintos, y quien hace ``pip install``
# no ve ninguno de los dos: ve una rueda. Desde 2025 la rueda puede traer una
# atestación de publicación (PEP 740) firmada por el OIDC del workflow que la
# subió, y dentro de su certificado Fulcio viajan los dos datos que nadie cruza
# contra el repositorio: el **commit** desde el que se construyó
# (``1.3.6.1.4.1.57264.1.13``) y la **ref** sobre la que corrió el workflow
# (``1.3.6.1.4.1.57264.1.14``). El invariante es entonces el mismo de este
# repositorio, un eslabón más afuera:
#
#     commit atestado por PyPI  ==  <ref atestada>^{commit} en GitHub
#
# Medido el 28-Nov-2026 sobre la versión vigente de 18 proyectos de primer nivel,
# sin clonar un byte y sin token (26 s, RC 2 por el único punto no medido): 5
# atestiguan una etiqueta y su commit coincide (``pip``, ``pydantic``, ``anyio``,
# ``attrs``, ``virtualenv``); 1 atestigua una rama cuyo commit **es** el de la
# etiqueta (``pytest 9.2.0``); 3 atestiguan una rama sin ninguna etiqueta en ese
# commit (``cryptography`` desde ``main``, ``numpy`` desde ``maintenance/2.5.x``
# de otro repositorio, ``packaging`` desde ``main``); 1 nombra un repositorio que
# GitHub ya no sirve (``litellm`` desde ``BerriAI/project-releaser``, 404 sin
# redirección); y 8 no publican atestación (``uv``, ``ruff``, ``httpx``,
# ``ragas``, ``smolagents``, ``vllm``, ``rich``, ``pydantic-core``), que es un
# 404 medido —∅, no ⊥—. Cero derivas de atestación en la muestra: el lector no
# fabrica rojos donde la rueda cuadra.
#
# El certificado emite ambos datos dos veces —juego heredado ``.1.3``/``.1.6`` y
# juego nuevo ``.1.13``/``.1.14``—, así que el lector exige que los dos juegos
# coincidan y, si discrepan, no elige uno: se declara NO_MEDIDO. El segundo
# testigo viene dentro del objeto; no hay que pedirlo.

PYPI = "https://pypi.org"
PYPI_SIMPLE = "https://pypi.org/simple"
GH = "https://api.github.com"

# PEP 691: el índice Simple en JSON publica, por archivo, la URL de su
# atestación (``provenance``) o ``null``. Es el único lector que mide la
# ausencia sobre el **conjunto** de archivos del proyecto en vez de sobre el
# primero que el lector eligiera: medido el 28-Nov-2026, ``vllm 0.34.0`` (0 de
# 2 ruedas), ``safetensors 0.8.0`` (0 de 16) y ``uv 0.13.10`` (0 de 18) no
# publican ninguna, y una sonda de una sola rueda habría declarado el cero del
# proyecto con la evidencia de un archivo.
FORMATO_INDICE = "application/vnd.pypi.simple.v1+json"
LIMITE_RELEASES = 50

_OID_COMMIT = "1.3.6.1.4.1.57264.1.13"
_OID_REF = "1.3.6.1.4.1.57264.1.14"
_OID_COMMIT_LEGADO = "1.3.6.1.4.1.57264.1.3"
_OID_REF_LEGADO = "1.3.6.1.4.1.57264.1.6"

# ``git ls-remote`` sobre un repositorio que no existe no es una red caída: es
# una ausencia medida, y se distingue por el texto que el propio git publica.
CAUSA_REPO_AUSENTE = "repositorio atestado ausente: "


def _repo_ausente(salida: str) -> bool:
    """¿El fallo dice que el repositorio no existe, en vez de que no se alcanzó?"""
    minuscula = salida.lower()
    return any(frase in minuscula for frase in (
        "repository not found",
        "not found",
        "does not exist",
        "no such file or directory",
    ))


def _oid_en_der(oid: str) -> bytes:
    """La codificación DER del OID, para poder buscarlo dentro del certificado."""
    partes = [int(p) for p in oid.split(".")]
    cuerpo = bytearray([40 * partes[0] + partes[1]])
    for valor in partes[2:]:
        trozo = [valor & 0x7F]
        valor >>= 7
        while valor:
            trozo.append(0x80 | (valor & 0x7F))
            valor >>= 7
        cuerpo.extend(reversed(trozo))
    return bytes([0x06, len(cuerpo)]) + bytes(cuerpo)


def extension_de_fulcio(der: bytes, oid: str) -> str | None:
    """El valor de una extensión del certificado, o ``None`` si no está legible.

    No se recorre el ASN.1 entero: se busca la codificación DER del OID y se lee
    el OCTET STRING que la sigue. Basta porque Fulcio emite estas extensiones no
    críticas con valor UTF8String, y el valor encontrado se valida después —40
    hex o ``refs/``—: lo que no encaja no pasa por bueno, se declara NO_MEDIDO.
    """
    marca = _oid_en_der(oid)
    pos = der.find(marca)
    if pos < 0:
        return None
    pos += len(marca)
    if pos >= len(der) or der[pos] != 0x04:
        return None
    pos += 1
    largo = der[pos]
    pos += 1
    if largo & 0x80:
        ancho = largo & 0x7F
        largo = int.from_bytes(der[pos:pos + ancho], "big")
        pos += ancho
    valor = der[pos:pos + largo]
    if valor[:1] == b"\x0c" and len(valor) >= 2:
        return valor[2:2 + valor[1]].decode("ascii", "replace")
    return valor.decode("ascii", "replace")


def _http_json(url: str, cabeceras: dict[str, str] | None = None
               ) -> tuple[int, object | None, str]:
    """``(200, objeto, "")``, ``(404, None, causa)`` o ``(0, None, causa)``.

    El código viaja para que quien llama distinga un 404 —cero medido: el proyecto
    no publica atestación— de un fallo de red, que es ignorancia y no se lee como
    ausencia. ``cabeceras`` existe para la API de GitHub, que negocia formato y
    versión; sin ellas la petición es la de siempre y el lector inyectable de los
    tests sigue recibiendo una sola URL.
    """
    try:
        peticion = urllib.request.Request(url, headers=cabeceras or {})
        with urllib.request.urlopen(peticion, timeout=30) as respuesta:
            return 200, json.loads(respuesta.read()), ""
    except urllib.error.HTTPError as exc:
        return exc.code, None, f"HTTP {exc.code} {exc.reason}"
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return 0, None, f"{type(exc).__name__}: {exc}"


def _commits_de_etiquetas(slug: str, patron: str) -> tuple[dict[str, str] | None, str]:
    """``etiqueta -> commit`` en una petición; ``None`` y la causa si no se pudo medir.

    ``patron`` es una ref exacta (se pregunta por ella y su pelada) o ``refs/tags/``
    entero, que hace falta cuando la atestación nombra una rama: ahí la pregunta no
    es qué fija una etiqueta, sino si alguna fija el commit atestado.

    Un ``repository not found`` no es un fallo de observación: es el conjunto
    vacío medido —el repositorio atestado no resuelve— y viaja con delante
    ``CAUSA_REPO_AUSENTE`` para que no se confunda con la red caída. Medido el
    28-Nov-2026: ``litellm 1.111.0`` atesta construir desde
    ``BerriAI/project-releaser``, que GitHub responde 404 sin redirección de
    renombrado.
    """
    try:
        r = subprocess.run(
            ["git", "ls-remote", f"https://github.com/{slug}", f"{patron}*"],
            capture_output=True, text=True, timeout=180,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"git ls-remote no ejecutable: {exc}"
    if r.returncode != 0:
        lineas = r.stderr.strip().splitlines() or [f"RC {r.returncode}"]
        ultima = lineas[-1][:160]
        if _repo_ausente(ultima):
            return None, f"{CAUSA_REPO_AUSENTE}{ultima}"
        return None, f"git ls-remote falló: {ultima}"

    objetos: dict[str, str] = {}
    pelados: dict[str, str] = {}
    for linea in r.stdout.splitlines():
        sha, _, ref = linea.partition("\t")
        if not ref.startswith(ETIQUETA):
            continue
        nombre = ref[len(ETIQUETA):]
        if nombre.endswith("^{}"):
            pelados[nombre[:-3]] = sha
        else:
            objetos[nombre] = sha
    medidos: dict[str, str] = {}
    for nombre, sha in objetos.items():
        medidos[nombre] = pelados.get(nombre, sha)
    return medidos, ""


def _detalle_repo_ausente(repo: str, causa: str) -> str:
    """La ausencia del repositorio atestado se publica como lo que es, no como red caída."""
    return (f"{repo} no resuelve públicamente ({causa[len(CAUSA_REPO_AUSENTE):]}): "
            "puede estar borrado, renombrado o privado, y entonces la etiqueta no se puede "
            "contrastar; el artefacto no se declara anclado")


def paridad_de_atestacion(repo: str, ref: str, commit: str) -> tuple[str, str]:
    """Clase y detalle de la frontera PyPI ↔ GitHub para una atestación concreta.

    La ref atestada decide la pregunta. Si nombra una etiqueta, la pregunta es la
    del corpus —¿esa etiqueta resuelve a este commit?—. Si nombra una rama, el
    artefacto no queda anclado por su propia declaración, pero puede seguir
    estándolo: se busca el commit atestado entre las etiquetas del repositorio
    antes de llamarlo defecto (medido: ``pytest`` 9.2.0 se construyó sobre
    ``release-9.2.0`` y su commit es exactamente el de ``refs/tags/9.2.0``).
    """
    if not ref.startswith("refs/"):
        return "DERIVA_ATESTACION", f"la atestación no declara una ref de git: {ref!r}"
    if ref.startswith(ETIQUETA):
        etiquetas, causa = _commits_de_etiquetas(repo, ref)
        if etiquetas is None:
            if causa.startswith(CAUSA_REPO_AUSENTE):
                return "REPO_NO_RESUELVE", _detalle_repo_ausente(repo, causa)
            return "NO_MEDIDO", causa
        nombre = ref[len(ETIQUETA):]
        if nombre not in etiquetas:
            return "REF_NO_RESUELVE", (
                f"la atestación nombra {ref}, que no existe en {repo}: el commit atestado "
                f"{commit[:12]} no tiene etiqueta viva que lo fije"
            )
        if etiquetas[nombre] == commit:
            return "ATESTADO_COINCIDE", f"{ref} resuelve al mismo commit atestado {commit[:12]}"
        return "DERIVA_ATESTACION", (
            f"la atestación dice construirse desde {ref}, y esa etiqueta resuelve a "
            f"{etiquetas[nombre][:12]}, no al commit atestado {commit[:12]}"
        )
    etiquetas, causa = _commits_de_etiquetas(repo, ETIQUETA)
    if etiquetas is None:
        if causa.startswith(CAUSA_REPO_AUSENTE):
            return "REPO_NO_RESUELVE", _detalle_repo_ausente(repo, causa)
        return "NO_MEDIDO", causa
    anclas = sorted(n for n, c in etiquetas.items() if c == commit)
    if anclas:
        return "COINCIDE_POR_TAG", (
            f"el workflow corrió sobre {ref}, pero el commit atestado {commit[:12]} es el de "
            f"{', '.join(anclas)}: el artefacto sí está anclado a una etiqueta"
        )
    if not etiquetas:
        return "REF_DE_RAMA", (
            f"el workflow corrió sobre {ref} y {repo} no publica ninguna etiqueta: la rueda no "
            f"se puede fijar, y el cero está medido sobre el repositorio entero")
    return "REF_DE_RAMA", (
        f"el workflow corrió sobre {ref} y ninguna de las {len(etiquetas)} etiquetas de {repo} "
        f"apunta al commit atestado {commit[:12]}: la rueda no se puede fijar a una etiqueta"
    )


def _atestacion_de(prov: object) -> tuple[dict | None, str]:
    """Abre la primera atestación de un ``/provenance``: publisher, ref, commit y sha256.

    Devuelve ``None`` y la causa cuando el objeto no tiene la forma prometida o sus
    dos codificaciones del mismo dato discrepan.
    """
    if not isinstance(prov, dict):
        return None, "respuesta de provenance ilegible"
    bundles = prov.get("attestation_bundles") or []
    if not bundles or not isinstance(bundles[0], dict):
        return None, "sin attestation_bundles: no hay atestación que abrir"
    bundle = bundles[0]
    publisher = bundle.get("publisher") or {}
    if not isinstance(publisher, dict):
        return None, "publisher ilegible"
    attestations = bundle.get("attestations") or []
    if not attestations:
        return None, "bundle sin attestations"
    atestacion = attestations[0] or {}
    envelope = atestacion.get("envelope") or {}
    try:
        declaracion = json.loads(base64.b64decode(envelope.get("statement") or ""))
        material = atestacion.get("verification_material") or {}
        der = base64.b64decode(material.get("certificate") or "")
    except (ValueError, TypeError):
        return None, "envelope o certificado ilegible"
    if not der:
        return None, "la atestación no trae certificado"

    commit = extension_de_fulcio(der, _OID_COMMIT)
    commit_legado = extension_de_fulcio(der, _OID_COMMIT_LEGADO)
    ref = extension_de_fulcio(der, _OID_REF)
    ref_legado = extension_de_fulcio(der, _OID_REF_LEGADO)
    if commit and commit_legado and commit != commit_legado:
        return None, (
            f"el certificado dice dos commits distintos —.1.13 {commit[:12]} y "
            f".1.3 {commit_legado[:12]}—: no se elige uno"
        )
    if ref and ref_legado and ref != ref_legado:
        return None, (
            f"el certificado dice dos refs distintas —.1.14 {ref!r} y .1.3 {ref_legado!r}—: "
            "no se elige una"
        )
    commit = commit or commit_legado or ""
    ref = ref or ref_legado or ""
    if not HEX40.match(commit):
        return None, "el certificado no publica un commit de 40 hex legible"
    if not ref:
        return None, "el certificado no publica la ref sobre la que corrió el workflow"

    sujeto = (declaracion.get("subject") or [{}])[0]
    sha256 = ((sujeto.get("digest") or {}).get("sha256") or "")
    return {
        "repo": publisher.get("repository") or "",
        "workflow": publisher.get("workflow") or "",
        "predicado": declaracion.get("predicateType") or "",
        "sha256": sha256,
        "ref": ref,
        "commit": commit,
    }, ""


def _ruedas_atestadas(proyecto: str) -> tuple[dict[str, str] | None, str]:
    """``archivo -> provenance`` de todo el proyecto, en una petición.

    Devuelve ``None`` y la causa cuando el índice no publica el campo —ahí el
    lector cae a la sonda directa y lo declara—, y ``{}`` cuando el índice dice
    que **ningún** archivo está atestado: eso es un cero medido sobre el
    conjunto, no sobre la rueda que a uno le tocó mirar.
    """
    codigo, indice, causa = _http_json(f"{PYPI_SIMPLE}/{proyecto}/?format={FORMATO_INDICE}")
    if codigo != 200 or not isinstance(indice, dict):
        return None, causa or f"HTTP {codigo} en el índice Simple"
    archivos = indice.get("files")
    if not isinstance(archivos, list) or not archivos:
        return None, "el índice Simple no lista archivos"
    if not any(isinstance(f, dict) and "provenance" in f for f in archivos):
        return None, "el índice Simple no publica el campo provenance"
    atestadas: dict[str, str] = {}
    for archivo in archivos:
        if isinstance(archivo, dict) and archivo.get("provenance"):
            nombre = str(archivo.get("filename") or "")
            if nombre:
                atestadas[nombre] = str(archivo["provenance"])
    return atestadas, ""


def _normaliza_version(texto: str) -> str:
    """``langchain==1.5.2``, ``release-1.5.2`` y ``v1.5.2`` son la misma versión."""
    texto = texto.strip()
    if "==" in texto:
        texto = texto.rsplit("==", 1)[1]
    texto = texto.rstrip("/").rsplit("/", 1)[-1]
    if texto[:1] in ("v", "V") and texto[1:2].isdigit():
        texto = texto[1:]
    return texto


def _cabeceras_github() -> dict[str, str]:
    """Negociación de la API de GitHub; el testigo, si existe, nunca se imprime."""
    cabeceras = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "verificar-etiqueta",
    }
    testigo = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
    if testigo:
        cabeceras["Authorization"] = f"Bearer {testigo}"
    return cabeceras


# Rutas de github.com que parecen ``owner/repo`` y no lo son: ``Funding`` apunta a
# ``github.com/sponsors/<persona>``, que un lector de URLs lee como repositorio.
_RUTAS_RESERVADAS = frozenset({
    "apps", "collections", "contact", "customer-stories", "enterprise", "events",
    "explore", "features", "issues", "join", "login", "marketplace", "new",
    "notifications", "orgs", "pricing", "pulls", "search", "settings", "site",
    "sponsors", "stars", "topics", "trending", "users",
})

# Claves de ``project_urls`` que nombran la fuente. Calibrado contra la atestación
# (que es la verdad de referencia): la clave que nombra el origen gana a las demás,
# porque una ficha puede llevar ``Funding`` antes que ``GitHub``.
_CLAVES_DE_ORIGEN = frozenset({
    "code", "code repository", "github", "home", "homepage", "repo", "repository",
    "source", "source code",
})


def _normalizar_clave(clave: str) -> str:
    return " ".join(str(clave).lower().replace("-", " ").replace("_", " ").split())


def _repositorio_de_pypi(datos: dict) -> str:
    """``owner/repo`` que el propio PyPI declara, si lo declara.

    Se mira primero lo que nombra el código fuente —``Repository``, ``Source``,
    ``Code``, ``Homepage``— y sólo después cualquier URL de GitHub que aparezca:
    una clave ``Changelog`` puede apuntar a otro repositorio. Las rutas reservadas
    de github.com se descartan: ``sponsors`` no es un ``owner``.
    """
    info = datos.get("info") or {}
    claves: list[tuple[str, object]] = [("home_page", info.get("home_page"))]
    claves += list((info.get("project_urls") or {}).items())
    del_origen: list[str] = []
    otros: list[str] = []
    for clave, valor in claves:
        if not isinstance(valor, str):
            continue
        (del_origen if _normalizar_clave(clave) in _CLAVES_DE_ORIGEN else otros).append(valor)
    for url in del_origen + otros:
        m = re.match(r"https?://(?:www\.)?github\.com/([^/?#]+)/([^/?#]+)", url)
        if m and m.group(1).lower() not in _RUTAS_RESERVADAS:
            return f"{m.group(1)}/{m.group(2).removesuffix('.git')}"
    return ""


def _release_de(repo: str, version: str, ref: str) -> tuple[dict | None, str, str, bool]:
    """El release de esta versión: ``(objeto, etiqueta, causa, medido)``.

    Se pregunta primero por la ref que la atestación nombra —esa es la verdad del
    artefacto—, luego por ``v<version>`` y por ``<version>``, y sólo si ninguna
    existe se recorre la lista normalizando la etiqueta, que es como ``langchain``
    publica (``langchain==1.5.2``). ``medido`` separa el ∅ —no hay release— del
    ⊥ de la cuota y la red.
    """
    cabeceras = _cabeceras_github()
    candidatas: list[str] = []
    if ref.startswith(ETIQUETA):
        candidatas.append(ref[len(ETIQUETA):])
    for nombre in (f"v{version}", version):
        if nombre not in candidatas:
            candidatas.append(nombre)
    for nombre in candidatas:
        codigo, release, causa = _http_json(
            f"{GH}/repos/{repo}/releases/tags/{nombre}", cabeceras)
        if codigo == 200 and isinstance(release, dict):
            return release, nombre, "", True
        if codigo == 0:
            return None, "", causa or "sin red contra la API de GitHub", False
        if codigo == 403:
            return None, "", (causa or "HTTP 403") + " (cuota de la API de GitHub)", False
        if codigo != 404:
            return None, "", causa or f"HTTP {codigo} en /releases/tags", False
    codigo, lista, causa = _http_json(
        f"{GH}/repos/{repo}/releases?per_page={LIMITE_RELEASES}", cabeceras)
    if codigo == 404:
        return None, "", f"{repo} no resuelve públicamente como repositorio de GitHub", True
    if codigo != 200 or not isinstance(lista, list):
        return None, "", causa or f"HTTP {codigo} en /releases", False
    if not lista:
        return None, "", (
            f"{repo} no ha publicado ningún release —el listado vuelve vacío—: el quinto "
            "eslabón no tiene sujeto"), True
    for release in lista:
        if not isinstance(release, dict):
            continue
        etiqueta = str(release.get("tag_name") or "")
        if _normaliza_version(etiqueta) == _normaliza_version(version):
            return release, etiqueta, "", True
    return None, "", (
        f"ninguno de los {len(lista)} releases más recientes de {repo} se llama como "
        f"{version}: no se declara ausente lo que no se miró"), True


def verificar_asset(
    proyecto: str, version: str, archivos: dict[str, str], repo: str = "", ref: str = ""
) -> dict:
    """El quinto eslabón: el asset del release contra el archivo que sirve PyPI.

    El mismo nombre sirve para juzgar —bytes distintos bajo el mismo nombre son
    ``CONTENEDOR_DIFIERE``, porque dos empaquetados del mismo commit divergen en el
    contenedor por marcas de tiempo del ZIP—, pero **no** para decidir la ausencia:
    un archivo renombrado con el ``sha256`` intacto es el mismo artefacto, y leerlo
    como «no hay nada que cotejar» sería declarar ausente lo que se miró. Medido el
    28-Nov-2026 sobre los 50 paquetes más descargados de PyPI: 24 de los 25
    ``SIN_ASSET`` son releases con **cero** assets —publican por OIDC directo a
    PyPI—, 1 adjunta sólo un ``.json``, y **0** renombran el binario.
    """
    informe = {
        "clase": "NO_MEDIDO", "detalle": "", "repo": repo, "tag": "",
        "assets": 0, "comparados": 0,
    }
    if not repo:
        informe["clase"] = "SIN_REPO"
        informe["detalle"] = (f"PyPI no declara repositorio de GitHub para {proyecto}: "
                              "no hay release que cotejar")
        return informe
    release, etiqueta, causa, medido = _release_de(repo, version, ref)
    if release is None:
        informe["clase"] = "SIN_RELEASE" if medido else "NO_MEDIDO"
        informe["detalle"] = causa
        return informe
    assets = [a for a in (release.get("assets") or []) if isinstance(a, dict)]
    informe["tag"] = etiqueta
    informe["assets"] = len(assets)
    por_nombre = {str(a.get("name") or ""): a for a in assets}
    comunes = sorted(n for n in por_nombre if n in archivos)
    por_huella: dict[str, list[str]] = {}
    for a in assets:
        digest = str(a.get("digest") or "")
        if digest:
            por_huella.setdefault(digest, []).append(str(a.get("name") or ""))
    renombrados = sorted(
        f"{por_huella[f'sha256:{sha}'][0]} (es {nombre})"
        for nombre, sha in archivos.items()
        if sha and f"sha256:{sha}" in por_huella and por_huella[f"sha256:{sha}"][0] != nombre
    )
    if not comunes:
        if not assets:
            informe["clase"] = "RELEASE_SIN_BINARIOS"
            informe["detalle"] = (
                f"{repo}@{etiqueta} existe y no adjunta ningún archivo: el quinto eslabón "
                f"no tiene sujeto, y el cero está medido sobre los {len(archivos)} archivos "
                "de PyPI—que se publicaron por otra vía")
            return informe
        if renombrados:
            informe["clase"] = "ASSET_POR_HUELLA"
            informe["detalle"] = (
                f"{len(renombrados)} archivo(s) adjuntos con otro nombre sirven el mismo "
                f"sha256 que PyPI ({renombrados[0]}): el nombre cambia, el artefacto no")
            return informe
        informe["clase"] = "SIN_ASSET"
        informe["detalle"] = (
            f"{repo}@{etiqueta} adjunta {len(assets)} asset(s) y ninguno repite el nombre "
            f"ni la huella de los {len(archivos)} archivos de PyPI: el quinto eslabón no "
            "tiene sujeto")
        return informe
    iguales: list[str] = []
    distintos: list[str] = []
    sin_huella: list[str] = []
    for nombre in comunes:
        digest = str(por_nombre[nombre].get("digest") or "")
        if not digest:
            sin_huella.append(nombre)
        elif digest == f"sha256:{archivos[nombre]}":
            iguales.append(nombre)
        else:
            distintos.append(nombre)
    informe["comparados"] = len(comunes)
    if distintos:
        informe["clase"] = "CONTENEDOR_DIFIERE"
        informe["detalle"] = (
            f"{len(distintos)} de {len(comunes)} archivos con el mismo nombre sirven bytes "
            f"distintos en GitHub y en PyPI ({distintos[0]}): uno de los dos no es el "
            "artefacto construido")
    elif sin_huella:
        informe["clase"] = "ASSET_SIN_HUELLA"
        informe["detalle"] = (
            f"el release no publica digest para {sin_huella[0]}: el eslabón no se mide y "
            "no se declara coincidencia")
    else:
        informe["clase"] = "ASSET_COINCIDE"
        informe["detalle"] = (
            f"{len(iguales)} archivo(s) con el mismo nombre sirven el mismo sha256 en "
            f"GitHub y en PyPI ({iguales[0]})")
    if iguales and (distintos or sin_huella):
        informe["detalle"] += (
            f" · coinciden {len(iguales)}, difieren {len(distintos)}, "
            f"sin huella {len(sin_huella)}")
    return informe


def auditar_pypi(proyecto: str, version: str = "", asset: bool = False) -> dict:
    """La rueda publicada, medida contra la etiqueta de su propio repositorio.

    Tres lectores encadenados, todos públicos y sin token: ``/pypi/<p>/json`` da la
    versión y los archivos, el índice Simple (PEP 691) dice qué archivos traen
    atestación, ``/integrity/…/provenance`` la abre, y ``git ls-remote`` da el
    commit de la etiqueta. Ninguno baja el árbol. Con ``asset`` se pide además el
    quinto eslabón —el asset del release contra el archivo homónimo de PyPI—, que
    es la única pieza que consulta la API de GitHub.
    """
    informe = {
        "repo": f"pypi:{proyecto}", "version": version, "archivo": "", "clase": "NO_MEDIDO",
        "detalle": "", "publisher": "", "workflow": "", "ref": "", "commit": "",
        "_archivos": {}, "_datos": {},
    }
    if not version:
        codigo, meta, causa = _http_json(f"{PYPI}/pypi/{proyecto}/json")
        if codigo != 200 or not isinstance(meta, dict):
            informe["detalle"] = causa or f"HTTP {codigo} sin metadatos"
            return _con_quinto(informe, proyecto, asset)
        version = str((meta.get("info") or {}).get("version") or "")
        informe["version"] = version
        if not version:
            informe["detalle"] = "el proyecto no declara versión vigente"
            return _con_quinto(informe, proyecto, asset)

    codigo, datos, causa = _http_json(f"{PYPI}/pypi/{proyecto}/{version}/json")
    if codigo != 200 or not isinstance(datos, dict):
        informe["detalle"] = causa or f"HTTP {codigo} sin archivos"
        return _con_quinto(informe, proyecto, asset)
    informe["_datos"] = datos
    todos = [u for u in datos.get("urls") or [] if isinstance(u, dict)]
    informe["_archivos"] = {
        str(u.get("filename") or ""): str(((u.get("digests") or {}).get("sha256")) or "")
        for u in todos if u.get("filename")
    }
    ruedas = [u for u in todos if u.get("packagetype") == "bdist_wheel"]
    if not ruedas:
        informe["detalle"] = f"{proyecto} {version} no publica rueda que atestiguar"
        return _con_quinto(informe, proyecto, asset)

    atestadas, causa_indice = _ruedas_atestadas(proyecto)
    nombres = [str(u.get("filename") or "") for u in ruedas]
    # Atestada primero, y dentro de cada grupo la universal antes que las de
    # plataforma: la atestación es por archivo, así que elegir una sin saber qué
    # archivos del proyecto la traen declararía el cero del proyecto con la
    # evidencia de uno solo. La cobertura se publica con el veredicto.
    ruedas.sort(key=lambda u: (
        0 if atestadas and str(u.get("filename", "")) in atestadas else 1,
        0 if str(u.get("filename", "")).endswith("-py3-none-any.whl") else 1,
        str(u.get("filename", "")),
    ))
    archivo = str(ruedas[0].get("filename") or "")
    sha256_archivo = str(((ruedas[0].get("digests") or {}).get("sha256")) or "")
    informe["archivo"] = archivo

    cobertura = ""
    if atestadas is not None:
        con_atestacion = len([n for n in nombres if n in atestadas])
        cobertura = f"{con_atestacion} de {len(nombres)} ruedas atestadas"
        informe["cobertura"] = cobertura
        if not atestadas:
            informe["clase"] = "SIN_ATESTACION"
            informe["detalle"] = (
                f"{archivo}: 0 de {len(nombres)} ruedas atestadas (índice Simple, PEP 740: "
                "ausencia medida sobre el conjunto, no sobre un archivo)")
            return _con_quinto(informe, proyecto, asset)
    else:
        cobertura = ""

    codigo, prov, causa = _http_json(
        f"{PYPI}/integrity/{proyecto}/{version}/{archivo}/provenance")
    if codigo == 404:
        informe["clase"] = "SIN_ATESTACION"
        informe["detalle"] = (
            f"{archivo}: sin atestación PEP 740 (404 medido, no un fallo de red)"
            + (f" · {causa_indice}" if causa_indice else ""))
        return _con_quinto(informe, proyecto, asset)
    if codigo != 200:
        informe["detalle"] = causa or f"HTTP {codigo} en /integrity"
        return _con_quinto(informe, proyecto, asset)

    atestacion, causa = _atestacion_de(prov)
    if atestacion is None:
        informe["detalle"] = causa
        return _con_quinto(informe, proyecto, asset)
    informe.update(publisher=atestacion["repo"], workflow=atestacion["workflow"],
                   ref=atestacion["ref"], commit=atestacion["commit"])
    if not atestacion["repo"]:
        informe["detalle"] = "la atestación no declara repositorio de origen"
        return _con_quinto(informe, proyecto, asset)
    if sha256_archivo and atestacion["sha256"] != sha256_archivo:
        informe["clase"] = "ATESTACION_DE_OTRO_ARCHIVO"
        informe["detalle"] = (
            f"la atestación describe {atestacion['sha256'][:12] or 'nada'} y PyPI publica "
            f"{sha256_archivo[:12]}: no es la atestación de este archivo"
        )
        return _con_quinto(informe, proyecto, asset)

    clase, detalle = paridad_de_atestacion(
        atestacion["repo"], atestacion["ref"], atestacion["commit"])
    informe["clase"] = clase
    informe["detalle"] = detalle
    if atestadas is not None and con_atestacion < len(nombres):
        informe["detalle"] += f" · {cobertura}"
    return _con_quinto(informe, proyecto, asset)


def _con_quinto(informe: dict, proyecto: str, asset: bool) -> dict:
    """Cierra el informe: retira los testigos internos y, si se pidió, cose el quinto."""
    archivos = informe.pop("_archivos", {})
    datos = informe.pop("_datos", {})
    if not asset:
        return informe
    repo = informe.get("publisher") or ""
    declarado = _repositorio_de_pypi(datos)
    if repo and declarado and repo.lower() != declarado.lower():
        informe["resolucion"] = {
            "clase": "FUENTE_DISIDENTE",
            "detalle": (f"la atestación se firmó en {repo} y la ficha de PyPI declara "
                        f"{declarado}: son dos sujetos y el quinto se cose en el primero"),
            "repo": f"{repo}→{declarado}",
            "publicado_por": repo,
            "declarado_en_pypi": declarado,
        }
    repo = repo or declarado
    ref = informe.get("ref") or ""
    if not archivos:
        informe["quinto"] = {
            "clase": "NO_MEDIDO",
            "detalle": "PyPI no publicó archivos medibles que cotejar con el release",
            "repo": repo, "tag": "", "assets": 0, "comparados": 0,
        }
        return informe
    informe["quinto"] = verificar_asset(
        proyecto, informe.get("version") or "", archivos, repo, ref)
    return informe


def resumir_pypi(informes: list[dict], como_json: bool, estricto: bool = False) -> int:
    """Publica la frontera PyPI y devuelve su RC.

    ``DERIVA_ATESTACION`` y ``REF_NO_RESUELVE`` reprueban siempre: la atestación
    afirma algo que el repositorio desmiente. ``REF_DE_RAMA`` —la rueda no se puede
    fijar a ninguna etiqueta— se publica y sólo reprueba con ``--estricto``, igual
    que la convención del censo de etiquetas: es una garantía más débil, no una
    mentira. ``SIN_ATESTACION`` es un 404 medido y pasa salvo con ``--estricto``.
    ``REPO_NO_RESUELVE`` —el repositorio que la atestación nombra no existe
    públicamente— también: es una ausencia medida, no un fallo de red, y por eso
    no comparte clase con ``NO_MEDIDO``, que es el único que produce RC 2.

    El quinto eslabón —``--asset``— se cuenta aparte: ``CONTENEDOR_DIFIERE`` (mismo
    nombre, bytes distintos) reprueba siempre porque uno de los dos no es el
    artefacto construido; ``ASSET_SIN_HUELLA`` es ⊥ de la huella y sólo reprueba
    con ``--estricto``; ``ASSET_COINCIDE``, ``ASSET_POR_HUELLA``, ``SIN_ASSET``,
    ``RELEASE_SIN_BINARIOS`` y ``SIN_RELEASE`` son ausencias o coincidencias
    medidas del sujeto y no reprueban nunca. ``RELEASE_SIN_BINARIOS`` y ``SIN_ASSET``
    no son la misma cosa: el primero es un release que no adjunta nada —el paquete
    se publicó por otra vía—, el segundo un release que adjunta archivos que no son
    los de PyPI. Un ∅ genérico no distingue quién paga el hueco.

    La resolución del repositorio se publica como fila propia cuando discrepa —
    ``FUENTE_DISIDENTE``—: Fulcio y la ficha de PyPI nombran dos sujetos y el
    heurístico de nombres puede haber apuntado al ajeno. Es una marca de lectura,
    no una mentira del sujeto, y sólo reprueba con ``--estricto``.
    """
    filas: list[dict] = []
    for informe in informes:
        filas.append(informe)
        resolucion = informe.get("resolucion")
        if isinstance(resolucion, dict):
            filas.append({**resolucion, "version": informe.get("version", "")})
        quinto = informe.get("quinto")
        if isinstance(quinto, dict):
            filas.append({**quinto, "version": informe.get("version", ""),
                          "repo": f"{informe['repo']}→{quinto.get('repo') or 'asset'}"})
    cuentas: dict[str, int] = {}
    for fila in filas:
        cuentas[fila["clase"]] = cuentas.get(fila["clase"], 0) + 1
    mentiras = [f for f in filas
                if f["clase"] in ("ATESTACION_DE_OTRO_ARCHIVO", "DERIVA_ATESTACION",
                                  "REF_NO_RESUELVE", "CONTENEDOR_DIFIERE")]
    debiles = [f for f in filas
               if f["clase"] in ("REF_DE_RAMA", "SIN_ATESTACION", "REPO_NO_RESUELVE",
                                 "ASSET_SIN_HUELLA", "FUENTE_DISIDENTE")]
    no_medidos = [f for f in filas if f["clase"] == "NO_MEDIDO"]
    defectos = mentiras + (debiles if estricto else [])
    rc = 1 if defectos else (2 if no_medidos else 0)

    if como_json:
        print(json.dumps({
            "rc": rc,
            "proyectos": len(informes),
            "clases": cuentas,
            "estricto": estricto,
            "informes": informes,
        }, ensure_ascii=False, indent=2))
        return rc

    print(f"PYPI_PROYECTOS={len(informes)} | " + " | ".join(
        f"{clave}={cuentas[clave]}" for clave in
        ("ATESTADO_COINCIDE", "COINCIDE_POR_TAG", "REF_DE_RAMA", "DERIVA_ATESTACION",
         "REF_NO_RESUELVE", "REPO_NO_RESUELVE", "SIN_ATESTACION", "NO_MEDIDO",
         "ASSET_COINCIDE", "ASSET_POR_HUELLA", "CONTENEDOR_DIFIERE", "ASSET_SIN_HUELLA",
         "SIN_ASSET", "RELEASE_SIN_BINARIOS", "SIN_RELEASE", "SIN_REPO",
         "FUENTE_DISIDENTE") if clave in cuentas))
    for informe in informes:
        print(f"  {informe['repo']} {informe['version']} · {informe['clase']}: {informe['detalle']}")
        resolucion = informe.get("resolucion")
        if isinstance(resolucion, dict):
            print(f"    └ resolucion · {resolucion['clase']}: {resolucion['detalle']}")
        quinto = informe.get("quinto")
        if isinstance(quinto, dict):
            print(f"    └ quinto · {quinto['clase']}: {quinto['detalle']}")
    if defectos:
        print(f"RC 1 · {len(defectos)} artefacto(s) cuya atestación no resiste el contraste "
              f"con la etiqueta de su repositorio")
        return 1
    if no_medidos:
        print(f"RC 2 · NO_MEDIDO en {len(no_medidos)} proyecto(s): no se declara limpio lo "
              "que no se miró")
        return 2
    print("RC 0 · cada atestación medida coincide con el commit de su etiqueta" +
          (" (con --estricto, además toda rueda está anclada o no publica atestación)"
           if estricto else ""))
    return 0


def _informe(repo: str) -> dict:
    return {
        "repo": repo, "refs": 0, "exactas": 0, "flotantes": 0, "otras": 0,
        "releases": 0, "releases_ok": 0, "borradores": 0, "anotaciones_no_abiertas": 0,
        "anomalias": [], "convencion": [], "sin_medir": [],
        "convencion_no_medida": 0, "direcciones": {},
    }


def auditar_slug(
    slug: str, por_ls_remote: bool = False, solo_integridad: bool = False,
    direccion: bool = False,
) -> dict:
    """Censo de un repositorio: tipo de cada ref y paridad de cada release publicado.

    ``por_ls_remote`` cambia el lector del eje de etiquetas —una petición en vez de una
    por ref— y **declara lo que deja de abrir**: el contenido de cada anotación. Los
    releases se siguen midiendo por API, que es lo único que los publica.

    ``solo_integridad`` deja fuera el eje de convención —tipo de la ref y rama que el
    release nombra— para que un censo de N repositorios ajenos cueste lo que cuesta
    leer refs y releases, no un ``compare`` por release.

    ``direccion`` pide el ``compare`` de cada deriva de integridad, y de nadie más: el
    sujeto limpio no paga una pregunta que no tiene respuesta que dar.
    """
    informe = _informe(slug)
    tipos: dict[str, dict[str, str | None]] = {}

    if por_ls_remote:
        medidos, error = refs_por_ls_remote(slug)
        if medidos is None:
            informe["sin_medir"].append(f"etiquetas: {error}")
            return informe
        for etiqueta, (tipo, commit) in sorted(medidos.items()):
            c = clase(ETIQUETA + etiqueta)
            if c is None:
                continue
            informe["refs"] += 1
            informe[CLASES[c]] += 1
            tipos[etiqueta] = {"tipo": tipo, "commit": commit, "mensaje": None, "sello": None}
            if tipo == "tag":
                informe["anotaciones_no_abiertas"] += 1
            defecto = defecto_de_tipo(etiqueta, tipo)
            if defecto:
                _juzgar(informe, etiqueta, c, defecto, integridad=False)
        return _paridad_de_releases(slug, informe, tipos, not solo_integridad, direccion)

    refs, error = _json_de_api(slug, "git/refs/tags", vacio=("Git Repository is empty",))
    if refs is None:
        # Un repositorio sin etiquetas devuelve 404 en `git/refs/tags`: es la lista
        # vacía, no una ignorancia. Medido el 28-Nov-2026 sobre 40 repos propios: 15
        # se publicaban como NO_MEDIDO por esto, y un cero de índice no se lee como
        # cero del objeto hasta que una segunda sonda lo confirma.
        if _repo_existe(slug) is True:
            refs = []
        else:
            informe["sin_medir"].append(f"etiquetas: {error}")
            return informe

    tipos = {}
    for item in refs:
        ref = str(item.get("ref", ""))
        c = clase(ref)
        if c is None:
            continue
        etiqueta = ref[len(ETIQUETA):]
        objeto = item.get("object") or {}
        tipo, sha = str(objeto.get("type", "?")), str(objeto.get("sha", ""))
        informe["refs"] += 1
        informe[CLASES[c]] += 1
        registro: dict[str, str | None] = {
            "tipo": tipo,
            "commit": sha if tipo == "commit" else None,
            "mensaje": None,
            "sello": None,
        }
        tipos[etiqueta] = registro
        if tipo not in ("tag", "commit"):
            informe["sin_medir"].append(f"{etiqueta}: tipo {tipo!r} no medible")
            continue
        if tipo == "tag":
            registro["commit"], registro["mensaje"], registro["sello"] = anotacion_de(slug, sha)
            if registro["commit"] is None:
                informe["sin_medir"].append(f"{etiqueta}: la anotación no se pudo abrir")
            elif not registro["mensaje"].strip() or not registro["sello"].strip():
                _juzgar(informe, etiqueta, c, (
                    "anotación vacía: el objeto abierto no declara ni el motivo del "
                    "corte ni su fecha, que es lo único que la anotada compra"
                ), integridad=False)
        defecto = defecto_de_tipo(etiqueta, tipo)
        if defecto:
            _juzgar(informe, etiqueta, c, defecto, integridad=False)
    return _paridad_de_releases(slug, informe, tipos, not solo_integridad, direccion)


def _paridad_de_releases(
    slug: str, informe: dict, tipos: dict, medir_rama: bool = True,
    direccion: bool = False,
) -> dict:
    """Cada release publicado tiene que apuntar al commit que su etiqueta resuelve.

    ``medir_rama=False`` se salta la pregunta que más cuesta —el ``compare`` de la rama
    que el formulario dejó escrita, ~2 s por release y lento en repos gigantes— y
    **cuenta lo que no preguntó**: el eje de integridad se cierra entero, el de
    convención queda declarado como no medido, no como cumplido.

    ``direccion=True`` pregunta el ``compare`` de cada deriva de integridad ya encontrada,
    una por release roto y ninguna por release sano: el sujeto limpio paga cero.
    """
    publicados, error = _json_de_api(slug, "releases")
    if publicados is None:
        informe["sin_medir"].append(f"releases: {error}")
        return informe

    for rel in publicados:
        etiqueta = str(rel.get("tag_name", ""))
        if rel.get("draft"):
            # Un borrador no está publicado: no promete una instalación.
            informe["borradores"] += 1
            continue
        informe["releases"] += 1
        if etiqueta not in tipos:
            # Integridad: el artefacto publicado no resuelve por el nombre que promete.
            _juzgar(informe, etiqueta, "release",
                    "release publicado sin refs/tags: instalar por etiqueta no resuelve",
                    integridad=True)
            continue
        commit = tipos[etiqueta]["commit"]
        if commit is None:
            informe["sin_medir"].append(f"{etiqueta}: sin commit que comparar")
            continue
        objetivo = str(rel.get("target_commitish", ""))
        if not objetivo:
            defecto = "release sin target_commitish"
            integridad = False
        else:
            defecto = defecto_de_release(objetivo, commit)
            integridad = True
            if defecto is None and not HEX40.match(objetivo) and not medir_rama:
                informe["convencion_no_medida"] += 1
            elif defecto is None and not HEX40.match(objetivo):
                estado = estado_de_rama(slug, commit, objetivo)
                if estado == "SIN_MEDIR":
                    # Lo que no se pudo preguntar no se publica como defecto: la
                    # rama que no se deja comparar es ignorancia del observador.
                    informe["sin_medir"].append(
                        f"{etiqueta}: el estado de la rama {objetivo!r} no se pudo medir"
                    )
                    continue
                integridad = False
                if estado == "NO_EXISTE":
                    defecto = (
                        f"rama {objetivo}: el release fija una rama que ya no existe, "
                        "así que su objetivo declarado no resuelve"
                    )
                else:
                    defecto = veredicto_de_rama(estado)
                    if defecto:
                        defecto = f"rama {objetivo}: {defecto}"
        if defecto:
            if direccion and integridad and HEX40.match(objetivo):
                medida = direccion_de_la_deriva(slug, objetivo, commit)
                if medida is None:
                    # No se pudo preguntar: la deriva está medida, su dirección no.
                    informe["sin_medir"].append(
                        f"{etiqueta}: la dirección de la deriva no se pudo medir"
                    )
                else:
                    clase_dir, texto = medida
                    informe["direcciones"][clase_dir] = (
                        informe["direcciones"].get(clase_dir, 0) + 1)
                    defecto = f"{defecto} · {texto}"
            _juzgar(informe, etiqueta, "release", defecto, integridad=integridad)
        else:
            informe["releases_ok"] += 1
    return informe


def raiz_del_arbol(raiz: pathlib.Path) -> pathlib.Path | None:
    """El toplevel git que contiene ``raiz``; ``None`` si no hay árbol git."""
    try:
        r = subprocess.run(
            ["git", "-C", str(raiz), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    tope = r.stdout.strip()
    return pathlib.Path(tope).resolve() if r.returncode == 0 and tope else None


def refs_de_arbol(raiz: pathlib.Path) -> list[tuple[str, str]] | None:
    """``(ref, tipo)`` de las refs bajo ``refs/tags``; ``None`` si no hay árbol git."""
    try:
        r = subprocess.run(
            ["git", "-C", str(raiz), "for-each-ref",
             "--format=%(objecttype) %(refname)", "refs/tags"],
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if r.returncode != 0:
        return None
    encontradas = []
    for linea in r.stdout.splitlines():
        tipo, _, ref = linea.partition(" ")
        if ref:
            encontradas.append((ref, tipo))
    return encontradas


def censo_local(raiz: pathlib.Path) -> dict:
    """Censo del árbol: mide el tipo. Las releases viven en GitHub: fuera de alcance.

    El árbol que se mide tiene que ser el que se publicó. Un workspace de
    ``actions/checkout`` no lo es: repone ``refs/tags/<t>`` como etiqueta
    **ligera** sobre el commit resuelto —medido el 28-Nov-2026: la ``v0.10.2``
    anotada del remoto aparecía como ``commit`` en el runner—, así que dentro de
    un flujo se mide el sujeto publicado con ``--slug`` (o se trae el objeto con
    ``git fetch --force --no-tags origin +refs/tags/<t>:refs/tags/<t>``) y no
    este lector sobre el checkout.
    """
    informe = _informe(str(raiz))
    tope = raiz_del_arbol(raiz)
    if tope is None:
        informe["sin_medir"].append(f"sin árbol git en {raiz}")
        return informe
    # El árbol abierto no es el sujeto: `git -C sub/` mide el repo que lo contiene,
    # y un censo que se declara cerrado sobre otro árbol es un verde prestado.
    if tope != raiz.resolve():
        informe["sin_medir"].append(
            f"{raiz} no es la raíz de {tope}: mediría otro sujeto"
        )
        return informe
    refs = refs_de_arbol(raiz)
    if refs is None:
        informe["sin_medir"].append(f"sin árbol git en {raiz}")
        return informe
    informe["alcance"] = "tipos; las releases viven en GitHub y este lector no las ve"
    for ref, tipo in refs:
        c = clase(ref)
        if c is None:
            continue
        etiqueta = ref[len(ETIQUETA):]
        informe["refs"] += 1
        informe[CLASES[c]] += 1
        defecto = defecto_de_tipo(etiqueta, tipo)
        if defecto:
            _juzgar(informe, etiqueta, c, defecto, integridad=False)
    return informe


def resumir(informes: list[dict], como_json: bool, estricto: bool = False) -> int:
    """Publica el censo y devuelve su RC: el defecto nunca se degrada a verde.

    ``estricto`` sube la convención de la casa a defecto. Sin él, una etiqueta ligera en
    un repositorio ajeno se cuenta y se publica, pero no reprueba el censo: no firmó
    nuestra costumbre. Con él —el modo del CI de este repositorio— se exige entera.
    """
    convencion = [(i["repo"], a) for i in informes for a in i.get("convencion", [])]
    anomalias = [(i["repo"], a) for i in informes for a in i["anomalias"]]
    defectos = anomalias + convencion if estricto else anomalias
    sin_medir = [(i["repo"], s) for i in informes for s in i["sin_medir"]]
    # Una anomalía vista manda sobre lo no medido: 1 tampoco es 0.
    rc = 1 if defectos else (2 if sin_medir else 0)
    totales = {c: sum(i.get(c, 0) for i in informes) for c in
               ("refs", "exactas", "flotantes", "otras", "releases", "releases_ok",
                "borradores", "anotaciones_no_abiertas")}
    totales["convencion"] = len(convencion)
    totales["convencion_no_medida"] = sum(i.get("convencion_no_medida", 0) for i in informes)
    direcciones: dict[str, int] = {}
    for i in informes:
        for clave, n in i.get("direcciones", {}).items():
            direcciones[clave] = direcciones.get(clave, 0) + n

    if como_json:
        print(json.dumps({
            "rc": rc,
            "repos": len(informes),
            "con_etiquetas": sum(1 for i in informes if i["refs"]),
            **totales,
            "estricto": estricto,
            "direcciones": direcciones,
            # `anomalias` es lo que reprueba; con --estricto incluye la convención,
            # que vuelve a listarse entera en su propio campo.
            "anomalias": [{"repo": r, **a} for r, a in defectos],
            "convencion": [{"repo": r, **a} for r, a in convencion],
            "sin_medir": [{"repo": r, "detalle": s} for r, s in sin_medir],
        }, ensure_ascii=False, indent=2))
        return rc

    print(
        f"REPOS={len(informes)} | CON_ETIQUETAS={sum(1 for i in informes if i['refs'])} | "
        f"REFS={totales['refs']} | EXACTAS={totales['exactas']} | "
        f"FLOTANTES={totales['flotantes']} | OTRAS={totales['otras']}"
    )
    print(
        f"RELEASES={totales['releases']} | OK={totales['releases_ok']} | "
        f"BORRADORES={totales['borradores']} | ANOMALIAS={len(anomalias)} | "
        f"SIN_MEDIR={len(sin_medir)}"
    )
    print(
        f"CONVENCION={len(convencion)} · "
        + ("exigida por --estricto: reprueba" if estricto
           else "no es defecto del objeto: se publica y no reprueba")
    )
    for repo, a in convencion:
        print(f"  {repo} · {a['etiqueta']} · {a['clase']}: {a['detalle']}")
    if totales["convencion_no_medida"]:
        # `--solo-integridad` no pregunta por la rama del release: se dice, no se calla.
        print(
            f"CONVENCION_NO_MEDIDA={totales['convencion_no_medida']} · el eje de integridad "
            "está medido entero; la rama que cada release nombra no se preguntó"
        )
    if direcciones:
        # La dirección se mide sólo sobre las derivas: sin deriva no hay línea que publicar.
        print(
            "DIRECCION=" + " · ".join(f"{k}:{v}" for k, v in sorted(direcciones.items()))
            + " · de las derivas medidas, hacia dónde se separó el release de su etiqueta"
        )
    if totales["anotaciones_no_abiertas"]:
        # Un modo que reduce el control lo publica: sin esta línea, `--ls-remote`
        # apagaría la regla de la anotación vacía sin decirlo.
        print(
            f"ANOTACIONES_NO_ABIERTAS={totales['anotaciones_no_abiertas']} · "
            "el eje de tipos está medido entero; el contenido de esas anotaciones no se abrió"
        )
    for repo, a in defectos:
        print(f"  {repo} · {a['etiqueta']} · {a['clase']}: {a['detalle']}")
    for repo, detalle in sin_medir:
        print(f"  {repo} · NO_MEDIDO: {detalle}")
    if rc == 0:
        print("RC 0 · censo cerrado: cada etiqueta cumple su tipo y cada release publicado "
              "apunta al commit de su etiqueta")
    elif rc == 1:
        repos = len({r for r, _ in defectos})
        print(f"RC 1 · {len(defectos)} defecto(s) en {repos} repositorio(s)")
    else:
        print(f"RC 2 · NO_MEDIDO en {len(sin_medir)} punto(s): no se declara limpio lo que no se miró")
    return rc


def censo_de_api(a) -> int:
    informes: list[dict] = []
    if a.owner:
        rc, salida = _gh(
            "repo", "list", a.owner, "--visibility", "public", "--source",
            "--limit", "100", "--json", "name",
        )
        if rc != 0:
            print(f"RC 2 · NO_MEDIDO · no se pudo listar {a.owner!r}: "
                  f"{salida.splitlines()[0][:160] if salida else rc}")
            return 2
        nombres = sorted(str(r.get("name", "")) for r in json.loads(salida or "[]"))
        if not nombres:
            print(f"RC 2 · NO_MEDIDO · {a.owner!r} no expone repositorios públicos propios")
            return 2
        for i, nombre in enumerate(nombres, 1):
            print(f"  · [{i}/{len(nombres)}] {nombre}", file=sys.stderr)
            informes.append(auditar_slug(
                f"{a.owner}/{nombre}", a.ls_remote, a.solo_integridad, a.direccion))
    else:
        informes.append(auditar_slug(a.slug, a.ls_remote, a.solo_integridad, a.direccion))
    for informe in informes:
        if "alcance" in informe:
            print(f"  alcance declarado · {informe['repo']}: {informe['alcance']}")
    return resumir(informes, a.json, a.estricto)


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="verificar-etiqueta", description=__doc__.splitlines()[0])
    p.add_argument("etiqueta", nargs="?", default=None)
    p.add_argument(
        "--raiz",
        type=pathlib.Path,
        default=RAIZ,
        help="árbol git donde se resuelve el objeto de la etiqueta (por defecto, este repositorio)",
    )
    p.add_argument("--censo", action="store_true",
                   help="censo del árbol local (--raiz): tipo de objeto de cada ref")
    p.add_argument("--slug", default="",
                   help="censo de un repositorio por API: tipo y paridad release ↔ tag")
    p.add_argument("--owner", default="",
                   help="censo de los repositorios públicos propios de un propietario")
    p.add_argument(
        "--pypi", action="append", default=[], metavar="PROYECTO[==VERSION]",
        help="frontera PyPI: coteja el commit que atesta la rueda publicada (PEP 740) "
             "contra el de la etiqueta de su repositorio, sin clonar y sin token",
    )
    p.add_argument(
        "--asset", action="store_true",
        help="quinto eslabón, junto a --pypi: coteja el sha256 del asset del release de "
             "GitHub contra el del archivo homónimo de PyPI (consulta la API de GitHub)",
    )
    p.add_argument(
        "--ls-remote", action="store_true",
        help="lee el eje de etiquetas con `git ls-remote` (una petición) en vez de una por ref",
    )
    p.add_argument(
        "--solo-integridad", action="store_true",
        help="no preguntar por la rama que cada release nombra (el compare cuesta ~2 s "
             "por release): el censo cabe en repositorios ajenos grandes y lo declara",
    )
    p.add_argument(
        "--direccion", action="store_true",
        help="medir con compare, por cada deriva de integridad, cuánto y hacia dónde se "
             "separó el release de su etiqueta: ninguna pregunta en un sujeto limpio",
    )
    p.add_argument(
        "--estricto", action="store_true",
        help="la convención de la casa (exacta anotada, anotación con motivo, rama del "
             "release) también reprueba: es el modo del CI de este repositorio",
    )
    p.add_argument("--json", action="store_true", help="informe máquina-legible en stdout")
    a = p.parse_args(argv)

    lectores = [nombre for nombre, activo in
                (("--censo", a.censo), ("--slug", bool(a.slug)), ("--owner", bool(a.owner)),
                 ("--pypi", bool(a.pypi))) if activo]
    if len(lectores) > 1:
        print(f"RC 20 · {', '.join(lectores)} son lectores distintos: declara uno")
        return 20
    if any(not x.partition("==")[0].strip() for x in a.pypi):
        print("RC 20 · --pypi pide un proyecto (y opcionalmente ==VERSION), no una cadena vacía")
        return 20
    if a.slug and a.slug.count("/") != 1:
        print(f"RC 20 · --slug pide owner/repo, no {a.slug!r}")
        return 20
    if a.ls_remote and not (a.slug or a.owner):
        print("RC 20 · --ls-remote cambia el lector de --slug/--owner, no el del árbol")
        return 20
    if a.direccion and not (a.slug or a.owner):
        print("RC 20 · --direccion explica una deriva de release: el árbol local no tiene "
              "releases que explicar")
        return 20
    if a.solo_integridad and not (a.slug or a.owner):
        print("RC 20 · --solo-integridad recorta el censo de --slug/--owner: el árbol no "
              "tiene releases que recortar")
        return 20
    if a.asset and not a.pypi:
        print("RC 20 · --asset cierra la cadena de --pypi: sin proyecto publicado no hay "
              "release que cotejar")
        return 20

    if a.pypi:
        if a.etiqueta:
            print("RC 20 · --pypi mide lo que PyPI publicó: no toma una etiqueta")
            return 20
        informes = []
        for texto in a.pypi:
            proyecto, _, version = texto.partition("==")
            print(f"  · [pypi] {proyecto}", file=sys.stderr)
            informes.append(auditar_pypi(proyecto.strip(), version.strip(), asset=a.asset))
        return resumir_pypi(informes, a.json, a.estricto)

    if a.censo or a.slug or a.owner:
        if a.etiqueta:
            print("RC 20 · el censo no toma una etiqueta: mide las que haya")
            return 20
        if a.censo:
            return resumir([censo_local(a.raiz)], a.json, a.estricto)
        return censo_de_api(a)

    etiqueta = a.etiqueta or os.environ.get("GITHUB_REF_NAME", "")
    if not etiqueta:
        print("RC 2 · sin etiqueta: nada que verificar, nada que publicar")
        return 2

    esperada = f"v{__version__}"
    if etiqueta != esperada:
        print(f"RC 1 · la etiqueta {etiqueta!r} no es {esperada!r}: no se publica")
        return 1

    tipo = tipo_de_etiqueta(a.raiz, etiqueta)
    if tipo is None:
        print(
            f"RC 2 · NO_MEDIDO · sin objeto para refs/tags/{etiqueta} en {a.raiz}: "
            "no se publica lo que no se puede medir"
        )
        return 2
    if tipo != "tag":
        print(
            f"RC 1 · {etiqueta} es {tipo!r}, no 'tag': una versión exacta se publica "
            "anotada, que es lo único que guarda la fecha y el autor del corte"
        )
        return 1

    print(f"RC 0 · etiqueta {etiqueta} == __version__ {__version__} y es un objeto tag")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
