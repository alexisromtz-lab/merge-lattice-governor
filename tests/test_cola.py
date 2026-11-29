"""La cola como oráculo: el reparto de lotes se recalcula desde el recibo, sin git.

Lo que este banco fija:

* el recibo ya versionado de ``github/gh-stack`` se reconstruye exacto —15 pares,
  7 seguros, 8 no seguros, 4 lotes— sin clonar nada: es el falsador pre-registrado
  de la vía sin disco;
* el prefijo de directorio sigue siendo arista (``d`` frente a ``d/x``), así que la
  regla que costó la v1.3 no se pierde al cambiar de fuente de soportes;
* la API corta ``files`` en 100 rutas —tope medido, no 300— y el PR cortado no entra
  en ningún lote compartido; ``--exacto`` lo recupera paginando, y si no mejora se
  declara ``sin_medir``, porque el error peligroso es prometer paralelismo que choca;
* la garantía es de una sola dirección: si un soporte es subconjunto de otro, sus
  choques son un subconjunto de los del otro — el pre-filtro no puede inventar;
* el resumen que emite la herramienta pasa las siete clases de la compuerta con su
  propio recibo —también el de la vía viva, cuyo aviso de garantía va en su propio
  párrafo— y deja de pasar si una cifra se mueve: el circuito cierra.
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import gate_salida_externa as G  # noqa: E402
from merge_lattice_governor import cola as C  # noqa: E402

RECIBO_GH_STACK = RAIZ / "evidencia" / "2026-11-28" / "gh-stack" / "recibo.json"


def grupos(r: dict) -> set[frozenset[str]]:
    return {frozenset(g) for g in r["lotes"]}


class Recibo(unittest.TestCase):
    def test_el_recibo_de_gh_stack_se_reconstruye_sin_git(self) -> None:
        crudo = json.loads(RECIBO_GH_STACK.read_text(encoding="utf-8"))
        r = C.desde_recibo(RECIBO_GH_STACK)
        self.assertEqual(crudo["pares"], r["pares"])
        self.assertEqual(crudo["numero_de_lotes"], r["numero_de_lotes"])
        self.assertEqual(crudo["cota_inferior"], r["cota_inferior"])
        self.assertEqual(
            {frozenset(g) for g in crudo["lotes"]}, grupos(r),
            "el reparto recalculado no es el del recibo: la vía sin git diverge",
        )

    def test_el_reparto_no_depende_del_orden_de_entrada(self) -> None:
        crudo = json.loads(RECIBO_GH_STACK.read_text(encoding="utf-8"))["soportes"]
        al_reves = {k: tuple(v) for k, v in reversed(list(crudo.items()))}
        self.assertEqual(
            grupos(C.plan("x", {k: tuple(v) for k, v in crudo.items()})),
            grupos(C.plan("x", al_reves)),
        )

    def test_sin_soportes_no_hay_denominador(self) -> None:
        self.assertEqual(C.RC_ENTRADA, C.main([]))
        with self.subTest("recibo sin soportes"):
            with tempfile.TemporaryDirectory() as tmp:
                ruta = Path(tmp) / "vacio.json"
                ruta.write_text(json.dumps({"schema": "x", "repo": "a/b"}), encoding="utf-8")
                self.assertEqual(C.RC_MEDICION, C.main(["--recibo", str(ruta)]))


class Soportes(unittest.TestCase):
    def test_el_prefijo_de_directorio_separa_los_lotes(self) -> None:
        sop = {"pr-1": ("dw",), "pr-2": ("dw/inner.txt",), "pr-3": ("zz.txt",)}
        r = C.plan("x", sop)
        for grupo in r["lotes"]:
            self.assertFalse({"pr-1", "pr-2"} <= set(grupo), "un archivo y su directorio en el mismo lote")
        self.assertEqual(1, r["pares"]["no_seguros"])
        self.assertEqual(2, r["numero_de_lotes"])

    def test_el_rename_aporta_las_dos_rutas(self) -> None:
        con = [{"number": 1, "files": [{"path": "nuevo.txt", "previousFilename": "viejo.txt"}]},
               {"number": 2, "files": [{"path": "viejo.txt"}]}]
        sin = [{"number": 1, "files": [{"path": "nuevo.txt"}]},
               {"number": 2, "files": [{"path": "viejo.txt"}]}]
        sop, _ = C.soportes_de(con)
        self.assertEqual(("nuevo.txt", "viejo.txt"), sop["pr-1"])
        self.assertEqual(1, C.plan("x", sop)["pares"]["no_seguros"])
        self.assertEqual(0, C.plan("x", C.soportes_de(sin)[0])["pares"]["no_seguros"])

    def test_la_truncacion_no_promete_lote(self) -> None:
        prs = [
            {"number": 1, "files": [{"path": f"a/{i}.txt"} for i in range(C.TOPE_FILES)]},
            {"number": 2, "files": [{"path": "b.txt"}]},
            {"number": 3, "files": [{"path": "c.txt"}]},
        ]
        sop, sin_medir = C.soportes_de(prs)
        self.assertEqual(["pr-1"], sin_medir)
        r = C.plan("x", sop, sin_medir)
        g = grupos(r)
        self.assertIn(frozenset({"pr-1"}), g, "el PR sin medir debe correr solo")
        self.assertIn(frozenset({"pr-2", "pr-3"}), g)
        self.assertEqual(3, r["prs_abiertos"])
        self.assertEqual(2, r["prs_medidos"])
        self.assertEqual(1, r["pares"]["total"], "el truncado no entra en el denominador")

    def test_el_exacto_recupera_el_pr_cortado(self) -> None:
        prs = [{"number": 1, "files": [{"path": f"a/{i}.txt"} for i in range(C.TOPE_FILES)]},
               {"number": 2, "files": [{"path": "a/0.txt"}]}]
        original = C.rutas_paginadas
        C.rutas_paginadas = lambda slug, numero: [f"a/{i}.txt" for i in range(150)]
        try:
            sop, sin_medir = C.soportes_de(prs, "x/y", exacto=True)
        finally:
            C.rutas_paginadas = original
        self.assertEqual([], sin_medir, "con el conjunto completo no se renuncia al PR")
        self.assertEqual(150, len(sop["pr-1"]))
        self.assertEqual(1, C.plan("x", sop)["pares"]["no_seguros"])

    def test_el_exacto_que_no_mejora_deja_el_pr_sin_medir(self) -> None:
        prs = [{"number": 1, "files": [{"path": f"a/{i}.txt"} for i in range(C.TOPE_FILES)]}]
        original = C.rutas_paginadas
        C.rutas_paginadas = lambda slug, numero: [f"a/{i}.txt" for i in range(10)]
        try:
            sop, sin_medir = C.soportes_de(prs, "x/y", exacto=True)
        finally:
            C.rutas_paginadas = original
        self.assertEqual(["pr-1"], sin_medir)
        self.assertEqual({}, sop)

    def test_un_soporte_menor_solo_pierde_choques(self) -> None:
        """La dirección que sostiene el pre-filtro: si ``menor ⊆ mayor``, sus choques son reales."""
        mayor = {"a": ("x", "y"), "b": ("x", "y"), "c": ("y",)}
        menor = {"a": ("x",), "b": ("x",), "c": ("z",)}
        g_mayor = C.L.choques(mayor)
        g_menor = C.L.choques(menor)
        pares_menor = {(a, b) for a, vecinos in g_menor.items() for b in vecinos if a < b}
        pares_mayor = {(a, b) for a, vecinos in g_mayor.items() for b in vecinos if a < b}
        self.assertTrue(pares_menor <= pares_mayor, "un subconjunto no puede inventar choques")
        self.assertTrue(pares_menor, "el caso tiene un choque real, si no no prueba nada")
        self.assertLess(len(pares_menor), len(pares_mayor), "y el subconjunto pierde choques")



class Compare(unittest.TestCase):
    """La vía que mide contra la base común: misma base que la historia, sin clonar."""

    PRS = [
        {"number": 1, "headRefName": "rama-1", "headRepositoryOwner": {"login": "duenio"}},
        {"number": 2, "headRefName": "rama-2", "headRepositoryOwner": {"login": "otro"}},
    ]

    def _con(self, respuesta):
        original = C.rutas_compare
        C.rutas_compare = respuesta
        self.addCleanup(setattr, C, "rutas_compare", original)

    def test_la_via_publica_su_vista_y_su_garantia(self) -> None:
        r = C.plan("x/y", {"pr-1": ("a",), "pr-2": ("b",)}, vista=C.VISTA_COMPARE)
        self.assertEqual(C.GARANTIA_COMPARE, r["garantia"])
        self.assertNotIn("no inventa rutas", C.resumen(r), "el aviso del pre-filtro no aplica aquí")

    def test_el_compare_aporta_las_dos_rutas_del_rename(self) -> None:
        self._con(lambda slug, base, pr: ["nuevo.txt", "viejo.txt"] if pr["number"] == 1 else ["b.txt"])
        sop, sin_medir = C.soportes_compare("x/y", "trunk", self.PRS)
        self.assertEqual([], sin_medir)
        self.assertEqual(("nuevo.txt", "viejo.txt"), sop["pr-1"])

    def test_el_compare_que_falla_deja_el_pr_sin_medir(self) -> None:
        def revienta(slug, base, pr):
            raise RuntimeError("RC 1 · gh api compare")

        self._con(revienta)
        sop, sin_medir = C.soportes_compare("x/y", "trunk", self.PRS)
        self.assertEqual(["pr-1", "pr-2"], sin_medir)
        self.assertEqual({}, sop)

    def test_el_recibo_sella_la_fibra_de_la_base(self) -> None:
        """Sin `base_sha` dos capturas separadas por un merge no son comparables."""
        r = C.plan("x/y", {"pr-1": ("a",)}, vista=C.VISTA_COMPARE, base="master",
                   base_sha="fccb17eb")
        self.assertEqual("master", r["base"])
        self.assertEqual("fccb17eb", r["base_sha"])

    def test_la_fibra_ausente_se_publica_no_medida(self) -> None:
        r = C.plan("x/y", {"pr-1": ("a",)})
        self.assertEqual("NO_MEDIDO", r["base_sha"], "una llave ausente se lee como cero")

    def test_los_hilos_no_cambian_el_recibo(self) -> None:
        """El paralelismo cobra el tiempo de pared, no la aritmética."""
        self._con(lambda slug, base, pr: [f"{pr['number']}/a", f"{pr['number']}/b"])
        serie = C.soportes_compare("x/y", "trunk", self.PRS, jobs=1)
        hilos = C.soportes_compare("x/y", "trunk", self.PRS, jobs=4)
        self.assertEqual(serie, hilos)

    def test_el_tope_del_compare_no_se_lee_como_cero(self) -> None:
        """314 rutas reales se publican como 300: ese PR corre solo, no se adivina."""
        self._con(lambda slug, base, pr: [f"a/{i}.txt" for i in range(C.TOPE_COMPARE)])
        sop, sin_medir = C.soportes_compare("x/y", "trunk", self.PRS[:1])
        self.assertEqual(["pr-1"], sin_medir)
        self.assertEqual({}, sop)


class Circuito(unittest.TestCase):
    def setUp(self) -> None:
        self.r = C.desde_recibo(RECIBO_GH_STACK)
        self.resumen = C.resumen(self.r)

    def test_el_resumen_pasa_las_siete_clases(self) -> None:
        v = G.medir(self.resumen, recibo=self.r, perfil=G.PERFIL_INFORME)
        self.assertEqual([], v["bloqueantes"])
        self.assertEqual(G.RC_OK, v["rc"], v["clases"])

    def test_una_cifra_movida_rompe_el_circuito(self) -> None:
        moved = copy.deepcopy(self.r)
        moved["pares"]["no_seguros"] = 9
        v = G.medir(self.resumen, recibo=moved, perfil=G.PERFIL_INFORME)
        self.assertEqual(G.RC_PROCEDENCIA, v["rc"])

    def test_el_resumen_de_la_via_viva_tambien_es_publicable(self) -> None:
        """El aviso de la garantía es un párrafo, no parte de la apertura."""
        vivo = dict(C.plan("cli/cli", {"pr-1": (), "pr-2": ()}), vista=C.VISTA_API)
        texto = C.resumen(vivo)
        primero = texto.split("\n\n")[0]
        self.assertLessEqual(len(primero.split()), G.MAX_PRIMER_PARRAFO)
        v = G.medir(texto, recibo=vivo, perfil=G.PERFIL_INFORME)
        self.assertEqual([], v["bloqueantes"])
        self.assertEqual(G.RC_OK, v["rc"], v["clases"])

    def test_el_resumen_de_una_cola_larga_tambien_es_publicable(self) -> None:
        """30 lotes: los ordinales `lote 23:` no salen del recibo y bloqueaban.

        Medido el 29-Nov-2026 sobre curl/curl (61 PRs, 30 lotes): el resumen
        enumeraba cada lote y la compuerta nombraba 23, 24, 27 y 29 como cifras
        fuera de procedencia. Con dos lotes el defecto no se ve —el mismo verde
        falso que este corpus cobra por tercera vez—.
        """
        soportes = {f"pr-{i}": ("comun.txt",) for i in range(1, 31)}
        largo = C.plan("curl/curl", soportes, vista=C.VISTA_COMPARE,
                       base="master", base_sha="fccb17eb")
        self.assertEqual(30, largo["numero_de_lotes"])
        v = G.medir(C.resumen(largo), recibo=largo, perfil=G.PERFIL_INFORME)
        self.assertEqual([], v["bloqueantes"])
        self.assertEqual(G.RC_OK, v["rc"], v["clases"])

    def test_el_recibo_conserva_la_fibra_al_recalcular(self) -> None:
        origen = C.plan("x/y", {"pr-1": ("a",), "pr-2": ("b",)},
                        vista=C.VISTA_COMPARE, base="master", base_sha="fccb17eb")
        ruta = Path(self.enterContext(tempfile.TemporaryDirectory())) / "recibo.json"
        ruta.write_text(json.dumps(origen), encoding="utf-8")
        self.assertEqual(("master", "fccb17eb"),
                         (C.desde_recibo(ruta)["base"], C.desde_recibo(ruta)["base_sha"]))


class Completitud(unittest.TestCase):
    """La guarda: un reparto sobre la cola cortada es de otra población.

    ``χ(G_leído) <= χ(G_API)``: el PR que ``--limite`` deja fuera puede chocar
    con el lote 1, así que el ahorro publicado no es el del comprador. Estas
    pruebas sustituyen las dos llamadas de red por funciones, y no tocan la API.
    """

    def _correr(self, total, *extra, limite: int = 200, cuantos: int = 200):
        prs = [
            {
                "number": i,
                "title": f"p{i}",
                "headRefName": f"p{i}",
                "headRepositoryOwner": {"login": "x"},
                "files": [{"path": f"a/{i}.txt"}],
            }
            for i in range(1, cuantos + 1)
        ]
        original_cola, original_total = C.cola, C.total_de

        def falso_total(slug: str) -> int:
            if isinstance(total, Exception):
                raise total
            return total

        C.cola = lambda slug, tope: prs[:tope]
        C.total_de = falso_total
        salida, error = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(error):
                rc = C.main(["--repo", "x/y", "--limite", str(limite), *extra])
        finally:
            C.cola, C.total_de = original_cola, original_total
        return rc, salida.getvalue(), error.getvalue()

    def test_la_cola_truncada_es_rc_dos_y_nombra_lo_que_falta(self) -> None:
        rc, _, error = self._correr(260)
        self.assertEqual(C.RC_ENTRADA, rc)
        self.assertIn("COLA_TRUNCADA", error)
        self.assertIn("medidos=200", error)
        self.assertIn("total=260", error)

    def test_el_parcial_declarado_sigue_pero_no_calla_el_aviso(self) -> None:
        rc, salida, error = self._correr(260, "--permitir-parcial")
        self.assertEqual(C.RC_OK, rc, error)
        self.assertIn("COLA_TRUNCADA", error, "aceptar el parcial no es borrar el aviso")
        self.assertIn("200 PRs abiertos", salida)

    def test_el_sello_de_la_poblacion_viaja_en_el_recibo(self) -> None:
        rc, salida, _ = self._correr(260, "--permitir-parcial", "--json")
        self.assertEqual(C.RC_OK, rc)
        self.assertEqual(
            {"medidos": 200, "total": 260, "parcial": True},
            json.loads(salida)["completitud"],
        )

    def test_la_cola_completa_no_gasta_aviso(self) -> None:
        rc, salida, error = self._correr(200, "--json")
        self.assertEqual(C.RC_OK, rc)
        self.assertEqual("", error)
        self.assertEqual(
            {"medidos": 200, "total": 200, "parcial": False},
            json.loads(salida)["completitud"],
        )

    def test_el_total_no_medido_no_se_lee_como_cero(self) -> None:
        """Sin denominador tampoco se afirma: ``NO_MEDIDO`` falla cerrado."""
        rc, _, error = self._correr(RuntimeError("gh api graphql: sin red"))
        self.assertEqual(C.RC_ENTRADA, rc)
        self.assertIn("COLA_NO_MEDIDA", error)
        self.assertIn("total=NO_MEDIDO", error)

    def test_el_parcial_declarado_cubre_tambien_el_no_medido(self) -> None:
        rc, _, error = self._correr(RuntimeError("gh api graphql: sin red"), "--permitir-parcial")
        self.assertEqual(C.RC_OK, rc)
        self.assertIn("COLA_NO_MEDIDA", error)


if __name__ == "__main__":
    unittest.main()
