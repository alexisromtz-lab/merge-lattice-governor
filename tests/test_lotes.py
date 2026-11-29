"""Lotes: la coloración del grafo de choque promete una corrida de CI sin conflictos.

Dos mitades, como en el resto del paquete:

1. La mitad **algebraica**, sin git: `choques`, `colorear` y `cota_inferior` sobre
   soportes fabricados. Un color nunca contiene dos ramas adyacentes, la cota
   inferior es una clique y la voraz la respeta.
2. La mitad **de acto**: un repositorio de verdad con tres ramas disjuntas y una
   que comparte archivo. Se integra el primer lote de verdad —`git merge` de sus
   ramas, una sobre otra— y tiene que salir limpio; el lote declarado seguro no
   puede producir un conflicto.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from merge_lattice_governor import lotes as L  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CUERPO = "\n".join(f"linea_{i} = {i}" for i in range(40)) + "\n"


def _git(repo: str, *args: str) -> str:
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True)
    return out.stdout


class ElGrafoDeChoque(unittest.TestCase):
    def test_soporte_disjunto_es_seguro_y_el_comun_no(self) -> None:
        sop = {"a": ("x.py", "y.py"), "b": ("z.py",), "c": ("y.py", "w.py")}
        grafo = L.choques(sop)
        self.assertEqual(grafo["a"], {"c"})
        self.assertEqual(grafo["b"], set())

    def test_un_color_no_contiene_dos_ramas_adyacentes(self) -> None:
        sop = {f"r{i}": (f"{i}.py", "comun.py") for i in range(5)}
        sop["solo"] = ("unico.py",)
        grafo = L.choques(sop)
        for grupo in L.colorear(grafo):
            for i, a in enumerate(grupo):
                for b in grupo[i + 1 :]:
                    self.assertNotIn(b, grafo[a], f"{a} y {b} comparten archivo en el mismo lote")

    def test_la_cota_inferior_es_una_clique(self) -> None:
        sop = {"a": ("f.py",), "b": ("f.py",), "c": ("f.py",), "d": ("g.py",)}
        self.assertEqual(L.cota_inferior(sop), 3)

    # H17 (29-Nov-2026): la voraz alcanza la cota en 6 de 6 colas reales (gh-stack 4/4,
    # vite 33/33, curl 30/30, poetry 12/12, cli/cli 14/14, atlantis 71/71). No hay caso
    # medido con hueco; el falsador es un recibo con numero_de_lotes > cota_inferior.

    def test_ramas_todas_disjuntas_caben_en_un_lote(self) -> None:
        sop = {"a": ("a.py",), "b": ("b.py",), "c": ("c.py",)}
        grupos = L.colorear(L.choques(sop))
        self.assertEqual(len(grupos), 1)
        self.assertEqual(grupos[0], ("a", "b", "c"))

    def test_ramas_que_comparten_archivo_no_caben_juntas(self) -> None:
        sop = {"a": ("f.py",), "b": ("f.py",)}
        grupos = L.colorear(L.choques(sop))
        self.assertEqual(len(grupos), 2)

    def test_archivo_frente_a_directorio_tambien_es_arista(self) -> None:
        """`dw` y `dw/inner.txt` no comparten ruta y chocan: no caben en el mismo lote."""
        sop = {"a": ("dw",), "b": ("dw/inner.txt",), "c": ("otro.py",)}
        grafo = L.choques(sop)
        self.assertEqual(grafo["a"], {"b"})
        self.assertEqual(grafo["c"], set())
        grupos = L.colorear(grafo)
        for grupo in grupos:
            self.assertFalse({"a", "b"} <= set(grupo))


class ElLoteDeclaradoSeguroIntegraLimpio(unittest.TestCase):
    """El acto, no la predicción: se mergea el lote y se mira si choca."""

    def setUp(self) -> None:
        self.raiz = tempfile.mkdtemp(prefix="mlg-lotes-")
        g = lambda *a: _git(self.raiz, *a)  # noqa: E731
        g("init", "-q", "-b", "main")
        g("config", "user.email", "sonda@ejemplo")
        g("config", "user.name", "sonda")
        for nombre in ("a.py", "b.py", "c.py", "d.py"):
            with open(os.path.join(self.raiz, nombre), "w", encoding="utf-8") as f:
                f.write(CUERPO)
        g("add", "-A")
        g("commit", "-q", "-m", "tronco")

        # tres ramas sobre archivos distintos: lote seguro
        for nombre in ("a.py", "b.py", "c.py"):
            g("checkout", "-q", "-b", f"rama-{nombre[0]}", "main")
            with open(os.path.join(self.raiz, nombre), "w", encoding="utf-8") as f:
                f.write(CUERPO.replace("linea_0 = 0", f"linea_0 = {nombre!r}"))
            g("commit", "-q", "-am", f"toca {nombre}")

        # dos ramas sobre el mismo archivo: no seguras
        for etiqueta in ("uno", "dos"):
            g("checkout", "-q", "-b", f"choca-{etiqueta}", "main")
            with open(os.path.join(self.raiz, "d.py"), "w", encoding="utf-8") as f:
                f.write(CUERPO.replace("linea_0 = 0", f"linea_0 = {etiqueta!r}"))
            g("commit", "-q", "-am", f"toca d.py desde {etiqueta}")

        g("checkout", "-q", "main")

    def test_el_lote_seguro_se_integra_limpio_y_el_choque_no(self) -> None:
        refs = ["rama-a", "rama-b", "rama-c", "choca-uno", "choca-dos"]
        resultado = L.lotes(self.raiz, "main", refs)

        tres = {"rama-a", "rama-b", "rama-c"}
        seguros = [g for g in resultado.lotes if tres <= set(g)]
        self.assertEqual(len(seguros), 1, f"las tres disjuntas deben caber juntas: {resultado.lotes}")

        for grupo in resultado.lotes:
            self.assertFalse({"choca-uno", "choca-dos"} <= set(grupo), "las que comparten archivo no caben juntas")

        # El acto: integrar el lote declarado seguro, de verdad.
        g = lambda *a: _git(self.raiz, *a)  # noqa: E731
        g("checkout", "-q", "-B", "integracion", "main")
        for rama in seguros[0]:
            salida = subprocess.run(
                ["git", "-C", self.raiz, "merge", "--no-edit", rama],
                capture_output=True, text=True,
            )
            self.assertEqual(salida.returncode, 0, f"{rama} chocó dentro de un lote declarado seguro")

        # La contraprueba: las dos que comparten archivo sí chocan.
        g("checkout", "-q", "-B", "contraprueba", "main")
        g("merge", "--no-edit", "choca-uno")
        choque = subprocess.run(
            ["git", "-C", self.raiz, "merge", "--no-edit", "choca-dos"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(choque.returncode, 0, "el par declarado no seguro no chocó: la cota no mide nada")


class LaPrecondicionNoSeDeclaraSeMide(unittest.TestCase):
    """La trampa, en un repositorio de verdad: soporte disjunto y merge que choca.

    Una rama atrasada publica como *suyo* lo que el tronco ya cambió, así que su
    soporte la ve tocar archivos que no tocó. El par sale **seguro** por archivo y
    rompe al integrarse: el choque es del tronco, y el remedio es rebasar.
    """

    def setUp(self) -> None:
        self.raiz = tempfile.mkdtemp(prefix="mlg-precond-")
        g = lambda *a: _git(self.raiz, *a)  # noqa: E731
        g("init", "-q", "-b", "main")
        g("config", "user.email", "sonda@ejemplo")
        g("config", "user.name", "sonda")
        for nombre in ("x.py", "y.py"):
            with open(os.path.join(self.raiz, nombre), "w", encoding="utf-8") as f:
                f.write(CUERPO)
        g("add", "-A")
        g("commit", "-q", "-m", "tronco")

        # rama atrasada: cortada del tronco, toca x.py
        g("checkout", "-q", "-b", "atrasada", "main")
        self._escribe("x.py", "linea_0 = 'rama'")
        g("commit", "-q", "-am", "la rama toca x.py")

        # el tronco avanza sobre el mismo archivo: la rama queda atrás 1
        g("checkout", "-q", "main")
        self._escribe("x.py", "linea_0 = 'tronco'")
        g("commit", "-q", "-am", "el tronco toca x.py")

        # rama al día: cortada del tronco ya avanzado, toca y.py — soporte disjunto
        g("checkout", "-q", "-b", "aldia", "main")
        self._escribe("y.py", "linea_0 = 'aldia'")
        g("commit", "-q", "-am", "la otra toca y.py")
        g("checkout", "-q", "main")

    def _escribe(self, nombre: str, linea: str) -> None:
        ruta = os.path.join(self.raiz, nombre)
        with open(ruta, encoding="utf-8") as f:
            texto = f.read()
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto.replace("linea_0 = 0", linea))

    def test_atraso_cuenta_los_commits_del_tronco_que_la_rama_no_tiene(self) -> None:
        self.assertEqual(L.atraso(self.raiz, "main", ["atrasada", "aldia"]), {"atrasada": 1, "aldia": 0})

    def test_el_par_seguro_por_archivo_choca_y_la_precondicion_lo_delata(self) -> None:
        resultado = L.lotes(self.raiz, "main", ["atrasada", "aldia"])
        self.assertEqual(resultado.pares_seguros, 1, "soporte disjunto: el par se declara seguro")
        self.assertFalse(resultado.precondicion)
        self.assertEqual(resultado.rebasadas, 1)

        texto = L.texto(resultado, "main")
        self.assertIn("precondición INCUMPLIDA · 1 de 2 ramas atrasadas", texto)
        self.assertIn("atrasada(-1)", texto)

        # El acto: el par declarado seguro no sobrevive a un merge de verdad.
        choque = subprocess.run(
            ["git", "-C", self.raiz, "merge-tree", "--write-tree", "atrasada", "aldia"],
            capture_output=True, text=True,
        )
        self.assertNotEqual(choque.returncode, 0, "sin choque real el test no prueba nada")

    def test_sin_ramas_atrasadas_la_precondicion_se_publica_cumplida(self) -> None:
        resultado = L.lotes(self.raiz, "main", ["aldia"])
        self.assertTrue(resultado.precondicion)
        self.assertEqual(resultado.rebasadas, 1)
        self.assertIn("precondición CUMPLIDA · 1 de 1 ramas rebasadas al tronco", L.texto(resultado, "main"))


class ElReciboDelLotePublicaSuPropioHueco(unittest.TestCase):
    """H17: la voraz alcanzó la cota en las seis colas medidas (29-Nov-2026).

    Este banco es su falsador vivo. Un ciclo de cinco ramas —cada archivo compartido
    por exactamente dos— tiene ``χ = 3`` y ``ω = 2``: la voraz publica 3 lotes y la
    cota inferior es 2. El recibo tiene que publicar el hueco
    (``minimo_probado: false``) y el texto tiene que nombrarlo: publicar «mínimo»
    cuando no lo es es el falso verde en la dirección peligrosa.
    """

    CICLO = {
        "a": ("ab.py", "ea.py"),
        "b": ("ab.py", "bc.py"),
        "c": ("bc.py", "cd.py"),
        "d": ("cd.py", "de.py"),
        "e": ("de.py", "ea.py"),
    }

    def setUp(self) -> None:
        self.raiz = tempfile.mkdtemp(prefix="mlg-ciclo-")
        g = lambda *a: _git(self.raiz, *a)  # noqa: E731
        g("init", "-q", "-b", "main")
        g("config", "user.email", "sonda@ejemplo")
        g("config", "user.name", "sonda")
        for nombre in ("ab.py", "bc.py", "cd.py", "de.py", "ea.py"):
            with open(os.path.join(self.raiz, nombre), "w", encoding="utf-8") as f:
                f.write(CUERPO)
        g("add", "-A")
        g("commit", "-q", "-m", "tronco")
        for rama, rutas in self.CICLO.items():
            g("checkout", "-q", "-b", rama, "main")
            for ruta in rutas:
                with open(os.path.join(self.raiz, ruta), "w", encoding="utf-8") as f:
                    f.write(CUERPO.replace("linea_0 = 0", f"linea_0 = {rama!r}"))
            g("commit", "-q", "-am", f"{rama} toca {', '.join(rutas)}")
        g("checkout", "-q", "main")

    def _cli(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "merge_lattice_governor", "--repo", self.raiz,
             "--base", "main", "--lotes", *extra, "--ref", "a", "--ref", "b",
             "--ref", "c", "--ref", "d", "--ref", "e"],
            cwd=RAIZ, capture_output=True, text=True,
        )

    def test_el_ciclo_de_cinco_rompe_chi_igual_omega_y_el_recibo_lo_dice(self) -> None:
        resumen = tempfile.mktemp(suffix=".txt", prefix="mlg-resumen-")
        proc = self._cli("--json", "--resumen", resumen)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        datos = json.loads(proc.stdout)  # --json sigue en stdout aunque haya --resumen
        self.assertEqual(datos["cota_inferior"], 2, "cada archivo lo tocan dos ramas: clique de 2")
        self.assertEqual(datos["numero_de_lotes"], 3, "la voraz da 3 en el ciclo de cinco")
        self.assertFalse(datos["minimo_probado"], "con hueco 1 el recibo no puede declarar mínimo")
        with open(resumen, encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("la voraz da 3 y la cota inferior es 2", texto)
        os.unlink(resumen)

    def test_sin_json_el_resumen_es_el_mismo_texto_que_el_stdout(self) -> None:
        resumen = tempfile.mktemp(suffix=".txt", prefix="mlg-resumen-")
        proc = self._cli("--resumen", resumen)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(resumen, encoding="utf-8") as f:
            self.assertEqual(f.read(), proc.stdout)
        os.unlink(resumen)


if __name__ == "__main__":
    unittest.main()
