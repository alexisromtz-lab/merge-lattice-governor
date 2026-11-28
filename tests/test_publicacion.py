"""La publicación medida: la guarda de etiqueta y el flujo que la invoca.

`pypa/gh-action-pypi-publish` no se puede ejercitar desde un test —publicar
de verdad es el acto que se quiere impedir—, así que lo que se mide es lo que
sí decide: la guarda, en los dos sentidos, y la forma del flujo (sólo tags,
OIDC, guarda antes de subir). El resto es una frontera declarada.
"""

from __future__ import annotations

import hashlib
import pathlib
import subprocess
import sys
import tempfile
import unittest

from merge_lattice_governor import __version__

RAIZ = pathlib.Path(__file__).resolve().parent.parent
GUARDA = RAIZ / "scripts" / "verificar_etiqueta.py"
SELLO = RAIZ / "scripts" / "sellar_notas.py"
FLUJO = RAIZ / ".github" / "workflows" / "publicar.yml"
PORTADA = RAIZ / "README.md"


def corre(*args: str) -> tuple[int, str]:
    r = subprocess.run(
        [sys.executable, str(GUARDA), *args],
        capture_output=True, text=True, cwd=str(RAIZ),
        env={"PATH": "/usr/bin:/bin", "HOME": "/tmp"},
    )
    return r.returncode, (r.stdout + r.stderr).strip()


def corre_sello(*args: str) -> tuple[int, str]:
    r = subprocess.run(
        [sys.executable, str(SELLO), *args],
        capture_output=True, text=True, cwd=str(RAIZ),
        env={"PATH": "/usr/bin:/bin", "HOME": "/tmp"},
    )
    return r.returncode, (r.stdout + r.stderr).strip()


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


class GuardaDeEtiqueta(unittest.TestCase):
    """El nombre y el objeto: la guarda muerde en los dos sentidos."""

    def setUp(self) -> None:
        self._caja = tempfile.TemporaryDirectory()
        self.raiz = pathlib.Path(self._caja.name)
        git(self.raiz, "init", "-q")
        (self.raiz / "a.txt").write_text("uno\n")
        git(self.raiz, "add", "a.txt")
        git(self.raiz, "commit", "-q", "-m", "primero")

    def tearDown(self) -> None:
        self._caja.cleanup()

    def test_la_etiqueta_que_cuadra_y_es_anotada_pasa(self) -> None:
        git(self.raiz, "tag", "-a", f"v{__version__}", "-m", "corte")
        rc, salida = corre(f"v{__version__}", "--raiz", str(self.raiz))
        self.assertEqual(0, rc, salida)

    def test_la_que_cuadra_por_nombre_pero_es_ligera_para(self) -> None:
        git(self.raiz, "tag", f"v{__version__}")
        rc, salida = corre(f"v{__version__}", "--raiz", str(self.raiz))
        self.assertEqual(1, rc, salida)
        self.assertIn("'commit'", salida)

    def test_sin_la_ref_en_el_arbol_es_no_medido(self) -> None:
        rc, salida = corre(f"v{__version__}", "--raiz", str(self.raiz))
        self.assertEqual(2, rc, salida)
        self.assertIn("NO_MEDIDO", salida)

    def test_sin_arbol_git_es_no_medido(self) -> None:
        sin_git = pathlib.Path(self._caja.name) / "sin-git"
        sin_git.mkdir()
        rc, salida = corre(f"v{__version__}", "--raiz", str(sin_git))
        self.assertEqual(2, rc, salida)
        self.assertIn("NO_MEDIDO", salida)

    def test_la_etiqueta_que_no_cuadra_para(self) -> None:
        git(self.raiz, "tag", "-a", f"v{__version__}", "-m", "corte")
        for mala in ("v9.9.9", __version__, f"v{__version__}-rc1"):
            with self.subTest(etiqueta=mala):
                rc, salida = corre(mala, "--raiz", str(self.raiz))
                self.assertEqual(1, rc, salida)

    def test_sin_etiqueta_no_hay_publicacion(self) -> None:
        rc, salida = corre()
        self.assertEqual(2, rc, salida)


