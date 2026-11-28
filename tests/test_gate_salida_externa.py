"""La compuerta de salida: seis clases, ningún juicio sobre la medición.

Lo que este banco fija:

* el texto que sí se publicó en un hilo ajeno pasa las clases de forma — es la
  regresión de la forma correcta, no una muestra inventada;
* la tabla que llegó concatenada se bloquea por formato, aunque sus cifras sean
  ciertas: el defecto está en el canal, no en el número;
* una analogía **negada** no se cuenta (decir «esto no va de Terraform aquí» es
  lo que evita el error) y una afirmada contra un árbol sin el sufijo se bloquea;
* sin árbol del destinatario el veredicto es ``NO_MEDIDO`` (RC 2), nunca 0;
* con recibo, una cifra que no se puede recalcular desde los datos crudos de ese
  recibo es ``FUERA_PROCEDENCIA`` (RC 5): la forma puede ser impecable y el
  número ser de otro sujeto.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import gate_salida_externa as G  # noqa: E402

EVIDENCIA = Path(__file__).resolve().parent.parent / "evidencia" / "2026-11-28"
RECIBO_ATLANTIS = str(EVIDENCIA / "atlantis" / "recibo.json")

# Lo que se publicó en ``runatlantis/atlantis#260`` el 2026-11-28 (issuecomment-7246606509).
PUBLICADO = """One file is holding up a third of your blocked queue.

95 of the 209 open PRs here (45%) can no longer merge into main without a rebase — CI on them can't end in a merge. Of those 95, 33 touch `runatlantis.io/docs/server-configuration.md`, and for 9 that file is the only blocker. Rebase those nine and they're mergeable today.

That's the whole measurement, and none of it touched your repo. If it's useful: the cheapest unblock here isn't code — it's that one file.

