"""El acto de publicar: el byte que queda en el hilo, no el archivo que se quiso mandar.

Lo que este banco fija:

* el segundo texto publicado en un hilo ajeno pasa las cinco clases —— es la regresión
  de la forma correcta, igual que el de Atlantis;
* el payload se construye en proceso y su ``body`` **es** el texto: un borrador que
  empieza por ``@`` se publica entero, no como ruta;
* el byte que dejó ``-f body=@borrador.md`` el 28-Nov-2026 se detecta como divergencia
  de transporte, aunque el borrador estuviera en verde;
* un borrador vacío o que es una ruta muere antes de tocar la red.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import gate_salida_externa as G  # noqa: E402
import publicar_comentario as P  # noqa: E402

EVIDENCIA = Path(__file__).resolve().parent.parent / "evidencia" / "2026-11-28"
RECIBO_GH_STACK = str(EVIDENCIA / "gh-stack" / "recibo.json")

# Lo que se publicó en ``github/gh-stack#395`` el 2026-11-28 (issuecomment-7245419970).
GH395 = """Six PRs are open in this repo. Two can't merge into `main` without a rebase first and one is already up to date, so only three carry real work — but those three don't have to be tested one after another.

Of the 15 possible pairs, 7 don't share a single file and can run at the same time. The other 8 share at least one, and `cmd/utils.go` alone is touched by 4 of the 6. That's 4 independent batches instead of 6 serial runs, assuming each branch is rebased onto `main` first.

Sharing no file is necessary, not sufficient — a repo-wide test can still couple two of them. Otherwise ignore this; no reply needed.
"""

# El byte que quedó en el hilo cuando el ``@`` no se expandió: la ruta, y nada más.
RUTA_PUBLICADA = "@/tmp/gh395-v2.md\n"


class PublicadoGH395(unittest.TestCase):
    def test_30_el_segundo_texto_publicado_pasa_las_cinco_clases(self):
        veredicto = G.medir(
            GH395,
            "github/gh-stack",
            rutas=["cmd/utils.go", "cmd/checkout.go", "internal/git/git.go", "go.mod"],
            recibo=G.cargar_recibo(RECIBO_GH_STACK),
        )
        self.assertEqual(veredicto["bloqueantes"], [], msg=veredicto["clases"])
        self.assertEqual(veredicto["rc"], 0)


class Transporte(unittest.TestCase):
    def test_31_el_payload_es_el_texto_y_nunca_la_ruta(self):
        with tempfile.TemporaryDirectory() as caja:
            borrador = Path(caja) / "mensaje.md"
            borrador.write_text(GH395, encoding="utf-8")
            texto = P.cargar(str(borrador))
            payload = P.construir_payload(texto)
        self.assertEqual(payload["body"], GH395)
        self.assertNotIn(str(borrador), payload["body"])
        self.assertEqual(set(payload), {"body"})

    def test_32_un_borrador_que_empieza_por_arroba_se_publica_entero(self):
        texto = "@aqui no hay ninguna ruta, es el mensaje"
        self.assertEqual(P.construir_payload(texto)["body"], texto)
        self.assertFalse(P.es_ruta_suelta(texto))


class Comparacion(unittest.TestCase):
    def test_33_identico_no_tiene_defectos(self):
        self.assertEqual(P.comparar(GH395, GH395), [])

    def test_34_el_byte_que_publico_el_arroba_se_detecta(self):
        defectos = P.comparar(GH395, RUTA_PUBLICADA)
        self.assertEqual(len(defectos), 2, msg=defectos)
        self.assertIn(str(len(GH395)), defectos[0])
        self.assertIn("primera divergencia en la línea 1", defectos[1])
        self.assertIn("@/tmp/gh395-v2.md", defectos[1])

    def test_37_espacios_finales_y_salto_no_son_divergencia(self):
        vivo = "\n".join(linea + "   " for linea in GH395.rstrip("\n").split("\n")) + "\n\n"
        self.assertEqual(P.comparar(GH395, vivo), [])

    def test_38_una_palabra_cambiada_nombra_la_linea(self):
        vivo = GH395.replace("Four", "Five").replace("4 independent", "5 independent")
        defectos = P.comparar(GH395, vivo)
        self.assertTrue(defectos, msg="un cambio de cifra tiene que nombrarse")
        self.assertIn("byte publicado no es el borrador", defectos[0])


class Precondicion(unittest.TestCase):
    def _correr(self, contenido: str) -> int:
        with tempfile.TemporaryDirectory() as caja:
            borrador = Path(caja) / "mensaje.md"
            borrador.write_text(contenido, encoding="utf-8")
            return P.main(
                [
                    "--repo",
                    "github/gh-stack",
                    "--issue",
                    "395",
                    "--archivo",
                    str(borrador),
                    "--aplicar",
                ]
            )

    def test_39_borrador_vacio_no_llega_a_la_red(self):
        self.assertEqual(self._correr("   \n\n"), P.RC_ARGUMENTOS)

    def test_40_borrador_que_es_una_ruta_no_llega_a_la_red(self):
        self.assertEqual(self._correr("@/tmp/gh395-v2.md\n"), P.RC_ARGUMENTOS)


class Procedencia(unittest.TestCase):
    """El publicador no manda a la red una cifra que no salga del recibo."""

    def _correr(self, contenido: str, recibo: str | None = None) -> int:
        with tempfile.TemporaryDirectory() as caja:
            borrador = Path(caja) / "mensaje.md"
            borrador.write_text(contenido, encoding="utf-8")
            orden = [
                "--repo", "github/gh-stack",
                "--issue", "395",
                "--archivo", str(borrador),
            ]
            if recibo:
                orden += ["--recibo", recibo]
            return P.main(orden)

    def test_45_el_texto_publicado_en_gh_stack_sale_entero_de_su_recibo(self):
        recibo = G.cargar_recibo(RECIBO_GH_STACK)
        veredicto = G.medir(
            GH395,
            "github/gh-stack",
            rutas=["cmd/utils.go"],
            recibo=recibo,
        )
        self.assertEqual(veredicto["clases"]["FUERA_PROCEDENCIA"], [], msg=veredicto["clases"])
        self.assertEqual(veredicto["rc"], 0)

    def test_46_con_cifras_y_sin_recibo_no_se_publica(self):
        self.assertEqual(self._correr(GH395), P.RC_NO_MEDIDO)

    def test_47_con_el_recibo_que_las_sostiene_el_pre_vuelo_pasa(self):
        self.assertEqual(self._correr(GH395, RECIBO_GH_STACK), P.RC_OK)

    def test_48_una_cifra_pegada_al_sintagma_de_otra_fila_no_llega_a_la_red(self):
        # RC 6 conserva su nombre al cruzar el publicador: si se degradara a RC 1, el
        # registro del acto diría «borrador con defectos» y no «atribución divergente».
        torcido = GH395.replace("touched by 4 of the 6", "touched by 6 of the 6")
        self.assertEqual(self._correr(torcido, RECIBO_GH_STACK), P.RC_ATRIBUCION)


if __name__ == "__main__":
    unittest.main()
