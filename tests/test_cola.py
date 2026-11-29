"""La cola como oráculo: el reparto de lotes se recalcula desde el recibo, sin git.

Lo que este banco fija:

* el recibo ya versionado de ``github/gh-stack`` se reconstruye exacto —15 pares,
  7 seguros, 8 no seguros, 4 lotes— sin clonar nada: es el falsador pre-registrado
  de la vía sin disco;
* el prefijo de directorio sigue siendo arista (``d`` frente a ``d/x``), así que la
  regla que costó la v1.3 no se pierde al cambiar de fuente de soportes;
* la API trunca ``files`` en 300 rutas: ese PR no entra en ningún lote compartido,
  porque el error peligroso es prometer paralelismo que choca;
* el resumen que emite la herramienta pasa las siete clases de la compuerta con su
  propio recibo, y deja de pasar si una cifra se mueve: el circuito cierra.
"""

from __future__ import annotations

import copy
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
            {"number": 1, "files": [{"path": f"a/{i}.txt"} for i in range(300)]},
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


if __name__ == "__main__":
    unittest.main()
