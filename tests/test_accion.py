"""La acción compuesta: el RC del gobernador tiene que ser el RC del paso.

Un `action.yml` que publica el RC y sale con 0 convierte un plan insolvente en un check
verde: el mismo falso verde que el paquete mide en el eje de los merges. Estas pruebas
corren el cuerpo real de la acción (`scripts/accion.sh`) sin GitHub, y comprueban que
`action.yml` declara exactamente las entradas que ese cuerpo lee.
"""

from __future__ import annotations

import json
import os
import re
import pathlib
import subprocess
import sys
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
ACCION = RAIZ / "scripts" / "accion.sh"
APP = "\n".join(f"v{i} = {i}" for i in range(60)) + "\n"


def _git(repo: pathlib.Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()


class Repo(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self._tmp.name) / "sujeto"
        self.path.mkdir()
        _git(self.path, "init", "-q", "-b", "main")
        _git(self.path, "config", "user.email", "t@t")
        _git(self.path, "config", "user.name", "t")
        (self.path / "app.py").write_text(APP)
        _git(self.path, "add", "-A")
        _git(self.path, "commit", "-qm", "base")
        for rama, linea in (("a", 0), ("b", 20), ("c", 40)):
            _git(self.path, "checkout", "-q", "-b", rama, "main")
            actual = (self.path / "app.py").read_text()
            (self.path / "app.py").write_text(
                actual.replace(f"v{linea} = {linea}", f"v{linea} = {linea}00")
            )
            (self.path / f"nota_{rama}.py").write_text(f"# {rama}\n")
            _git(self.path, "add", "-A")
            _git(self.path, "commit", "-qm", rama)
        _git(self.path, "checkout", "-q", "main")

        # El cuerpo de la acción llama al comando instalado; aquí se le da un shim.
        self.bin = pathlib.Path(self._tmp.name) / "bin"
        self.bin.mkdir()
        shim = self.bin / "merge-lattice-governor"
        shim.write_text(
            "#!/bin/sh\nexec \"%s\" -m merge_lattice_governor \"$@\"\n" % sys.executable
        )
        shim.chmod(0o755)
        # Un `gh` de mentira para la vía sin clon: dos respuestas, ninguna red. La cola
        # que lee y la que la API declara se separan por entorno, para poder truncarla.
        gh = self.bin / "gh"
        gh.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "if 'graphql' in sys.argv[1:]:\n"
            "    print(os.environ.get('GH_TOTAL', '3'))\n"
            "    sys.exit(0)\n"
            "medidos = int(os.environ.get('GH_MEDIDOS', '3'))\n"
            "print(json.dumps([{'number': i, 'title': f'p{i}', 'headRefName': f'p{i}',\n"
            "  'headRepositoryOwner': {'login': 'x'},\n"
            "  'files': [{'path': f'a/{i}.txt'}]} for i in range(1, medidos + 1)]))\n"
        )
        gh.chmod(0o755)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def corre(self, **entorno: str) -> subprocess.CompletedProcess:
        env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "GITHUB_WORKSPACE": str(self.path),
            "INPUT_BASE": "main",
            "INPUT_HOLGURA": "0",
            "INPUT_REFS": "a,b,c",
        }
        env.update(entorno)
        env = {k: v for k, v in env.items() if v != ""}
        return subprocess.run(
            ["bash", str(ACCION)], env=env, capture_output=True, text=True, check=False
        )

    def test_plan_solvente_sale_cero_y_ordena_las_tres(self) -> None:
        proc = self.corre()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("PLAN EXACTO · 3/3 integradas", proc.stdout)

    def test_plan_insolvente_sale_uno_para_que_el_check_no_finja_verde(self) -> None:
        proc = self.corre(INPUT_HOLGURA="-100")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)

    def test_sin_holgura_es_rc_dos_y_lo_dice(self) -> None:
        proc = self.corre(INPUT_HOLGURA="")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("falta el input holgura-inicial", proc.stderr)

    def test_sin_refs_tambien_es_rc_dos(self) -> None:
        proc = self.corre(INPUT_REFS="")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("falta el input refs", proc.stderr)

    def test_salida_json_escribe_el_informe_y_conserva_el_rc(self) -> None:
        destino = pathlib.Path(self._tmp.name) / "artefactos" / "plan.json"
        proc = self.corre(INPUT_SALIDA_JSON=str(destino))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        datos = json.loads(destino.read_text())
        self.assertEqual(len(datos["ramas"]), 3)
        self.assertEqual(len(datos["plan"]["orden"]), 3)
        self.assertTrue(datos["plan"]["exacto"])

    def test_los_refs_admiten_coma_y_espacio(self) -> None:
        por_coma = self.corre(INPUT_REFS="a,b,c")
        por_espacio = self.corre(INPUT_REFS="a b c")
        self.assertEqual(por_coma.returncode, 0, por_coma.stderr)
        self.assertEqual(por_espacio.returncode, 0, por_espacio.stderr)

    def test_lotes_no_pide_cubeta_y_agrupa_sin_merge(self) -> None:
        proc = self.corre(INPUT_HOLGURA="", INPUT_LOTES="true")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("falta el input holgura-inicial", proc.stderr)
        self.assertIn("LOTES ·", proc.stdout)
        self.assertIn("precondición CUMPLIDA · 3 de 3 ramas rebasadas al tronco", proc.stdout)

    def test_lotes_en_argumentos_tambien_exime_de_la_cubeta(self) -> None:
        proc = self.corre(INPUT_HOLGURA="", INPUT_ARGUMENTOS="--lotes")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("LOTES ·", proc.stdout)

    def test_sin_cubeta_y_sin_modo_que_la_exima_sigue_siendo_rc_dos(self) -> None:
        proc = self.corre(INPUT_HOLGURA="", INPUT_ARGUMENTOS="--prioridad a=2")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("falta el input holgura-inicial", proc.stderr)

    def test_prescribir_en_argumentos_tambien_exime_de_la_cubeta(self) -> None:
        proc = self.corre(INPUT_HOLGURA="", INPUT_ARGUMENTOS="--prescribir")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("falta el input holgura-inicial", proc.stderr)
        self.assertIn("PRESCRIPCIÓN", proc.stdout)

    def _outputs(self, **entorno: str) -> dict[str, str]:
        ruta = pathlib.Path(self._tmp.name) / "gh_output"
        ruta.write_text("")
        proc = self.corre(GITHUB_OUTPUT=str(ruta), **entorno)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return dict(
            linea.split("=", 1) for linea in ruta.read_text().splitlines() if "=" in linea
        )

    def test_lotes_publica_el_certificado_del_recibo_en_los_outputs(self) -> None:
        """El número de corridas viaja con su cota: sin cota, «3 lotes» es una cifra suelta."""
        salida = self._outputs(INPUT_HOLGURA="", INPUT_LOTES="true")
        self.assertEqual(salida["lotes"], "3")
        self.assertEqual(salida["cota_inferior"], "3")
        self.assertEqual(salida["minimo_probado"], "true", "3 == 3: la voraz alcanza la cota")
        self.assertEqual(salida["precondicion"], "true", "las tres ramas salen del tronco")

    def test_sin_lotes_no_inventa_un_cero_que_el_recibo_no_trae(self) -> None:
        salida = self._outputs()
        self.assertNotIn("lotes", salida)
        self.assertNotIn("cota_inferior", salida)
        self.assertNotIn("minimo_probado", salida)

    def test_el_plan_aparece_en_el_summary_del_paso(self) -> None:
        ruta = pathlib.Path(self._tmp.name) / "summary"
        ruta.write_text("")
        proc = self.corre(INPUT_HOLGURA="", INPUT_LOTES="true", GITHUB_STEP_SUMMARY=str(ruta))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        texto = ruta.read_text()
        self.assertIn("LOTES · 3 corrida(s) de CI", texto)
        self.assertIn("cota inferior del número de lotes: 3", texto)
        self.assertIn("LOTES ·", proc.stdout, "el log sigue leyéndose sin abrir el Summary")

    def test_con_salida_json_el_archivo_es_el_recibo_y_el_plan_vive_en_el_summary(self) -> None:
        destino = pathlib.Path(self._tmp.name) / "artefactos" / "lotes.json"
        ruta = pathlib.Path(self._tmp.name) / "summary_json"
        ruta.write_text("")
        proc = self.corre(
            INPUT_HOLGURA="", INPUT_LOTES="true",
            INPUT_SALIDA_JSON=str(destino), GITHUB_STEP_SUMMARY=str(ruta),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        datos = json.loads(destino.read_text())
        self.assertEqual(datos["numero_de_lotes"], 3)
        self.assertNotIn("LOTES ·", proc.stdout, "el log no repite lo que ya es un artefacto")
        self.assertIn("LOTES ·", ruta.read_text())

    def test_la_cola_truncada_hace_que_el_check_salga_dos(self) -> None:
        """La guarda COLA_TRUNCADA, alcanzable desde la acción: si no, la entrada es decorativa."""
        proc = self.corre(INPUT_COLA="x/y", GH_MEDIDOS="3", GH_TOTAL="5")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("COLA_TRUNCADA", proc.stderr)
        self.assertIn("medidos=3", proc.stderr)
        self.assertIn("total=5", proc.stderr)

    def test_el_parcial_declarado_pasa_y_sella_el_recibo(self) -> None:
        destino = pathlib.Path(self._tmp.name) / "artefactos" / "cola.json"
        proc = self.corre(
            INPUT_COLA="x/y", INPUT_PERMITIR_PARCIAL="true",
            INPUT_SALIDA_JSON=str(destino), GH_MEDIDOS="3", GH_TOTAL="5",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("COLA_TRUNCADA", proc.stderr, "aceptarlo no es borrarlo")
        datos = json.loads(destino.read_text())
        self.assertEqual({"medidos": 3, "total": 5, "parcial": True}, datos["completitud"])


class DeclaracionDeLaAccion(unittest.TestCase):
    """`action.yml` y el cuerpo no pueden declarar contratos distintos.

    Se lee el YAML sin PyYAML a propósito: el paquete declara **cero dependencias**, y
    una suite que necesita `import yaml` deja el CI en rojo con el paquete sano (pasó en
    la 0.4.0, tres errores en 3.11 y 3.12 con 108 tests recogidos).
    """

    def setUp(self) -> None:
        self.texto = (RAIZ / "action.yml").read_text()

    def _bloque(self, nombre: str) -> str:
        desde = self.texto.index(f"\n{nombre}:\n") + len(nombre) + 3
        resto = self.texto[desde:]
        corte = re.search(r"^\S", resto, re.MULTILINE)
        return resto[: corte.start()] if corte else resto

    def _claves(self, nombre: str) -> set[str]:
        """Claves de primer nivel del bloque: dos espacios de sangría, sin hijos."""
        return {
            linea.split(":", 1)[0].strip()
            for linea in self._bloque(nombre).splitlines()
            if linea.startswith("  ") and not linea.startswith("    ") and linea.strip().endswith(":")
        }

    def test_declara_las_entradas_que_el_cuerpo_lee(self) -> None:
        self.assertEqual(
            self._claves("inputs"),
            {"holgura-inicial", "refs", "cola", "permitir-parcial", "base", "repo", "ratio",
             "banda", "lotes", "argumentos", "salida-json"},
        )

    def test_declara_como_salidas_exactamente_lo_que_el_paso_publica(self) -> None:
        """Una salida declarada sin productor es un `null` que el consumidor lee como cero."""
        self.assertEqual(
            self._claves("outputs"),
            {"rc", "lotes", "cota_inferior", "minimo_probado", "precondicion"},
        )
        for salida in self._claves("outputs"):
            self.assertIn(
                "value: ${{ steps.plan.outputs.%s }}" % salida,
                self.texto,
                f"la salida {salida} no está cableada al paso que la produce",
            )

    def test_el_paso_del_plan_sale_con_el_rc_del_gobernador(self) -> None:
        self.assertEqual(self.texto.count("id: plan"), 1,
                         "sin id=plan, outputs.rc no tiene de dónde leer")
        publica = self.texto.index('echo "rc=$rc" >> "$GITHUB_OUTPUT"')
        sale = self.texto.index("exit $rc", publica)
        self.assertGreater(sale, publica, "publicar el RC y salir con 0 es un verde falso")
        self.assertIn("value: ${{ steps.plan.outputs.rc }}", self.texto)

    def test_instala_el_paquete_de_esta_accion_y_no_de_un_remoto(self) -> None:
        self.assertEqual(self.texto.count("pip install"), 1)
        self.assertIn("${{ github.action_path }}", self.texto)
        self.assertNotIn("git+https", self.texto)


if __name__ == "__main__":
    unittest.main()
