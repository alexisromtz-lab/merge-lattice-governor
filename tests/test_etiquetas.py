"""El censo de etiquetas: un clasificador, tres lectores, ningún verde prestado.

La guarda de publicación medía un tag; un portafolio no se publica, se audita.
El censo añade lo que esa guarda no podía ver —el tipo de cada ref viva y la
paridad entre el release publicado y el commit que la etiqueta resuelve— y lo
hace sin abrir un segundo lector: las mismas funciones deciden en el árbol
(`--censo`) y por API (`--slug`, `--owner`).

Lo que este banco fija, y que un cambio futuro no puede ablandar:

* el prefijo se compara por **segmento**: `refs/tags-retirados/v0.1.1` no es una
  etiqueta viva, aunque el endpoint de GitHub la devuelva como si lo fuera;
* una exacta ligera y un flotante anotado son defecto; una marca con fecha en
  el nombre no promete release y no se le exige tipo;
* no medir es RC 2, nunca RC 0 —el defecto y la ignorancia no comparten verde—;
* el flujo reutilizable arrastra `fetch-tags: true`, porque con
  `fetch-depth: 0` a secas el checkout pide ramas con `--no-tags` y el censo
  leería un árbol sin etiquetas;
* el workspace del runner no es el objeto publicado: `actions/checkout` repone
  la etiqueta como ligera, así que el CI mide por API y la publicación trae el
  objeto con un `fetch --force` **antes** de juzgarlo.

La API no se ejercita con red: se mide el clasificador y el lector local. El
camino por API comparte esas funciones y su frontera —sin `gh`, sin token— se
declara NO_MEDIDO en vez de fingir un cero.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import contextlib
import io
import base64
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

from merge_lattice_governor import __version__

RAIZ = pathlib.Path(__file__).resolve().parent.parent
GUARDA = RAIZ / "scripts" / "verificar_etiqueta.py"
FLUJO = RAIZ / ".github" / "workflows" / "verificar-etiquetas.yml"
CI = RAIZ / ".github" / "workflows" / "ci.yml"
PUBLICAR = RAIZ / ".github" / "workflows" / "publicar.yml"


def _modulo():
    spec = importlib.util.spec_from_file_location("verificar_etiqueta_bajo_prueba", GUARDA)
    modulo = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(modulo)
    return modulo


CENSO = _modulo()

ENTORNO_GIT = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/tmp",
    "GIT_AUTHOR_NAME": "prueba",
    "GIT_AUTHOR_EMAIL": "prueba@example.invalid",
    "GIT_COMMITTER_NAME": "prueba",
    "GIT_COMMITTER_EMAIL": "prueba@example.invalid",
}


def git(raiz: pathlib.Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-C", str(raiz), *args],
        capture_output=True, text=True, env=ENTORNO_GIT, check=True,
    )
    return r.stdout.strip()


def corre(*args: str, path: str = "/usr/bin:/bin") -> tuple[int, str]:
    r = subprocess.run(
        [sys.executable, str(GUARDA), *args],
        capture_output=True, text=True, cwd=str(RAIZ),
        env={"PATH": path, "HOME": "/tmp"},
    )
    return r.returncode, (r.stdout + r.stderr).strip()


class Clasificador(unittest.TestCase):
    """Qué promete cada ref, leída por segmento y no por texto."""

    def test_el_prefijo_se_compara_por_segmento(self) -> None:
        for ref, esperado in (
            ("refs/tags/v0.1.1", "exacta"),
            ("refs/tags/v0", "flotante"),
            ("refs/tags/v", "flotante"),
            ("refs/tags/latest", "flotante"),
            ("refs/tags/arch-index-20261028-v1", "otra"),
            ("refs/tags-retirados/v0.1.1", None),
            ("refs/heads/v0.1.1", None),
        ):
            with self.subTest(ref=ref):
                self.assertEqual(esperado, CENSO.clase(ref))

    def test_la_exacta_ligera_es_defecto(self) -> None:
        defecto = CENSO.defecto_de_tipo("v0.5.2", "commit")
        self.assertIsNotNone(defecto)
        self.assertIn("anotada", defecto or "")
        self.assertIsNone(CENSO.defecto_de_tipo("v0.5.2", "tag"))

    def test_la_flotante_anotada_es_defecto(self) -> None:
        self.assertIsNotNone(CENSO.defecto_de_tipo("v0", "tag"))
        self.assertIsNotNone(CENSO.defecto_de_tipo("v", "tag"))
        self.assertIsNone(CENSO.defecto_de_tipo("v0", "commit"))

    def test_una_marca_fechada_no_promete_release(self) -> None:
        self.assertEqual("otra", CENSO.clase("refs/tags/arch-index-20261028-v1"))
        self.assertIsNone(CENSO.defecto_de_tipo("arch-index-20261028-v1", "commit"))


class ParidadDeRelease(unittest.TestCase):
    """El release publicado y la etiqueta tienen que nombrar el mismo commit."""

    def test_el_release_solo_decide_cuando_fija_un_sha(self) -> None:
        sha = "a" * 40
        self.assertIsNone(CENSO.defecto_de_release(sha, sha))
        self.assertIsNone(CENSO.defecto_de_release("main", sha))
        self.assertIsNone(CENSO.defecto_de_release("", sha))
        defecto = CENSO.defecto_de_release("b" * 40, sha)
        self.assertIsNotNone(defecto)
        self.assertIn("aaaaaaa", defecto or "")

    def test_la_rama_tiene_que_contener_el_commit(self) -> None:
        self.assertIsNone(CENSO.veredicto_de_rama("identical"))
        self.assertIsNone(CENSO.veredicto_de_rama("ahead"))
        for estado in ("behind", "diverged", "SIN_MEDIR"):
            with self.subTest(estado=estado):
                self.assertIsNotNone(CENSO.veredicto_de_rama(estado))


class CensoDelArbol(unittest.TestCase):
    """Un árbol git efímero: el lector muerde, y cuando no puede mirar lo dice."""

    def setUp(self) -> None:
        self._caja = tempfile.TemporaryDirectory()
        self.raiz = pathlib.Path(self._caja.name)
        git(self.raiz, "init", "-q")
        (self.raiz / "a.txt").write_text("uno\n")
        git(self.raiz, "add", "a.txt")
        git(self.raiz, "commit", "-q", "-m", "primero")

    def tearDown(self) -> None:
        self._caja.cleanup()

    def test_anotada_exacta_y_flotante_ligera_cierran_en_verde(self) -> None:
        git(self.raiz, "tag", "-a", "v1.0.0", "-m", "corte")
        git(self.raiz, "tag", "v0")
        informe = CENSO.censo_local(self.raiz)
        self.assertEqual([], informe["anomalias"])
        self.assertEqual(1, informe["exactas"])
        self.assertEqual(1, informe["flotantes"])
        self.assertIn("releases", informe["alcance"])

    def test_la_exacta_ligera_para_el_censo_y_el_json_publica_su_rc(self) -> None:
        git(self.raiz, "tag", "-a", "v1.0.0", "-m", "corte")
        git(self.raiz, "tag", "v1.1.0")
        informe = CENSO.censo_local(self.raiz)
        self.assertEqual([], informe["anomalias"], "una ligera no es un objeto roto")
        self.assertEqual(["v1.1.0"], [a["etiqueta"] for a in informe["convencion"]])
        rc, salida = corre("--censo", "--raiz", str(self.raiz), "--json")
        self.assertEqual(0, rc, salida)
        self.assertEqual("v1.1.0", json.loads(salida)["convencion"][0]["etiqueta"])
        rc, salida = corre("--censo", "--raiz", str(self.raiz), "--json", "--estricto")
        self.assertEqual(1, rc, salida)
        self.assertEqual("v1.1.0", json.loads(salida)["anomalias"][0]["etiqueta"])

    def test_sin_arbol_git_es_no_medido_y_no_cero(self) -> None:
        with tempfile.TemporaryDirectory() as fuera:
            sin_git = pathlib.Path(fuera)
            self.assertIsNone(CENSO.raiz_del_arbol(sin_git))
            self.assertIsNone(CENSO.refs_de_arbol(sin_git))
            rc, salida = corre("--censo", "--raiz", str(sin_git))
        self.assertEqual(2, rc, salida)
        self.assertIn("NO_MEDIDO", salida)

    def test_un_subdirectorio_no_es_el_sujeto(self) -> None:
        """`git -C sub/` resuelve el repositorio que lo contiene: ese es otro árbol."""
        sub = pathlib.Path(self._caja.name) / "sub"
        sub.mkdir()
        self.assertEqual(self.raiz.resolve(), CENSO.raiz_del_arbol(sub))
        rc, salida = corre("--censo", "--raiz", str(sub))
        self.assertEqual(2, rc, salida)
        self.assertIn("otro sujeto", salida)

    def test_el_censo_admite_un_lector_y_no_dos(self) -> None:
        rc, salida = corre("--censo", "--slug", "alexisromtz-lab/x")
        self.assertEqual(20, rc, salida)
        self.assertIn("lectores distintos", salida)
        rc, salida = corre("--slug", "sin-forma", path="/usr/bin:/bin")
        self.assertEqual(20, rc, salida)

    def test_sin_gh_el_censo_por_api_es_no_medido(self) -> None:
        rc, salida = corre("--slug", "alexisromtz-lab/merge-lattice-governor")
        self.assertEqual(2, rc, salida)
        self.assertIn("NO_MEDIDO", salida)


class NamespaceVacioNoEsIgnorancia(unittest.TestCase):
    """`git/refs/tags` da 404 por lista vacía: sin segunda sonda se pierden 15 repos.

    El lector no se ejercita con red: se sustituye `_gh` y se mide la frontera.
    """

    def setUp(self) -> None:
        self._gh_original = CENSO._gh

    def tearDown(self) -> None:
        CENSO._gh = self._gh_original

    def _api(self, respuestas: dict[str, tuple[int, str]]) -> None:
        def _gh(*args: str) -> tuple[int, str]:
            ruta = next((a for a in args if a.startswith("repos/")), "")
            return respuestas.get(ruta, (1, "gh: Not Found (HTTP 404)"))

        CENSO._gh = _gh

    def test_un_repositorio_sin_etiquetas_es_un_cero_medido(self) -> None:
        self._api({
            "repos/o/vacio/git/refs/tags": (1, "gh: Not Found (HTTP 404)"),
            "repos/o/vacio/releases": (0, "[]"),
            "repos/o/vacio": (0, "o/vacio"),
        })
        informe = CENSO.auditar_slug("o/vacio")
        self.assertEqual([], informe["sin_medir"])
        self.assertEqual(0, informe["refs"])
        self.assertEqual(0, CENSO.resumir([informe], False))

    def test_un_repositorio_ajeno_sigue_siendo_no_medido(self) -> None:
        self._api({"repos/o/fantasma/releases": (0, "[]")})
        informe = CENSO.auditar_slug("o/fantasma")
        self.assertTrue(informe["sin_medir"])
        self.assertEqual(2, CENSO.resumir([informe], False))

    def test_sin_red_el_404_no_se_degrada_a_cero(self) -> None:
        self._api({
            "repos/o/sordo/git/refs/tags": (1, "gh: Not Found (HTTP 404)"),
            "repos/o/sordo": (1, "dial tcp: lookup api.github.com: no such host"),
        })
        informe = CENSO.auditar_slug("o/sordo")
        self.assertTrue(informe["sin_medir"])
        self.assertEqual(2, CENSO.resumir([informe], False))


class AnotacionVaciaNoAcredita(unittest.TestCase):
    """El tipo `tag` promete fecha propia; abrir el objeto mide si la guardó dentro.

    Medido el 28-Nov-2026: `defecto_de_tipo` se detenía en el tipo, así que un
    `git tag -a -m ""` —objeto anotado, contenido vacío— habría cerrado el censo
    en verde. La anotada compra dos cosas, el motivo del corte y su sello, y
    ninguna de las dos se lee en el tipo.
    """

    SHA = "a" * 40
    COMMIT = "b" * 40

    def setUp(self) -> None:
        self._gh_original = CENSO._gh

    def tearDown(self) -> None:
        CENSO._gh = self._gh_original

    def _api(self, respuestas: dict[str, tuple[int, str]]) -> None:
        def _gh(*args: str) -> tuple[int, str]:
            ruta = next((a for a in args if a.startswith("repos/")), "")
            return respuestas.get(ruta, (1, "gh: Not Found (HTTP 404)"))

        CENSO._gh = _gh

    def _ref_anotada(self) -> tuple[int, str]:
        return 0, json.dumps([{
            "ref": "refs/tags/v1.0.0",
            "object": {"type": "tag", "sha": self.SHA},
        }])

    def test_una_anotada_con_mensaje_y_sello_cierra_en_verde(self) -> None:
        self._api({
            "repos/o/sano/git/refs/tags": self._ref_anotada(),
            "repos/o/sano/git/tags/" + self.SHA: (0, json.dumps({
                "sha": self.COMMIT, "mensaje": "v1.0.0", "sello": "2026-11-28T12:00:00Z",
            })),
            "repos/o/sano/releases": (0, "[]"),
        })
        informe = CENSO.auditar_slug("o/sano")
        self.assertEqual([], informe["anomalias"])
        self.assertEqual([], informe["sin_medir"])
        self.assertEqual(0, CENSO.resumir([informe], False))

    def test_una_anotacion_sin_mensaje_ni_sello_no_pasa(self) -> None:
        self._api({
            "repos/o/vacio/git/refs/tags": self._ref_anotada(),
            "repos/o/vacio/git/tags/" + self.SHA: (0, json.dumps({
                "sha": self.COMMIT, "mensaje": "", "sello": "",
            })),
            "repos/o/vacio/releases": (0, "[]"),
        })
        informe = CENSO.auditar_slug("o/vacio")
        self.assertEqual(0, CENSO.resumir([informe], False))
        self.assertEqual(1, CENSO.resumir([informe], False, estricto=True))
        self.assertTrue(
            any("anotación vacía" in a["detalle"] for a in informe["convencion"]),
            informe["convencion"],
        )

    def test_una_anotacion_ilegible_sigue_siendo_no_medido(self) -> None:
        self._api({
            "repos/o/mudo/git/refs/tags": self._ref_anotada(),
            "repos/o/mudo/releases": (0, "[]"),
        })
        informe = CENSO.auditar_slug("o/mudo")
        self.assertEqual(2, CENSO.resumir([informe], False))
        self.assertTrue(any("no se pudo abrir" in m for m in informe["sin_medir"]))


class RamaBorradaNoEsDivergencia(unittest.TestCase):
    """Un 404 en `compare` no es un veredicto sobre la rama: es que no hay rama.

    Medido el 28-Nov-2026 sobre `explodinggradients/ragas`: su release `v0.1.21`
    fija `target_commitish = "v0.1"`, y esa rama fue borrada. La primera versión
    del lector publicaba el fallo de medición como «la rama no contiene el commit
    de la etiqueta», es decir, fabricaba con su propia ceguera un defecto del
    sujeto. Son dos hechos distintos y el censo tiene que nombrarlos distinto:
    la rama que no existe es un defecto medido (RC 1), la llamada rota es
    ignorancia (RC 2) y ninguna de las dos se lee como divergencia.
    """

    SHA = "a" * 40
    COMMIT = "b" * 40

    def setUp(self) -> None:
        self._gh_original = CENSO._gh

    def tearDown(self) -> None:
        CENSO._gh = self._gh_original

    def _sujeto(self, compare: tuple[int, str]) -> dict:
        respuestas = {
            "repos/o/ragas/git/refs/tags": (0, json.dumps([{
                "ref": "refs/tags/v0.1.21",
                "object": {"type": "tag", "sha": self.SHA},
            }])),
            "repos/o/ragas/git/tags/" + self.SHA: (0, json.dumps({
                "sha": self.COMMIT, "mensaje": "v0.1.21", "sello": "2026-11-28T12:00:00Z",
            })),
            "repos/o/ragas/releases": (0, json.dumps([{
                "tag_name": "v0.1.21", "target_commitish": "v0.1", "draft": False,
            }])),
            f"repos/o/ragas/compare/{self.COMMIT}...v0.1": compare,
        }

        def _gh(*args: str) -> tuple[int, str]:
            ruta = next((a for a in args if a.startswith("repos/")), "")
            return respuestas.get(ruta, (1, "gh: Not Found (HTTP 404)"))

        CENSO._gh = _gh
        return CENSO.auditar_slug("o/ragas")

    def test_una_rama_borrada_es_un_defecto_nombrado(self) -> None:
        informe = self._sujeto((1, "gh: Branch not found (HTTP 404)"))
        detalles = " ".join(a["detalle"] for a in informe["convencion"])
        self.assertIn("ya no existe", detalles, informe["convencion"])
        self.assertNotIn("no contiene", detalles, "un 404 no dictamina sobre el contenido")
        self.assertEqual([], informe["sin_medir"])
        self.assertEqual(0, CENSO.resumir([informe], False))
        self.assertEqual(1, CENSO.resumir([informe], False, estricto=True))

    def test_una_rama_que_no_se_deja_comparar_es_no_medido(self) -> None:
        informe = self._sujeto((1, "gh: dial tcp: i/o timeout"))
        self.assertEqual([], informe["anomalias"] + informe["convencion"],
                         "la red rota no es un defecto del sujeto")
        self.assertTrue(any("no se pudo medir" in m for m in informe["sin_medir"]))
        self.assertEqual(2, CENSO.resumir([informe], False))


class ConvencionNoEsIntegridad(unittest.TestCase):
    """Un objeto que miente y un objeto que no sigue la costumbre no comparten contador.

    Medido el 28-Nov-2026 saliendo del portafolio propio: 145 «anomalías» en tres
    repositorios ajenos de primer nivel y cero de ellas eran un objeto roto. La
    exacta ligera, la anotación vacía y la rama que el release nombra son nuestra
    costumbre; el release que no resuelve o que fija otro commit es un defecto del
    sujeto. Si las dos se suman, el instrumento sale a la calle reprobando a quien
    no firmó, y una puerta que reprueba a todos deja de medir.
    """

    SHA = "a" * 40
    COMMIT = "b" * 40

    def setUp(self) -> None:
        self._gh_original = CENSO._gh

    def tearDown(self) -> None:
        CENSO._gh = self._gh_original

    def _api(self, respuestas: dict[str, tuple[int, str]]) -> dict:
        def _gh(*args: str) -> tuple[int, str]:
            ruta = next((a for a in args if a.startswith("repos/")), "")
            return respuestas.get(ruta, (1, "gh: Not Found (HTTP 404)"))

        CENSO._gh = _gh
        return CENSO.auditar_slug("o/sujeto")

    def _ref(self, tipo: str, escribible: bool = True) -> tuple[int, str]:
        return 0, json.dumps([{
            "ref": "refs/tags/v1.0.0", "object": {"type": tipo, "sha": self.SHA},
        }])

    def test_la_exacta_ligera_ajena_se_publica_y_no_reprueba(self) -> None:
        informe = self._api({
            "repos/o/sujeto/git/refs/tags": self._ref("commit"),
            "repos/o/sujeto/releases": (0, "[]"),
        })
        self.assertEqual([], informe["anomalias"], "una ligera no es un objeto roto")
        self.assertEqual(["v1.0.0"], [a["etiqueta"] for a in informe["convencion"]])
        self.assertEqual(0, CENSO.resumir([informe], False))
        self.assertEqual(1, CENSO.resumir([informe], False, estricto=True))

    def test_el_release_sin_etiqueta_reprueba_sin_estricto(self) -> None:
        informe = self._api({
            "repos/o/sujeto/git/refs/tags": (0, "[]"),
            "repos/o/sujeto/releases": (0, json.dumps([{
                "tag_name": "v9.9.9", "target_commitish": "main", "draft": False,
            }])),
        })
        self.assertEqual(["release"], [a["clase"] for a in informe["anomalias"]])
        self.assertEqual([], informe["convencion"])
        self.assertEqual(1, CENSO.resumir([informe], False))

    def test_el_release_que_fija_otro_commit_reprueba_sin_estricto(self) -> None:
        informe = self._api({
            "repos/o/sujeto/git/refs/tags": self._ref("tag"),
            "repos/o/sujeto/git/tags/" + self.SHA: (0, json.dumps({
                "sha": self.COMMIT, "mensaje": "v1.0.0", "sello": "2026-11-28T12:00:00Z",
            })),
            "repos/o/sujeto/releases": (0, json.dumps([{
                "tag_name": "v1.0.0", "target_commitish": "c" * 40, "draft": False,
            }])),
        })
        self.assertEqual(["release"], [a["clase"] for a in informe["anomalias"]])
        self.assertIn("bbbbbbb", informe["anomalias"][0]["detalle"])
        self.assertEqual(1, CENSO.resumir([informe], False))

    def test_el_json_publica_los_dos_contadores_y_el_modo(self) -> None:
        informe = self._api({
            "repos/o/sujeto/git/refs/tags": self._ref("commit"),
            "repos/o/sujeto/releases": (0, "[]"),
        })
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            CENSO.resumir([informe], True)
        cuerpo = json.loads(salida.getvalue())
        self.assertEqual(["v1.0.0"], [a["etiqueta"] for a in cuerpo["convencion"]])
        self.assertEqual([], cuerpo["anomalias"], "sin --estricto no hay defecto que publicar")
        self.assertFalse(cuerpo["estricto"])
        self.assertEqual(0, cuerpo["rc"])


class SoloIntegridadNoPreguntaPorLaRama(unittest.TestCase):
    """El eje que cuesta es el que se puede no preguntar —siempre que se declare.

    Medido el 28-Nov-2026: `tenstorrent/tt-metal` tardó 7m51s con 189 releases, y el
    coste es `O(#releases)` porque cada uno pide un `compare`. Un censo externo que
    quiera cubrir muchos sujetos no puede pagar eso por convención: el eje de
    integridad —release que no resuelve, release que fija otro commit— se cierra sin
    preguntar una sola rama. Lo que no se pregunta se cuenta y se publica.
    """

    SHA = "a" * 40
    COMMIT = "b" * 40

    def setUp(self) -> None:
        self._gh_original = CENSO._gh
        self.preguntas: list[str] = []

    def tearDown(self) -> None:
        CENSO._gh = self._gh_original

    def _api(self, releases: list[dict]) -> dict:
        respuestas = {
            "repos/o/sujeto/git/refs/tags": (0, json.dumps([{
                "ref": "refs/tags/v1.0.0",
                "object": {"type": "tag", "sha": self.SHA},
            }])),
            "repos/o/sujeto/git/tags/" + self.SHA: (0, json.dumps({
                "sha": self.COMMIT, "mensaje": "v1.0.0", "sello": "2026-11-28T12:00:00Z",
            })),
            "repos/o/sujeto/releases": (0, json.dumps(releases)),
        }

        def _gh(*args: str) -> tuple[int, str]:
            ruta = next((a for a in args if a.startswith("repos/")), "")
            self.preguntas.append(ruta)
            return respuestas.get(ruta, (1, "gh: Not Found (HTTP 404)"))

        CENSO._gh = _gh
        return CENSO.auditar_slug("o/sujeto", solo_integridad=True)

    def test_no_se_pregunta_por_la_rama_y_se_declara(self) -> None:
        informe = self._api([{
            "tag_name": "v1.0.0", "target_commitish": "main", "draft": False,
        }])
        self.assertFalse([q for q in self.preguntas if q.startswith("repos/o/sujeto/compare")],
                         "el compare es justo lo que este modo no paga")
        self.assertEqual(1, informe["convencion_no_medida"])
        self.assertEqual([], informe["anomalias"])
        self.assertEqual(0, CENSO.resumir([informe], False))

    def test_el_release_que_fija_otro_commit_sigue_reprobando(self) -> None:
        informe = self._api([{
            "tag_name": "v1.0.0", "target_commitish": "c" * 40, "draft": False,
        }])
        self.assertEqual(["release"], [a["clase"] for a in informe["anomalias"]])
        self.assertEqual(0, informe["convencion_no_medida"])
        self.assertEqual(1, CENSO.resumir([informe], False))

    def test_sin_lector_de_api_el_recorte_no_tiene_sujeto(self) -> None:
        rc, salida = corre("--censo", "--solo-integridad")
        self.assertEqual(20, rc, salida)
        self.assertIn("no tiene releases que recortar", salida)


class LsRemoteLeeElTipoEnUnViaje(unittest.TestCase):
    """El tipo de una etiqueta se lee del protocolo, no de una llamada por ref.

    Medido el 28-Nov-2026: `tenstorrent/tt-metal` —2 845 refs— por API no
    terminaba a los 1 253 s; `git ls-remote` devuelve las 2 845 en 1,4 s. (La
    cifra de un sujeto pequeño mide la red y no el lector: `ragas` tardó 224,6 s
    por API en un censo del mismo día y 2,11 s re-medido después.) La ref pelada
    `<etiqueta>^{}` existe sólo cuando la
    etiqueta es un objeto `tag`, así que una salida de `ls-remote` contiene el
    mismo par tipo/commit que el censo por API. Lo que no contiene es el
    contenido de la anotación: ese modo lo declara en `ANOTACIONES_NO_ABIERTAS`.
    """

    def setUp(self) -> None:
        self._run_original = CENSO.subprocess.run
        self._gh_original = CENSO._gh

    def tearDown(self) -> None:
        CENSO.subprocess.run = self._run_original
        CENSO._gh = self._gh_original

    def _ls_remote(self, stdout: str, returncode: int = 0, stderr: str = "") -> None:
        def _run(*args, **kwargs):
            return subprocess.CompletedProcess(args, returncode, stdout, stderr)

        CENSO.subprocess.run = _run

    def test_la_ref_pelada_distingue_anotada_de_ligera(self) -> None:
        self._ls_remote(
            "a" * 40 + "\trefs/tags/v1.0.0\n"
            + "b" * 40 + "\trefs/tags/v1.0.0^{}\n"
            + "c" * 40 + "\trefs/tags/v2.0.0\n"
            + "d" * 40 + "\trefs/tags-retirados/v0.1.1\n"
            + "e" * 40 + "\trefs/tags/v\n"
        )
        medidos, error = CENSO.refs_por_ls_remote("o/r")
        self.assertEqual("", error)
        self.assertEqual({"v1.0.0": ("tag", "b" * 40),
                          "v2.0.0": ("commit", "c" * 40),
                          "v": ("commit", "e" * 40)}, medidos)
        self.assertNotIn("v0.1.1", medidos, "un ref retirado no es una etiqueta viva")

    def test_un_ls_remote_que_falla_es_no_medido(self) -> None:
        self._ls_remote("", returncode=128, stderr="fatal: could not read from remote")
        self.assertEqual((None, "git ls-remote falló: fatal: could not read from remote"),
                         CENSO.refs_por_ls_remote("o/r"))

    def test_el_modo_reducido_declara_lo_que_no_abre(self) -> None:
        self._ls_remote("a" * 40 + "\trefs/tags/v1.0.0\n" + "b" * 40 + "\trefs/tags/v1.0.0^{}\n")
        publicados = (0, "[]")

        def _gh(*args: str) -> tuple[int, str]:
            return publicados if any(a.endswith("/releases") for a in args) else (1, "HTTP 404")

        CENSO._gh = _gh
        informe = CENSO.auditar_slug("o/r", True)
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            CENSO.resumir([informe], False)
        self.assertEqual(1, informe["anotaciones_no_abiertas"])
        self.assertEqual([], informe["anomalias"])
        self.assertIn("ANOTACIONES_NO_ABIERTAS=1", salida.getvalue())


class DireccionDeLaDeriva(unittest.TestCase):
    """Saber que hay dos commits no dice cuál de los dos es el viejo.

    Medido el 28-Nov-2026 sobre `BerriAI/litellm`: 620 de 1 604 releases publican un
    `target_commitish` distinto del commit que su etiqueta resuelve. Con el eje pedido, 619
    se resuelven —413 con la etiqueta por detrás del destino del release, 169 divergidas y
    37 con el release por detrás de su etiqueta— y 1 se declara `NO_MEDIDO`. El `compare`
    se paga **por deriva**, no por release: el sujeto limpio no pregunta nada, y lo que no
    se puede preguntar se declara.

    La clase nombra quién es el viejo, y el número es el del campo que le toca: `behind`
    con `ahead_by=0` tiene que publicar `behind_by`, no el cero de al lado.
    """

    SHA = "a" * 40
    COMMIT = "b" * 40
    OTRO = "c" * 40

    def setUp(self) -> None:
        self._gh_original = CENSO._gh
        self.preguntas: list[str] = []

    def tearDown(self) -> None:
        CENSO._gh = self._gh_original

    def _api(self, releases: list[dict], compare: tuple[int, str]) -> dict:
        respuestas = {
            "repos/o/sujeto/git/refs/tags": (0, json.dumps([{
                "ref": "refs/tags/v1.0.0",
                "object": {"type": "tag", "sha": self.SHA},
            }])),
            "repos/o/sujeto/git/tags/" + self.SHA: (0, json.dumps({
                "sha": self.COMMIT, "mensaje": "v1.0.0", "sello": "2026-11-28T12:00:00Z",
            })),
            "repos/o/sujeto/releases": (0, json.dumps(releases)),
            f"repos/o/sujeto/compare/{self.OTRO}...{self.COMMIT}": compare,
        }

        def _gh(*args: str) -> tuple[int, str]:
            ruta = next((a for a in args if a.startswith("repos/")), "")
            self.preguntas.append(ruta)
            return respuestas.get(ruta, (1, "gh: Not Found (HTTP 404)"))

        CENSO._gh = _gh
        return CENSO.auditar_slug("o/sujeto", solo_integridad=True, direccion=True)

    def _deriva(self) -> list[dict]:
        return [{"tag_name": "v1.0.0", "target_commitish": self.OTRO, "draft": False}]

    def test_el_sujeto_limpio_no_paga_la_pregunta(self) -> None:
        informe = self._api(
            [{"tag_name": "v1.0.0", "target_commitish": self.COMMIT, "draft": False}],
            compare=(0, "identical 0 0"),
        )
        self.assertFalse([q for q in self.preguntas if "/compare/" in q])
        self.assertEqual({}, informe["direcciones"])
        self.assertEqual(0, CENSO.resumir([informe], False))

    def test_la_etiqueta_por_detras_es_la_vieja(self) -> None:
        """`behind` describe la etiqueta, no el release, y cuenta `behind_by`."""
        informe = self._api(self._deriva(), compare=(0, "behind 0 5"))
        self.assertEqual({"etiqueta_vieja": 1}, informe["direcciones"])
        detalle = informe["anomalias"][0]["detalle"]
        self.assertIn("la etiqueta va 5 commit(s) por detrás", detalle)
        self.assertNotIn("la etiqueta va 0 commit(s)", detalle)
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            self.assertEqual(1, CENSO.resumir([informe], False))
        self.assertIn("DIRECCION=etiqueta_vieja:1", salida.getvalue())

    def test_el_release_por_detras_es_el_archivo_viejo(self) -> None:
        informe = self._api(self._deriva(), compare=(0, "ahead 3 0"))
        self.assertEqual({"release_viejo": 1}, informe["direcciones"])
        self.assertIn(
            "el release declara un destino 3 commit(s) por detrás",
            informe["anomalias"][0]["detalle"],
        )

    def test_divergida_no_se_lee_como_obsoleta(self) -> None:
        informe = self._api(self._deriva(), compare=(0, "diverged 4 205"))
        self.assertEqual({"divergido": 1}, informe["direcciones"])
        self.assertIn("linajes divergidos", informe["anomalias"][0]["detalle"])

    def test_sin_compare_la_deriva_sigue_pero_la_direccion_se_declara(self) -> None:
        informe = self._api(self._deriva(), compare=(1, "gh: Not Found (HTTP 404)"))
        self.assertEqual({}, informe["direcciones"])
        self.assertEqual(["release"], [a["clase"] for a in informe["anomalias"]])
        self.assertTrue(
            [s for s in informe["sin_medir"] if "dirección de la deriva" in s],
            "un 404 no dictamina: se declara lo que no se pudo medir",
        )
        self.assertEqual(1, CENSO.resumir([informe], False))

    def test_sin_lector_de_api_la_direccion_no_tiene_sujeto(self) -> None:
        rc, salida = corre("--censo", "--direccion")
        self.assertEqual(20, rc, salida)


class FlujoReutilizable(unittest.TestCase):
    """La Action de tres líneas tiene que arrastrar las etiquetas y el lector."""

    def test_el_flujo_declara_su_contrato_con_tags(self) -> None:
        texto = FLUJO.read_text(encoding="utf-8")
        for pieza in (
            "workflow_call",
            f"@v{__version__}",
            f"default: v{__version__}",
            "fetch-depth: 0",
            "fetch-tags: true",
            "+refs/tags/*:refs/tags/*",
            "--censo",
            "--slug",
            "--owner",
        ):
            with self.subTest(pieza=pieza):
                self.assertIn(pieza, texto)

    def test_el_default_mide_el_objeto_publicado(self) -> None:
        """Un workspace de checkout no contiene el objeto publicado: el default es `slug`."""
        texto = FLUJO.read_text(encoding="utf-8")
        self.assertIn("default: slug", texto)
        self.assertIn("${{ inputs.sujeto || github.repository }}", texto)
        self.assertNotIn("default: arbol", texto)

    def test_el_ci_de_este_repositorio_corre_el_censo(self) -> None:
        texto = CI.read_text(encoding="utf-8")
        self.assertIn('--slug "${GITHUB_REPOSITORY}"', texto)
        self.assertIn("GH_TOKEN: ${{ github.token }}", texto)
        # El árbol del runner no es el archivo publicado: medirlo mide al observador.
        self.assertNotIn("verificar_etiqueta.py --censo", texto)

    def test_publicar_trae_el_objeto_antes_de_juzgarlo(self) -> None:
        """`actions/checkout` repone la etiqueta ligera; el fetch --force previo la real."""
        texto = PUBLICAR.read_text(encoding="utf-8")
        self.assertIn("fetch-tags: true", texto)
        traer = texto.index("+refs/tags/${GITHUB_REF_NAME}:refs/tags/${GITHUB_REF_NAME}")
        juzgar = texto.index('verificar_etiqueta.py "${GITHUB_REF_NAME}"')
        self.assertLess(traer, juzgar, "la guarda mide antes de que el objeto llegue")


# --------------------------------------------------------------- frontera PyPI
#
# Certificado Fulcio **real**, congelado de ``pydantic 2.12.0``
# (``pydantic-2.12.0-py3-none-any.whl``, medido el 28-Nov-2026). Un fixture
# fabricado con la forma que espera el parser sólo probaría que el parser hace
# lo que se le dijo; este objeto dice lo que decía el original —commit
# ``a7928e69…`` sobre ``refs/tags/v2.12.0``— y por eso puede refutarlo.
CERTIFICADO_FULCIO = (
    "MIIGmjCCBiGgAwIBAgIUZuVdziO1lxuiqY3JgCs1okDqe8swCgYIKoZIzj0EAwMwNzEVMBMGA1UEChMMc2lnc3Rv"
    "cmUuZGV2MR4wHAYDVQQDExVzaWdzdG9yZS1pbnRlcm1lZGlhdGUwHhcNMjUxMDA3MTU1NzU5WhcNMjUxMDA3MTYw"
    "NzU5WjAAMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEP9p5kAQaUERBrkrxA0QTmnQiVgkORod/Mj8jHg7+Gp/P"
    "J2seKTbtjg/rgEs0mP+whw4JMf9kKQlZLJ9J/XTeZKOCBUAwggU8MA4GA1UdDwEB/wQEAwIHgDATBgNVHSUEDDAK"
    "BggrBgEFBQcDAzAdBgNVHQ4EFgQUHwJAuyZbALrl3XB2NRO41YrzuIkwHwYDVR0jBBgwFoAU39Ppz1YkEZb5qNjp"
    "KFWixi4YZD8wXQYDVR0RAQH/BFMwUYZPaHR0cHM6Ly9naXRodWIuY29tL3B5ZGFudGljL3B5ZGFudGljLy5naXRo"
    "dWIvd29ya2Zsb3dzL2NpLnltbEByZWZzL3RhZ3MvdjIuMTIuMDA5BgorBgEEAYO/MAEBBCtodHRwczovL3Rva2Vu"
    "LmFjdGlvbnMuZ2l0aHVidXNlcmNvbnRlbnQuY29tMBIGCisGAQQBg78wAQIEBHB1c2gwNgYKKwYBBAGDvzABAwQo"
    "YTc5MjhlNjkyZTVhNzg0MWM0Mzc5ZDFhZjFmZDM3OTY2OTQxZGFkZTAQBgorBgEEAYO/MAEEBAJDSTAfBgorBgEE"
    "AYO/MAEFBBFweWRhbnRpYy9weWRhbnRpYzAfBgorBgEEAYO/MAEGBBFyZWZzL3RhZ3MvdjIuMTIuMDA7BgorBgEE"
    "AYO/MAEIBC0MK2h0dHBzOi8vdG9rZW4uYWN0aW9ucy5naXRodWJ1c2VyY29udGVudC5jb20wXwYKKwYBBAGDvzAB"
    "CQRRDE9odHRwczovL2dpdGh1Yi5jb20vcHlkYW50aWMvcHlkYW50aWMvLmdpdGh1Yi93b3JrZmxvd3MvY2kueW1s"
    "QHJlZnMvdGFncy92Mi4xMi4wMDgGCisGAQQBg78wAQoEKgwoYTc5MjhlNjkyZTVhNzg0MWM0Mzc5ZDFhZjFmZDM3"
    "OTY2OTQxZGFkZTAdBgorBgEEAYO/MAELBA8MDWdpdGh1Yi1ob3N0ZWQwNAYKKwYBBAGDvzABDAQmDCRodHRwczov"
    "L2dpdGh1Yi5jb20vcHlkYW50aWMvcHlkYW50aWMwOAYKKwYBBAGDvzABDQQqDChhNzkyOGU2OTJlNWE3ODQxYzQz"
    "NzlkMWFmMWZkMzc5NjY5NDFkYWRlMCEGCisGAQQBg78wAQ4EEwwRcmVmcy90YWdzL3YyLjEyLjAwGAYKKwYBBAGD"
    "vzABDwQKDAg5MDE5NDYxNjArBgorBgEEAYO/MAEQBB0MG2h0dHBzOi8vZ2l0aHViLmNvbS9weWRhbnRpYzAZBgor"
    "BgEEAYO/MAERBAsMCTExMDgxODQxNTBfBgorBgEEAYO/MAESBFEMT2h0dHBzOi8vZ2l0aHViLmNvbS9weWRhbnRp"
    "Yy9weWRhbnRpYy8uZ2l0aHViL3dvcmtmbG93cy9jaS55bWxAcmVmcy90YWdzL3YyLjEyLjAwOAYKKwYBBAGDvzAB"
    "EwQqDChhNzkyOGU2OTJlNWE3ODQxYzQzNzlkMWFmMWZkMzc5NjY5NDFkYWRlMBQGCisGAQQBg78wARQEBgwEcHVz"
    "aDBYBgorBgEEAYO/MAEVBEoMSGh0dHBzOi8vZ2l0aHViLmNvbS9weWRhbnRpYy9weWRhbnRpYy9hY3Rpb25zL3J1"
    "bnMvMTgzMTgyMTU4NzgvYXR0ZW1wdHMvMTAWBgorBgEEAYO/MAEWBAgMBnB1YmxpYzCBiwYKKwYBBAHWeQIEAgR9"
    "BHsAeQB3AN09MGrGxxEyYxkeHJlnNwKiSl643jyt/4eKcoAvKe6OAAABmb9k0xIAAAQDAEgwRgIhAKrtn+NrjoUe"
    "l2LO/9CfNkWx5m3PeEVzWizuAvmcxo85AiEAq5XdwfCvo/ZfAtzeMDmf0M0jJE6uIC67EBRGiYBjA4AwCgYIKoZI"
    "zj0EAwMDZwAwZAIwFxeKc8fisvYSahjI8lLxTrc4u54a3H3Ie0pp0lwNKiy/beVhwRWkZ4+ZndvW43muAjBN/nxP"
    "C0oj3qcK2oYc3ZLmMqsJ7lJtUcZ8S466xHaryHIW2Zp3T/ebUx6+olKl7As="
)

SHA256_DE_LA_RUEDA = "f6a1da352d42790537e95e83a8bdfb91c7efbae63ffd0b86fa823899e807116f"
COMMIT_ATESTADO = "a7928e692e5a7841c4379d1af1fd37966941dade"
REF_ATESTADA = "refs/tags/v2.12.0"


def _provenance(certificado: str = CERTIFICADO_FULCIO,
                sha256: str = SHA256_DE_LA_RUEDA,
                repositorio: str = "pydantic/pydantic") -> dict:
    declaracion = {
        "_type": "https://in-toto.io/Statement/v1",
        "subject": [{"name": "pydantic-2.12.0-py3-none-any.whl",
                     "digest": {"sha256": sha256}}],
        "predicateType": "https://docs.pypi.org/attestations/publish/v1",
        "predicate": None,
    }
    return {
        "version": 1,
        "attestation_bundles": [{
            "publisher": {"kind": "GitHub", "repository": repositorio,
                          "workflow": "ci.yml", "environment": "release"},
            "attestations": [{
                "version": 1,
                "envelope": {
                    "statement": base64.b64encode(
                        json.dumps(declaracion).encode()).decode(),
                    "signature": "",
                },
                "verification_material": {"certificate": certificado,
                                          "transparency_entries": []},
            }],
        }],
    }


class FronteraPyPI(unittest.TestCase):
    """El commit que PyPI atesta tiene que ser el que fija la etiqueta de su repo.

    La atestación de publicación (PEP 740) lleva en su certificado Fulcio dos
    datos que ningún verificador del mercado cruza contra el repositorio: el
    commit desde el que se construyó el artefacto y la ref sobre la que corrió el
    workflow. Con eso el invariante de este repositorio se mide un eslabón más
    afuera —fuente, release, rueda— sin clonar y sin token.
    """

    def setUp(self) -> None:
        self._http = CENSO._http_json
        self._etiquetas_original = CENSO._commits_de_etiquetas

    def tearDown(self) -> None:
        CENSO._http_json = self._http
        CENSO._commits_de_etiquetas = self._etiquetas_original

    def _etiquetas(self, medidos, causa: str = "") -> None:
        CENSO._commits_de_etiquetas = lambda slug, patron: (medidos, causa)

    def _corre(self, *argv: str) -> tuple[int, str]:
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(io.StringIO()):
            rc = CENSO.main(list(argv))
        return rc, salida.getvalue()

    def test_el_certificado_real_da_commit_ref_y_sujeto(self) -> None:
        atestacion, causa = CENSO._atestacion_de(_provenance())
        self.assertEqual("", causa)
        self.assertEqual(COMMIT_ATESTADO, atestacion["commit"])
        self.assertEqual(REF_ATESTADA, atestacion["ref"])
        self.assertEqual("pydantic/pydantic", atestacion["repo"])
        self.assertEqual(SHA256_DE_LA_RUEDA, atestacion["sha256"])

    def test_los_dos_juegos_del_certificado_tienen_que_coincidir(self) -> None:
        """Fabricado a propósito: un certificado real no discrepa consigo mismo.

        El certificado publica el commit dos veces —``.1.13`` y el heredado
        ``.1.3``—; si los dos juegos se separan, el lector no elige uno.
        """
        def con(oid: str, valor: str) -> bytes:
            cuerpo = valor.encode()
            return (CENSO._oid_en_der(oid) + b"\x04" + bytes([len(cuerpo) + 2])
                    + b"\x0c" + bytes([len(cuerpo)]) + cuerpo)

        der = (con(CENSO._OID_COMMIT, COMMIT_ATESTADO)
               + con(CENSO._OID_COMMIT_LEGADO, "b" * 40))
        atestacion, causa = CENSO._atestacion_de(
            _provenance(base64.b64encode(der).decode()))
        self.assertIsNone(atestacion)
        self.assertIn("dos commits distintos", causa)

    def test_la_atestacion_que_coincide_no_reprueba(self) -> None:
        self._etiquetas({"v2.12.0": COMMIT_ATESTADO})
        clase, detalle = CENSO.paridad_de_atestacion(
            "pydantic/pydantic", REF_ATESTADA, COMMIT_ATESTADO)
        self.assertEqual("ATESTADO_COINCIDE", clase, detalle)

    def test_la_etiqueta_que_desmiente_a_la_atestacion_reprueba(self) -> None:
        self._etiquetas({"v2.12.0": "b" * 40})
        clase, detalle = CENSO.paridad_de_atestacion(
            "pydantic/pydantic", REF_ATESTADA, COMMIT_ATESTADO)
        self.assertEqual("DERIVA_ATESTACION", clase, detalle)
        self.assertIn(COMMIT_ATESTADO[:12], detalle)
        self.assertIn("b" * 12, detalle)
        informe = {"repo": "pypi:x", "version": "1", "clase": clase, "detalle": detalle}
        self.assertEqual(1, CENSO.resumir_pypi([informe], False))
        self.assertEqual(1, CENSO.resumir_pypi([informe], False, estricto=True))

    def test_la_ref_que_no_existe_tampoco_es_paridad(self) -> None:
        self._etiquetas({"v2.12.1": COMMIT_ATESTADO})
        clase, detalle = CENSO.paridad_de_atestacion(
            "pydantic/pydantic", REF_ATESTADA, COMMIT_ATESTADO)
        self.assertEqual("REF_NO_RESUELVE", clase, detalle)
        self.assertIn("no existe", detalle)

    def test_rama_que_cae_en_una_etiqueta_esta_anclada(self) -> None:
        # Medido en pytest 9.2.0: el workflow corrió sobre release-9.2.0 y su
        # commit es exactamente el de refs/tags/9.2.0. No es defecto.
        self._etiquetas({"9.2.0": "e" * 40})
        clase, detalle = CENSO.paridad_de_atestacion(
            "pytest-dev/pytest", "refs/heads/release-9.2.0", "e" * 40)
        self.assertEqual("COINCIDE_POR_TAG", clase, detalle)
        self.assertIn("9.2.0", detalle)

    def test_rama_sin_etiqueta_es_debil_y_solo_reprueba_si_se_exige(self) -> None:
        self._etiquetas({"v1.0.0": "f" * 40})
        clase, detalle = CENSO.paridad_de_atestacion(
            "pyca/cryptography", "refs/heads/main", "a" * 40)
        self.assertEqual("REF_DE_RAMA", clase, detalle)
        informe = {"repo": "pypi:cryptography", "version": "50.0.2",
                   "clase": clase, "detalle": detalle}
        self.assertEqual(0, CENSO.resumir_pypi([informe], False))
        self.assertEqual(1, CENSO.resumir_pypi([informe], False, estricto=True))

    def test_un_ls_remote_que_falla_no_es_divergencia(self) -> None:
        self._etiquetas(None, "git ls-remote no ejecutable")
        clase, detalle = CENSO.paridad_de_atestacion(
            "pydantic/pydantic", REF_ATESTADA, COMMIT_ATESTADO)
        self.assertEqual("NO_MEDIDO", clase, detalle)

    def test_un_repositorio_ausente_es_cero_medido_y_no_red_caida(self) -> None:
        """Medido el 28-Nov-2026: `litellm 1.111.0` atesta desde `BerriAI/project-releaser` (404).

        Un `repository not found` no es ignorancia: el repositorio no está. Si se
        declarara `NO_MEDIDO`, el RC 2 diría «no lo miré» sobre algo que sí se miró.
        """
        self._etiquetas(None, "repositorio atestado ausente: fatal: repository "
                              "'https://github.com/BerriAI/project-releaser/' not found")
        clase, detalle = CENSO.paridad_de_atestacion(
            "BerriAI/project-releaser", "refs/heads/main", COMMIT_ATESTADO)
        self.assertEqual("REPO_NO_RESUELVE", clase, detalle)
        self.assertIn("no resuelve públicamente", detalle)

        informe = {"repo": "pypi:x", "version": "1.0", "archivo": "x.whl",
                   "clase": "REPO_NO_RESUELVE", "detalle": detalle}
        self.assertEqual(0, CENSO.resumir_pypi([informe], como_json=False), "no reprueba")
        self.assertEqual(1, CENSO.resumir_pypi([informe], como_json=False, estricto=True))

    def test_el_texto_del_fallo_decide_si_falta_el_repositorio(self) -> None:
        """El lector no adivina por el RC: `git` dice lo mismo con 128 en los dos casos."""
        original = CENSO.subprocess.run

        def _corre_con(stderr: str):
            CENSO.subprocess.run = lambda *a, **k: type(
                "R", (), {"returncode": 128, "stdout": "", "stderr": stderr})()
            return CENSO._commits_de_etiquetas("a/b", "refs/tags/v1")

        try:
            medidos, causa = _corre_con(
                "remote: Repository not found.\nfatal: repository 'https://github.com/a/b/' "
                "not found\n")
            self.assertIsNone(medidos)
            self.assertTrue(causa.startswith(CENSO.CAUSA_REPO_AUSENTE), causa)

            medidos, causa = _corre_con(
                "fatal: unable to access 'https://github.com/a/b/': "
                "Could not resolve host: github.com\n")
            self.assertIsNone(medidos)
            self.assertFalse(causa.startswith(CENSO.CAUSA_REPO_AUSENTE), causa)
        finally:
            CENSO.subprocess.run = original

    def test_404_es_cero_medido_y_la_red_no(self) -> None:
        def _http(url: str):
            if "/pypi/r/1.0/json" in url:
                return 200, {"urls": [{"packagetype": "bdist_wheel",
                                       "filename": "r-1.0-py3-none-any.whl",
                                       "digests": {"sha256": SHA256_DE_LA_RUEDA}}]}, ""
            if url.endswith("/pypi/r/json"):
                return 200, {"info": {"version": "1.0"}}, ""
            return 404, None, "HTTP 404 Not Found"

        CENSO._http_json = _http
        informe = CENSO.auditar_pypi("r")
        self.assertEqual("SIN_ATESTACION", informe["clase"])
        self.assertEqual("r-1.0-py3-none-any.whl", informe["archivo"])

        CENSO._http_json = lambda url: (0, None, "URLError: sin red")
        informe = CENSO.auditar_pypi("r")
        self.assertEqual("NO_MEDIDO", informe["clase"])
        self.assertEqual(2, CENSO.resumir_pypi([informe], False))

    def test_la_atestacion_tiene_que_ser_de_este_archivo(self) -> None:
        def _http(url: str):
            if "integrity" in url:
                return 200, _provenance(), ""
            if "/pypi/r/1.0/json" in url:
                return 200, {"urls": [{"packagetype": "bdist_wheel",
                                       "filename": "r-1.0-py3-none-any.whl",
                                       "digests": {"sha256": "0" * 64}}]}, ""
            return 200, {"info": {"version": "1.0"}}, ""

        CENSO._http_json = _http
        informe = CENSO.auditar_pypi("r")
        self.assertEqual("ATESTACION_DE_OTRO_ARCHIVO", informe["clase"])
        self.assertIn("no es la atestación de este archivo", informe["detalle"])
        self.assertEqual(1, CENSO.resumir_pypi([informe], False))

    def test_pypi_es_un_lector_excluyente(self) -> None:
        rc, salida = self._corre("--pypi", "r", "--slug", "o/r")
        self.assertEqual(20, rc, salida)
        rc, salida = self._corre("--pypi", "")
        self.assertEqual(20, rc, salida)


class UniversidadDeLaAtestacion(unittest.TestCase):
    """El cero de un proyecto se mide sobre su conjunto de archivos, no sobre uno.

    Medido el 28-Nov-2026: ``vllm 0.34.0`` (0 de 2 ruedas), ``safetensors 0.8.0``
    (0 de 16) y ``uv 0.13.10`` (0 de 18) no publican atestación; una sonda de una
    sola rueda —la que el lector eligiera— habría publicado el cero del proyecto
    con la evidencia de un archivo. Peor al revés: si la universal no está
    atestada y una de plataforma sí, la sonda única declara ausencia donde hay
    atestación.
    """

    def setUp(self) -> None:
        self._http = CENSO._http_json
        self._etiquetas_original = CENSO._commits_de_etiquetas

    def tearDown(self) -> None:
        CENSO._http_json = self._http
        CENSO._commits_de_etiquetas = self._etiquetas_original

    def test_el_indice_sin_provenance_mide_la_ausencia_sobre_el_conjunto(self) -> None:
        pedidas: list[str] = []

        def _http(url: str, cabeceras=None):
            pedidas.append(url)
            if url.endswith("/pypi/r/json"):
                return 200, {"info": {"version": "1.0"}}, ""
            if "/pypi/r/1.0/json" in url:
                return 200, {"urls": [
                    {"packagetype": "bdist_wheel", "filename": "r-1.0-py3-none-any.whl",
                     "digests": {"sha256": "1" * 64}},
                    {"packagetype": "bdist_wheel",
                     "filename": "r-1.0-cp312-cp312-manylinux_2_28_x86_64.whl",
                     "digests": {"sha256": "2" * 64}}]}, ""
            if "/simple/r/" in url:
                return 200, {"files": [
                    {"filename": "r-1.0-py3-none-any.whl", "provenance": None},
                    {"filename": "r-1.0-cp312-cp312-manylinux_2_28_x86_64.whl",
                     "provenance": None}]}, ""
            raise AssertionError(f"petición no esperada: {url}")

        CENSO._http_json = _http
        informe = CENSO.auditar_pypi("r")
        self.assertEqual("SIN_ATESTACION", informe["clase"], informe["detalle"])
        self.assertIn("0 de 2 ruedas atestadas", informe["detalle"])
        self.assertFalse([u for u in pedidas if "/integrity/" in u],
                         "el índice ya dijo que no hay atestación: no se sonda")

    def test_la_rueda_atestada_gana_a_la_universal_sin_atestacion(self) -> None:
        def _http(url: str, cabeceras=None):
            if url.endswith("/pypi/r/json"):
                return 200, {"info": {"version": "1.0"}}, ""
            if "/pypi/r/1.0/json" in url:
                return 200, {"urls": [
                    {"packagetype": "bdist_wheel", "filename": "r-1.0-py3-none-any.whl",
                     "digests": {"sha256": "9" * 64}},
                    {"packagetype": "bdist_wheel",
                     "filename": "r-1.0-cp312-cp312-manylinux_2_28_x86_64.whl",
                     "digests": {"sha256": SHA256_DE_LA_RUEDA}}]}, ""
            if "/simple/r/" in url:
                return 200, {"files": [
                    {"filename": "r-1.0-py3-none-any.whl", "provenance": None},
                    {"filename": "r-1.0-cp312-cp312-manylinux_2_28_x86_64.whl",
                     "provenance":
                         "https://pypi.org/integrity/r/1.0/x/provenance"}]}, ""
            if "/integrity/" in url:
                return 200, _provenance(), ""
            raise AssertionError(f"petición no esperada: {url}")

        CENSO._http_json = _http
        CENSO._commits_de_etiquetas = lambda slug, patron: ({"v2.12.0": COMMIT_ATESTADO}, "")
        informe = CENSO.auditar_pypi("r")
        self.assertEqual("ATESTADO_COINCIDE", informe["clase"], informe["detalle"])
        self.assertEqual("r-1.0-cp312-cp312-manylinux_2_28_x86_64.whl", informe["archivo"])
        self.assertIn("1 de 2 ruedas atestadas", informe["detalle"])


    def test_un_repositorio_sin_etiquetas_no_finge_ignorancia(self) -> None:
        # numpy/numpy-release publica cero etiquetas: el cero es del sujeto.
        CENSO._commits_de_etiquetas = lambda slug, patron: ({}, "")
        clase, detalle = CENSO.paridad_de_atestacion(
            "numpy/numpy-release", "refs/heads/maintenance/2.5.x", "e" * 40)
        self.assertEqual("REF_DE_RAMA", clase, detalle)
        self.assertIn("no publica ninguna etiqueta", detalle)


class QuintoEslabon(unittest.TestCase):
    """El asset del release contra el archivo homónimo que sirve PyPI.

    Sólo se comparan nombres idénticos: dos empaquetados del mismo commit no
    comparten el sha256 del contenedor (marcas de tiempo del ZIP), así que la
    repulsa se reserva a bytes distintos bajo el mismo nombre, donde uno de los
    dos no es el artefacto construido. Medido el 28-Nov-2026 sobre 13 releases:
    2 adjuntan archivos homónimos (``vllm`` 2 de 2, ``langchain`` 1 de 1) y en
    los tres el sha256 coincide.
    """

    def setUp(self) -> None:
        self._http = CENSO._http_json

    def tearDown(self) -> None:
        CENSO._http_json = self._http

    @staticmethod
    def _rc(informes: list[dict], estricto: bool = False) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return CENSO.resumir_pypi(informes, False, estricto=estricto)

    def _release(self, tag: str, assets: list[dict]):
        CENSO._http_json = lambda url, cabeceras=None: (
            200, {"tag_name": tag, "assets": assets}, "")

    def test_el_homonimo_con_los_mismos_bytes_coincide_y_no_reprueba(self) -> None:
        self._release("v1.0", [{"name": "r-1.0-py3-none-any.whl",
                                "digest": "sha256:" + "a" * 64}])
        quinto = CENSO.verificar_asset(
            "r", "1.0", {"r-1.0-py3-none-any.whl": "a" * 64}, "o/r", "refs/tags/v1.0")
        self.assertEqual("ASSET_COINCIDE", quinto["clase"], quinto["detalle"])
        self.assertEqual(1, quinto["comparados"])
        self.assertEqual("v1.0", quinto["tag"])

    def test_el_homonimo_con_otros_bytes_reprueba_siempre(self) -> None:
        self._release("v1.0", [{"name": "r-1.0-py3-none-any.whl",
                                "digest": "sha256:" + "b" * 64}])
        quinto = CENSO.verificar_asset(
            "r", "1.0", {"r-1.0-py3-none-any.whl": "a" * 64}, "o/r", "refs/tags/v1.0")
        self.assertEqual("CONTENEDOR_DIFIERE", quinto["clase"], quinto["detalle"])
        informe = {"repo": "pypi:r", "version": "1.0", "clase": "SIN_ATESTACION",
                   "detalle": "", "quinto": quinto}
        self.assertEqual(1, self._rc([informe]))
        self.assertEqual(1, self._rc([informe], estricto=True))

    def test_un_asset_con_otro_nombre_no_tiene_sujeto(self) -> None:
        self._release("v0.34.0", [{"name": "vllm-0.34.0+cpu-py3-none-any.whl",
                                   "digest": "sha256:" + "c" * 64}])
        quinto = CENSO.verificar_asset(
            "vllm", "0.34.0", {"vllm-0.34.0-cp38-abi3-manylinux.whl": "a" * 64},
            "vllm-project/vllm", "")
        self.assertEqual("SIN_ASSET", quinto["clase"], quinto["detalle"])
        self.assertEqual(0, quinto["comparados"])
        informe = {"repo": "pypi:vllm", "version": "0.34.0", "clase": "ATESTADO_COINCIDE",
                   "detalle": "", "quinto": quinto}
        self.assertEqual(0, self._rc([informe], estricto=True))

    def test_un_release_sin_assets_es_ausencia_medida_y_no_sin_asset(self) -> None:
        # Medido el 28-Nov-2026: 24 de los 25 SIN_ASSET del top-50 de PyPI son
        # releases que existen y no adjuntan nada —el paquete se publicó por OIDC
        # a PyPI y el release quedó con las notas—. Es ∅, y se nombra como tal.
        self._release("v1.0", [])
        quinto = CENSO.verificar_asset(
            "r", "1.0", {"r-1.0-py3-none-any.whl": "a" * 64}, "o/r", "")
        self.assertEqual("RELEASE_SIN_BINARIOS", quinto["clase"], quinto["detalle"])
        self.assertIn("no adjunta ningún archivo", quinto["detalle"])
        informe = {"repo": "pypi:r", "version": "1.0", "clase": "ATESTADO_COINCIDE",
                   "detalle": "", "quinto": quinto}
        self.assertEqual(0, self._rc([informe]))
        self.assertEqual(0, self._rc([informe], estricto=True))

    def test_un_archivo_renombrado_con_la_misma_huella_no_es_ausencia(self) -> None:
        # El nombre decide el juicio, no la existencia: el mismo sha256 bajo otro
        # nombre es el mismo artefacto. Declararlo SIN_ASSET sería leer el ∅ con
        # la evidencia del nombre y no de los bytes.
        self._release("v1.0", [{"name": "release-artifact.whl",
                                "digest": "sha256:" + "a" * 64}])
        quinto = CENSO.verificar_asset(
            "r", "1.0", {"r-1.0-py3-none-any.whl": "a" * 64}, "o/r", "")
        self.assertEqual("ASSET_POR_HUELLA", quinto["clase"], quinto["detalle"])
        self.assertIn("r-1.0-py3-none-any.whl", quinto["detalle"])
        informe = {"repo": "pypi:r", "version": "1.0", "clase": "ATESTADO_COINCIDE",
                   "detalle": "", "quinto": quinto}
        self.assertEqual(0, self._rc([informe], estricto=True))

    def test_renombrado_con_otros_bytes_no_es_la_misma_pieza_ni_deriva(self) -> None:
        # Otro nombre y otros bytes no es el archivo de PyPI, pero tampoco es una
        # deriva: no hay homónimo que juzgar. El sujeto simplemente no está.
        self._release("v1.0", [{"name": "release-artifact.whl",
                                "digest": "sha256:" + "d" * 64}])
        quinto = CENSO.verificar_asset(
            "r", "1.0", {"r-1.0-py3-none-any.whl": "a" * 64}, "o/r", "")
        self.assertEqual("SIN_ASSET", quinto["clase"], quinto["detalle"])
        self.assertIn("ni la huella", quinto["detalle"])

    def test_un_asset_sin_digest_no_se_declara_coincidencia(self) -> None:
        self._release("v1.0", [{"name": "r-1.0-py3-none-any.whl"}])
        quinto = CENSO.verificar_asset(
            "r", "1.0", {"r-1.0-py3-none-any.whl": "a" * 64}, "o/r", "refs/tags/v1.0")
        self.assertEqual("ASSET_SIN_HUELLA", quinto["clase"], quinto["detalle"])
        informe = {"repo": "pypi:r", "version": "1.0", "clase": "SIN_ATESTACION",
                   "detalle": "", "quinto": quinto}
        self.assertEqual(0, self._rc([informe]))
        self.assertEqual(1, self._rc([informe], estricto=True))

    def test_la_cuota_de_github_es_ignorancia_y_no_ausencia(self) -> None:
        CENSO._http_json = lambda url, cabeceras=None: (403, None, "HTTP 403 Forbidden")
        quinto = CENSO.verificar_asset(
            "r", "1.0", {"r-1.0-py3-none-any.whl": "a" * 64}, "o/r", "")
        self.assertEqual("NO_MEDIDO", quinto["clase"], quinto["detalle"])
        self.assertIn("cuota", quinto["detalle"])
        informe = {"repo": "pypi:r", "version": "1.0", "clase": "SIN_ATESTACION",
                   "detalle": "", "quinto": quinto}
        self.assertEqual(2, self._rc([informe]))

    def test_la_etiqueta_del_release_se_busca_normalizada(self) -> None:
        def _http(url: str, cabeceras=None):
            if "/releases/tags/" in url:
                return 404, None, "HTTP 404 Not Found"
            if "/releases?per_page=" in url:
                return 200, [{"tag_name": "langchain==1.5.2", "assets": [
                    {"name": "langchain-1.5.2-py3-none-any.whl",
                     "digest": "sha256:" + "a" * 64}]}], ""
            raise AssertionError(f"petición no esperada: {url}")

        CENSO._http_json = _http
        quinto = CENSO.verificar_asset(
            "langchain", "1.5.2", {"langchain-1.5.2-py3-none-any.whl": "a" * 64},
            "langchain-ai/langchain", "")
        self.assertEqual("ASSET_COINCIDE", quinto["clase"], quinto["detalle"])
        self.assertEqual("langchain==1.5.2", quinto["tag"])

    def test_un_repositorio_sin_releases_es_un_cero_medido(self) -> None:
        # Medido el 28-Nov-2026: nueve de los cincuenta paquetes más descargados
        # —certifi, cryptography, pluggy, six, botocore, h11, s3transfer,
        # jmespath, numpy-release— no publican ningún release. El listado vacío
        # es el ∅ del sujeto, no un fallo de observación: la prosa no puede
        # decir «no se miró» cuando sí se miró y no había nada.
        def _http(url: str, cabeceras=None):
            if "/releases/tags/" in url:
                return 404, None, "HTTP 404 Not Found"
            return 200, [], ""

        CENSO._http_json = _http
        quinto = CENSO.verificar_asset(
            "six", "1.17.0", {"six-1.17.0-py2.py3-none-any.whl": "a" * 64}, "benjaminp/six", "")
        self.assertEqual("SIN_RELEASE", quinto["clase"], quinto["detalle"])
        self.assertIn("ningún release", quinto["detalle"])
        self.assertNotIn("no se miró", quinto["detalle"])

    def test_el_quinto_solo_se_cose_cuando_se_pide(self) -> None:
        CENSO._http_json = lambda url, cabeceras=None: (404, None, "HTTP 404 Not Found")
        informe = CENSO.auditar_pypi("r")
        self.assertNotIn("quinto", informe)
        self.assertNotIn("_archivos", informe)
        self.assertNotIn("_datos", informe)

    def test_asset_sin_pypi_es_un_lector_sin_sujeto(self) -> None:
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            rc = CENSO.main(["--asset"])
        self.assertEqual(20, rc, salida.getvalue())


class ResolucionDeRepo(unittest.TestCase):
    """Qué repositorio es el sujeto cuando la ficha de PyPI no lo dice claro.

    La atestación es la verdad de referencia: si Fulcio firma en un repositorio,
    ése es el sujeto aunque la ficha apunte a otro. Calibrado el 28-Nov-2026 sobre
    los 32 proyectos del top-50 con atestación: 30/32 de acuerdo antes del parche
    y 31/32 después. Las dos disidencias no eran la misma cosa —``attrs`` era un
    defecto del lector (la clave ``Funding`` de github.com/sponsors se leía como
    ``owner/repo``) y ``numpy`` una divergencia de sujeto que ningún lector de
    URLs puede resolver—.
    """

    def setUp(self) -> None:
        self._http = CENSO._http_json

    def tearDown(self) -> None:
        CENSO._http_json = self._http

    @staticmethod
    def _ficha(**project_urls: str) -> dict:
        return {"info": {"project_urls": dict(project_urls)}}

    def test_la_ruta_reservada_no_es_un_dueno(self) -> None:
        # Ficha real de attrs 25.4.0: ``Funding`` va antes que ``GitHub``.
        declarado = CENSO._repositorio_de_pypi(self._ficha(
            Funding="https://github.com/sponsors/hynek",
            GitHub="https://github.com/python-attrs/attrs"))
        self.assertEqual("python-attrs/attrs", declarado)

    def test_solo_una_ruta_reservada_no_resuelve_repositorio(self) -> None:
        declarado = CENSO._repositorio_de_pypi(self._ficha(
            Funding="https://github.com/sponsors/hynek"))
        self.assertEqual("", declarado)

    def test_la_clave_de_origen_gana_a_la_que_nombra_otro_sitio(self) -> None:
        declarado = CENSO._repositorio_de_pypi(self._ficha(
            Changelog="https://github.com/numpy/numpy/blob/main/doc/changelog.rst",
            source="https://github.com/numpy/numpy"))
        self.assertEqual("numpy/numpy", declarado)

    def test_la_fuente_disidente_se_mide_y_solo_reprueba_si_se_exige(self) -> None:
        informe = {
            "repo": "pypi:x", "version": "1", "clase": "ATESTADO_COINCIDE", "detalle": "",
            "publisher": "numpy/numpy-release", "_archivos": {},
            "_datos": self._ficha(source="https://github.com/numpy/numpy"),
        }
        informe = CENSO._con_quinto(informe, "numpy", asset=True)
        self.assertEqual("FUENTE_DISIDENTE", informe["resolucion"]["clase"])
        self.assertEqual("numpy/numpy-release", informe["quinto"]["repo"])
        self.assertIn("numpy/numpy", informe["resolucion"]["detalle"])
        # El quinto de este caso es NO_MEDIDO (no hay archivos que cotejar), que
        # fuerza RC 2 por su cuenta: el RC de la marca se mide sin él.
        solo_marca = {k: v for k, v in informe.items() if k != "quinto"}
        self.assertEqual(0, CENSO.resumir_pypi([solo_marca], False))
        self.assertEqual(1, CENSO.resumir_pypi([solo_marca], False, estricto=True))

    def test_la_fuente_acorde_no_deja_rastro(self) -> None:
        informe = {
            "repo": "pypi:x", "version": "1", "clase": "ATESTADO_COINCIDE", "detalle": "",
            "publisher": "pydantic/pydantic", "_archivos": {},
            "_datos": self._ficha(Source="https://github.com/pydantic/pydantic"),
        }
        informe = CENSO._con_quinto(informe, "pydantic", asset=True)
        self.assertNotIn("resolucion", informe)
        self.assertEqual("pydantic/pydantic", informe["quinto"]["repo"])


class MoverAlias(unittest.TestCase):
    """El canal flotante se mueve con un acto, no con un `git tag -f` a mano.

    `git tag -f v0 v0.10.8` deja el alias apuntando al **objeto** `tag`, no al
    commit: el censo lo reprueba (`flotante 'tag'`) y el canal queda roto justo
    cuando la versión exacta ya está publicada. El script mide el tipo antes de
    empujar y se niega a mover nada desde una etiqueta ligera.
    """

    def _repo(self) -> pathlib.Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ruta = pathlib.Path(tmp.name) / "sujeto"
        ruta.mkdir()
        for args in (
            ("init", "-q", "-b", "main"),
            ("config", "user.email", "t@t"),
            ("config", "user.name", "t"),
        ):
            subprocess.check_call(["git", "-C", str(ruta), *args])
        (ruta / "a.txt").write_text("a\n")
        subprocess.check_call(["git", "-C", str(ruta), "add", "-A"])
        subprocess.check_call(["git", "-C", str(ruta), "commit", "-qm", "base"])
        return ruta

    def _correr(self, ruta: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(RAIZ / "scripts" / "mover_alias.sh"), *args],
            cwd=ruta, capture_output=True, text=True,
        )

    def test_los_alias_quedan_ligeros_sobre_el_commit_y_el_censo_los_aprueba(self) -> None:
        ruta = self._repo()
        subprocess.check_call(["git", "-C", str(ruta), "tag", "-a", "v0.1.0", "-m", "corte"])
        commit = subprocess.check_output(
            ["git", "-C", str(ruta), "rev-parse", "v0.1.0^{commit}"], text=True
        ).strip()

        salida = self._correr(ruta, "v0.1.0")

        self.assertEqual(0, salida.returncode, salida.stderr)
        self.assertIn("SIN EMPUJAR", salida.stdout)
        for alias in ("v0", "v"):
            self.assertEqual(
                "commit",
                subprocess.check_output(
                    ["git", "-C", str(ruta), "cat-file", "-t", alias], text=True
                ).strip(),
            )
            self.assertEqual(
                commit,
                subprocess.check_output(
                    ["git", "-C", str(ruta), "rev-parse", f"{alias}^{{commit}}"], text=True
                ).strip(),
            )
            # El mismo clasificador que usa la compuerta: no hay lector paralelo.
            self.assertIsNone(CENSO.defecto_de_tipo(alias, "commit"))

    def test_una_exacta_ligera_no_mueve_el_canal(self) -> None:
        ruta = self._repo()
        subprocess.check_call(["git", "-C", str(ruta), "tag", "v0.1.0"])

        salida = self._correr(ruta, "v0.1.0")

        self.assertEqual(1, salida.returncode)
        self.assertIn("una versión exacta se publica anotada", salida.stderr)
        refs = subprocess.check_output(
            ["git", "-C", str(ruta), "tag", "--list"], text=True
        ).split()
        self.assertEqual(["v0.1.0"], refs)

    def test_sin_version_no_adivina_el_corte(self) -> None:
        ruta = self._repo()
        salida = self._correr(ruta)
        self.assertEqual(20, salida.returncode)
        self.assertIn("uso:", salida.stderr)


if __name__ == "__main__":
    unittest.main()
