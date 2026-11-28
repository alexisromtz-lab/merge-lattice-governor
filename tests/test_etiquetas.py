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

    Medido el 28-Nov-2026: `ragas` (92 refs) tardó 224,6 s por API y
    `tenstorrent/tt-metal` —2 845 refs— no terminaba; `git ls-remote` devuelve
    las 2 845 en 1,4 s. La ref pelada `<etiqueta>^{}` existe sólo cuando la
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


if __name__ == "__main__":
    unittest.main()
