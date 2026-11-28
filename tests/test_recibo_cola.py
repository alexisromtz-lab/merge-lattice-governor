"""La fábrica de recibos: un cálculo puro, un cableado real, ninguna red.

Lo que este banco fija:

* la antigüedad de la cola distingue «sin cola» (``null``) de «cero días»;
* el cuello de botella cuenta ramas por ruta y ordena por lo que bloquea;
* la tasa de bloqueo se mide sobre lo **medido**, así que un ``NO_MEDIDO``
  en el numerador no aparece como limpio;
* ``medir`` habla con el gobernador por su CLI y devuelve su JSON, contra un
  repositorio git real: si el contrato de banderas cambia, esta prueba cae.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import recibo_cola as RC  # noqa: E402

AHORA = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)


def _pr(numero: int, dias: float) -> dict:
    creado = datetime.fromtimestamp(AHORA.timestamp() - dias * 86400, timezone.utc)
    return {
        "number": numero,
        "createdAt": creado.isoformat().replace("+00:00", "Z"),
        "isDraft": False,
    }


class Antiguedad(unittest.TestCase):
    def test_15_antiguedad_distingue_sin_cola_de_cero_dias(self) -> None:
        self.assertEqual(
            RC.antiguedad([], AHORA), {"mediana": None, "p90": None, "maxima": None}
        )
        una = RC.antiguedad([_pr(1, 0.0)], AHORA)
        self.assertEqual(una["mediana"], 0.0)
        self.assertEqual(una["maxima"], 0.0)

    def test_16_antiguedad_ordena_antes_de_cortar_el_p90(self) -> None:
        prs = [_pr(i, d) for i, d in enumerate([30, 1, 90, 4, 12], start=1)]
        m = RC.antiguedad(prs, AHORA)
        self.assertEqual(m["mediana"], 12.0)
        self.assertEqual(m["maxima"], 90.0)
        self.assertLessEqual(m["mediana"], m["p90"])
        self.assertLessEqual(m["p90"], m["maxima"])


class Recibo(unittest.TestCase):
    def test_17_cuellos_cuenta_ramas_y_ordena_por_lo_que_bloquea(self) -> None:
        medicion = {
            "prescripcion": [
                {"chocan": ["a.py", "b.py"]},
                {"chocan": ["a.py"]},
                {"chocan": []},
                {"chocan": None},
            ]
        }
        self.assertEqual(
            RC.cuellos(medicion),
            [{"ruta": "a.py", "ramas": 2}, {"ruta": "b.py", "ramas": 1}],
        )

    def test_18_tasa_de_bloqueo_se_mide_sobre_lo_medido_no_sobre_la_cola(self) -> None:
        medicion = {
            "version": "0.10.3",
            "particion": {
                "REBASE_LIMPIO": 3,
                "BLOQUEADO_POR_TRONCO": 1,
                "NO_MEDIDO": 6,
                "AL_DIA": 0,
                "SIN_TRABAJO": 0,
            },
            "numero_de_lotes": 4,
            "cota_inferior": 1,
            "minimo_probado": True,
            "pares": {"total": 45, "seguros": 40, "no_seguros": 5},
        }
        prs = [_pr(i, 1.0) for i in range(10)]
        r = RC.recibo("owner/repo", medicion, prs, "0" * 40, "main", 9.0, "cmd", AHORA)
        self.assertEqual(r["tasa_bloqueo"], 0.25, "1 de 4 medidos, no de 10 abiertos")
        self.assertEqual(
            r["procedencia"]["md5_crudo"],
            RC.hashlib.md5(
                json.dumps(medicion, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest(),
        )
        texto = RC.markdown(r)
        self.assertIn("25.0%", texto)
        self.assertIn("Qué no afirma", texto)

    def test_19_medir_habla_con_el_gobernador_por_su_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            def git(*args: str) -> None:
                subprocess.run(
                    ["git", *args], cwd=tmp_path, check=True, capture_output=True
                )

            git("init", "-q", "-b", "main")
            git("config", "user.email", "bank@example.invalid")
            git("config", "user.name", "banco")
            (tmp_path / "comun.py").write_text("uno = 1\n")
            git("add", "-A")
            git("commit", "-qm", "tronco")
            git("branch", "tema")
            (tmp_path / "comun.py").write_text("uno = 2\n")
            git("commit", "-qam", "el tronco mueve la misma linea")
            git("checkout", "-q", "tema")
            (tmp_path / "comun.py").write_text("uno = 999\n")
            git("commit", "-qam", "la rama mueve la misma linea")

            medicion, transcurrido, comando = RC.medir(
                tmp_path, "main", ["main", "tema"], jobs=1
            )

            self.assertEqual(medicion["schema"], "merge-lattice-governor/1")
            self.assertGreaterEqual(transcurrido, 0)
            self.assertIn("--lotes", comando)
            self.assertIn("--prescribir", comando)
            self.assertEqual(medicion["particion"]["BLOQUEADO_POR_TRONCO"], 1)
            self.assertEqual(
                sum(medicion["particion"].values()), 2, "cada ref se clasifica una vez"
            )


if __name__ == "__main__":
    unittest.main()