class FormaDelFlujo(unittest.TestCase):
    def setUp(self) -> None:
        self.texto = FLUJO.read_text(encoding="utf-8")

    def test_solo_dispara_en_etiquetas(self) -> None:
        # Una versión exacta publica. `v` y `v0` son alias ligeros del canal: moverlos
        # no puede disparar un release (medido el 28-Nov-2026: dos rojos por alias).
        self.assertIn('tags: ["v[0-9]+.[0-9]+.[0-9]+"]', self.texto)
        self.assertNotIn('tags: ["v*"]', self.texto)
        self.assertNotIn("branches:", self.texto)

    def test_la_guarda_corre_antes_de_construir_y_subir(self) -> None:
        guarda = self.texto.index("verificar_etiqueta.py")
        construir = self.texto.index("python -m build")
        subir = self.texto.index("pypa/gh-action-pypi-publish")
        self.assertLess(guarda, construir)
        self.assertLess(construir, subir)

    def test_publica_por_oidc_sin_token_estatico(self) -> None:
        self.assertIn("id-token: write", self.texto)
        self.assertIn("environment: pypi", self.texto)
        for prohibido in ("PYPI_API_TOKEN", "password:", "TWINE_PASSWORD"):
            self.assertNotIn(prohibido, self.texto)

    def test_el_wheel_se_adjunta_al_release_antes_de_pypi(self) -> None:
        """La puerta que no pide credenciales no puede depender de la que sí."""
        self.assertIn("contents: write", self.texto)
        adjuntar = self.texto.index("gh release upload")
        pypi = self.texto.index("pypa/gh-action-pypi-publish")
        self.assertLess(adjuntar, pypi)

    def test_pypi_esta_apagado_hasta_que_exista_el_publicador(self) -> None:
        """Sin `pending publisher` el paso falla: encenderlo es un acto, no un default."""
        lineas = self.texto.splitlines()
        pypi = next(i for i, l in enumerate(lineas) if "pypa/gh-action-pypi-publish" in l)
        contexto = "\n".join(lineas[max(0, pypi - 2):pypi])
        self.assertIn("if: vars.PUBLICAR_PYPI == 'si'", contexto)

    def test_las_notas_se_sellan_antes_de_pypi(self) -> None:
        """La etiqueta publica lo que su portada promete antes de pedir cuenta."""
        sellar = self.texto.index("sellar_notas.py")
        pypi = self.texto.index("pypa/gh-action-pypi-publish")
        subir = self.texto.index("gh release upload")
        self.assertLess(subir, sellar)
        self.assertLess(sellar, pypi)


class SelloDeNotas(unittest.TestCase):
    """Las notas del release citan el mismo artefacto que la portada.

    Un release cuya nota no dice el hash ni el comando envejece respecto al
    `README.md`: dos páginas del mismo proyecto afirmando cosas distintas.
    """

    def setUp(self) -> None:
        self.dist = tempfile.TemporaryDirectory()
        self.addCleanup(self.dist.cleanup)
        self.wheel = pathlib.Path(self.dist.name) / (
            f"merge_lattice_governor-{__version__}-py3-none-any.whl"
        )
        self.wheel.write_bytes(b"no es un zip; lo que se mide es su huella\n")

    def test_el_sello_cita_el_artefacto_que_la_portada_promete(self) -> None:
        rc, texto = corre_sello(f"v{__version__}", "--dist", self.dist.name)
        self.assertEqual(0, rc, texto)
        self.assertIn(hashlib.sha256(self.wheel.read_bytes()).hexdigest(), texto)
        self.assertIn(self.wheel.name, texto)

        uvx = next(
            l for l in PORTADA.read_text(encoding="utf-8").splitlines() if "uvx --from" in l
        )
        url_portada = uvx.split("uvx --from ", 1)[1].split(" ", 1)[0]
        self.assertIn(f"uvx --from {url_portada}", texto, "el sello y la portada citan la misma URL")

    def test_correr_dos_veces_no_duplica_el_sello(self) -> None:
        rc, primera = corre_sello(f"v{__version__}", "--dist", self.dist.name)
        self.assertEqual(0, rc, primera)
        previo = pathlib.Path(self.dist.name) / "previo.md"
        previo.write_text(primera + "\n", encoding="utf-8")
        rc, segunda = corre_sello(
            f"v{__version__}", "--dist", self.dist.name, "--previo", str(previo)
        )
        self.assertEqual(0, rc, segunda)
        self.assertEqual(primera, segunda, "el sello se escribe una sola vez")

    def test_un_sello_viejo_no_sobrevive_a_reconstruir_el_artefacto(self) -> None:
        """Si el wheel cambia, la nota no puede seguir citando el hash anterior."""
        rc, primera = corre_sello(f"v{__version__}", "--dist", self.dist.name)
        self.assertEqual(0, rc, primera)
        previo = pathlib.Path(self.dist.name) / "previo.md"
        previo.write_text(primera + "\n", encoding="utf-8")
        self.wheel.write_bytes(b"otros bytes, otro artefacto\n")
        rc, salida = corre_sello(
            f"v{__version__}", "--dist", self.dist.name, "--previo", str(previo)
        )
        self.assertEqual(1, rc, salida)

    def test_una_etiqueta_ajena_no_se_sella(self) -> None:
        rc, salida = corre_sello("v9.9.9", "--dist", self.dist.name)
        self.assertEqual(1, rc, salida)