What I overreached on: none of this is about Terraform state locks. This repo has no `.tf` files; the 209 PRs are changes to the Go server. The locking problem discussed above is real, but it lives in your users' infrastructure repos, not here, and I have nothing to add to it. Otherwise ignore this — no reply needed.
"""


class Publicado(unittest.TestCase):
    def test_20_el_texto_publicado_pasa_las_cinco_clases(self):
        veredicto = G.medir(PUBLICADO, "runatlantis/atlantis", rutas=["main.go", "server/server.go"])
        self.assertEqual(veredicto["bloqueantes"], [], msg=veredicto["clases"])
        self.assertEqual(veredicto["rc"], 0)

    def test_21_una_analogia_negada_no_cuenta(self):
        defectos, medido = G.analogias("This is not about Terraform at all.", None, rutas=[])
        self.assertEqual(defectos, [])
        self.assertTrue(medido)

    def test_22_sin_arbol_el_veredicto_es_no_medido(self):
        veredicto = G.medir(
            "Your Terraform state lock contention drops by half.\n\n"
            "That is 12 of 30 workspaces, measured in `envs/`.",
            "owner/repo",
            rutas=None,
        )
        self.assertEqual(veredicto["rc"], 2)
        self.assertFalse(veredicto["analogia_medida"])


class Bloqueos(unittest.TestCase):
    def test_23_la_tabla_concatenada_se_bloquea_por_formato(self):
        roto = (
            "Look at this table:\n"
            "changed file5 122 (23.6 %)76.4 %top-level directory16 431 (75.6 %)\n"
        )
        defectos = G.formato(roto)
        self.assertTrue(any("pegado" in d for d in defectos), msg=defectos)

    def test_24_los_saltos_no_materializados_se_bloquean(self):
        defectos = G.formato("one\\ntwo\\nthree")
        self.assertTrue(any("barra-n" in d for d in defectos), msg=defectos)

    def test_25_el_vocabulario_interno_se_bloquea(self):
        hallados = G.vocabulario("run `uvx merge-lattice-governor` for the upper bound")
        self.assertIn("uvx", hallados)
        self.assertIn("merge-lattice", hallados)
        self.assertIn("upper bound", hallados)

    def test_26_una_apertura_sin_cifras_ni_codigo_se_bloquea(self):
        defectos = G.sujeto("We built a powerful tool for you.\n\nMore detail follows.")
        self.assertTrue(any("cifra" in d for d in defectos), msg=defectos)
        self.assertTrue(any("entrecomillado" in d for d in defectos), msg=defectos)

    def test_27_una_analogia_afirmada_contra_un_arbol_sin_el_sufijo_se_bloquea(self):
        defectos, medido = G.analogias(
            "Your Terraform state lock contention drops by half.",
            "runatlantis/atlantis",
            rutas=["server/server.go", "cmd/server.go"],
        )
        self.assertTrue(medido)
        self.assertTrue(any("no tiene ninguna ruta .tf" in d for d in defectos), msg=defectos)

    def test_28_la_primera_capa_no_cabe_en_dos_pantallas(self):
        largo = " ".join(["word"] * 80) + "\n\n95 of the 209 `x.md`."
        defectos = G.longitud(largo)
        self.assertTrue(any("primer párrafo" in d for d in defectos), msg=defectos)

    def test_29_una_negacion_despues_de_la_clave_no_la_perdona(self):
        # El defecto real: afirmar sobre state locks y colar un «not» en la misma línea.
        defectos, medido = G.analogias(
            "Terraform state and workspace are not in the tree, so this bounds your state locks.",
            "runatlantis/atlantis",
            rutas=["server/server.go"],
        )
        self.assertTrue(medido)
        self.assertTrue(any("no tiene ninguna ruta .tf" in d for d in defectos), msg=defectos)


class Procedencia(unittest.TestCase):
    """Cada cifra del borrador sale del recibo, recalculada desde sus datos crudos."""

    def test_41_el_texto_publicado_en_atlantis_sale_entero_de_su_recibo(self):
        recibo = G.cargar_recibo(RECIBO_ATLANTIS)
        veredicto = G.medir(
            PUBLICADO, "runatlantis/atlantis", rutas=["main.go", "server/server.go"], recibo=recibo
        )
        self.assertEqual(veredicto["clases"]["FUERA_PROCEDENCIA"], [], msg=veredicto["clases"])
        self.assertEqual(veredicto["rc"], 0)

    def test_42_las_cifras_de_locks_de_terraform_no_salen_de_otro_recibo(self):
        # El defecto real del 28-Nov-2026: 76.4 % y 75.6 % medidos sobre Atlantis, publicados
        # con el recibo de gh-stack. Ninguna de las dos se recalcula aquí.
        recibo = G.cargar_recibo(str(EVIDENCIA / "gh-stack" / "recibo.json"))
        pozo = (
            "Two lock granularities: 76.4 % of pairs stay free with file-level locks and "
            "75.6 % collide at directory level, out of `cmd/utils.go`.\n"
        )
        veredicto = G.medir(pozo, "github/gh-stack", rutas=["cmd/utils.go"], recibo=recibo)
        self.assertEqual(veredicto["rc"], 5)
        self.assertIn("FUERA_PROCEDENCIA", veredicto["bloqueantes"])
        sin_respaldo = " ".join(veredicto["clases"]["FUERA_PROCEDENCIA"])
        self.assertIn("«76.4»", sin_respaldo)
        self.assertIn("«75.6»", sin_respaldo)

    def test_43_un_identificador_no_es_una_cifra(self):
        texto = "see #395, pr-82, v1.5.8 on python3.11 from 2026-11-28"
        self.assertEqual(G.literales(texto), [])
        self.assertEqual(
            [token for _, token, _ in G.literales("1,289 of 1,300 adapters")], ["1,289", "1,300"]
        )

    def test_44_una_cifra_en_palabras_no_se_ve_y_por_eso_el_recibo_va_en_digitos(self):
        # Límite declarado, no silencioso: el detector lee dígitos. La consecuencia es una
        # regla operativa — una cifra del recibo se escribe en dígitos o no se puede medir.
        self.assertEqual(G.literales("Two PRs are blocked, none mergeable."), [])
        self.assertEqual(
            [token for _, token, _ in G.literales("2 PRs are blocked, none mergeable.")], ["2"]
        )


if __name__ == "__main__":
    unittest.main()
