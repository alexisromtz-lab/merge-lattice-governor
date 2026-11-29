#!/usr/bin/env python3
"""El acto de publicar, con doble sonda pegada al acto.

``gate_salida_externa.py`` mide un borrador. Entre el borrador y GitHub queda un salto
que ninguna compuerta veía: el transporte. El 28-Nov-2026 ese salto rompió un mensaje
que ya estaba en verde —— ``gh api -f body=@borrador.md`` **no expande el ``@``**: publicó
la ruta literal de 17 caracteres. La compuerta no podía verlo porque midió el archivo,
no el byte que quedó en el hilo.

Este instrumento hace las cinco cosas en un acto y no deja ninguna a la memoria:

1. mide el borrador y **no publica** si hay defecto;
2. exige ``--recibo`` en cuanto el borrador trae una cifra: una cifra que no sale del
   recibo recalculado es ``FUERA_PROCEDENCIA`` (RC 5), y una cifra que sale del recibo
   pero está pegada al sintagma de otra fila es ``FUERA_ATRIBUCION`` (RC 6); ninguna de
   las dos llega a la red;
3. construye el payload **en proceso** —— el ``body`` es el texto, jamás una ruta;
4. relee el byte que quedó en GitHub y lo compara con el borrador línea por línea;
5. vuelve a medir el byte vivo, cifras incluidas.

Uso:
    python scripts/publicar_comentario.py --repo owner/nombre --issue 395 \\
        --archivo m.md --recibo evidencia/2026-11-28/gh-stack/recibo.json
    python scripts/publicar_comentario.py --repo owner/nombre --comentario 7245419970 \\
        --archivo m.md --recibo evidencia/2026-11-28/gh-stack/recibo.json --aplicar

Sin ``--aplicar`` sólo hace el pre-vuelo: publica a nadie y sale con RC 0.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_salida_externa as G  # noqa: E402

RC_OK = 0
RC_BORRADOR = 1
RC_NO_MEDIDO = 2
RC_TRANSPORTE = 3
RC_VIVO = 4
RC_PROCEDENCIA = 5
RC_ATRIBUCION = 6
RC_ARGUMENTOS = 20

# Un borrador que es una ruta y no un mensaje es el defecto del 28-Nov-2026 visto del
# otro lado: quien escribe ``@/tmp/x.md`` creyendo que el ``@`` lee el archivo.
RUTA_SUELTA = re.compile(r"^@?[~.\w/\\-]+\.(?:md|markdown|txt)$", re.IGNORECASE)


def cargar(ruta: str) -> str:
    return Path(ruta).read_text(encoding="utf-8")


def construir_payload(texto: str) -> dict[str, str]:
    """El payload de la API a partir del texto. Nunca de una ruta.

    Se construye aquí y no en la línea de comandos porque ``gh api -f`` interpreta
    ``@archivo`` como valor literal cuando el campo es crudo: el mensaje que se quería
    mandar se convierte en su propia ruta.
    """
    return {"body": texto}


def es_ruta_suelta(texto: str) -> bool:
    return bool(RUTA_SUELTA.match(texto.strip()))


def normalizar(texto: str) -> list[str]:
    """Líneas sin espacios a la derecha, sin líneas vacías al final.

    GitHub puede añadir un salto final al guardar; no reescribe la prosa. Comparar
    normalizado no perdona una truncación, que es lo que hay que ver.
    """
    lineas = [linea.rstrip() for linea in texto.replace("\r\n", "\n").split("\n")]
    while lineas and not lineas[-1]:
        lineas.pop()
    return lineas


def comparar(borrador: str, vivo: str) -> list[str]:
    """Defectos si el byte publicado no es el borrador. Vacío si coinciden."""
    esperado, publicado = normalizar(borrador), normalizar(vivo)
    if esperado == publicado:
        return []
    defectos = [
        f"el byte publicado no es el borrador: {len(esperado)} líneas esperadas, "
        f"{len(publicado)} publicadas ({len(borrador)} vs {len(vivo)} caracteres)"
    ]
    for numero, (a, b) in enumerate(zip(esperado, publicado), start=1):
        if a != b:
            defectos.append(f"primera divergencia en la línea {numero}: esperado {a!r}, publicado {b!r}")
            break
    return defectos


def _gh(argumentos: list[str], payload: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", *argumentos],
        input=None if payload is None else json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=180,
    )


def publicar(repo: str, texto: str, issue: int | None, comentario: int | None) -> dict[str, object]:
    payload = construir_payload(texto)
    if comentario is not None:
        orden = ["api", "-X", "PATCH", f"repos/{repo}/issues/comments/{comentario}", "--input", "-"]
    else:
        orden = ["api", f"repos/{repo}/issues/{issue}/comments", "--input", "-"]
    salida = _gh(orden, payload)
    if salida.returncode != 0:
        raise SystemExit(f"NO_PUBLICADO: gh api salió {salida.returncode}: {salida.stderr.strip()}")
    dato = json.loads(salida.stdout or "{}")
    return {"id": dato.get("id"), "url": dato.get("html_url")}


def leer_vivo(repo: str, comentario: int) -> str:
    salida = _gh(["api", f"repos/{repo}/issues/comments/{comentario}", "--jq", ".body"])
    if salida.returncode != 0:
        raise SystemExit(f"NO_MEDIDO: no se pudo releer el comentario {comentario}: {salida.stderr.strip()}")
    return salida.stdout


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publica un comentario y verifica el byte vivo.")
    parser.add_argument("--repo", required=True, help="destinatario owner/nombre")
    parser.add_argument("--archivo", required=True, help="borrador a publicar")
    parser.add_argument(
        "--recibo",
        help="recibo que tiene que sostener cada cifra; obligatorio si el borrador trae alguna",
    )
    destino = parser.add_mutually_exclusive_group(required=True)
    destino.add_argument("--issue", type=int, help="número de issue donde comentar")
    destino.add_argument("--comentario", type=int, help="id de comentario a editar en sitio")
    parser.add_argument("--aplicar", action="store_true", help="sin esto, sólo pre-vuelo")
    args = parser.parse_args(list(argv) if argv is not None else None)

    texto = cargar(args.archivo)
    if not texto.strip():
        print(f"BORRADOR_VACIO: {args.archivo} no tiene texto que publicar")
        return RC_ARGUMENTOS
    if es_ruta_suelta(texto):
        print(f"BORRADOR_ES_UNA_RUTA: {args.archivo} contiene {texto.strip()!r} y no un mensaje")
        return RC_ARGUMENTOS

    cifras = G.literales(texto)
    if cifras and not args.recibo:
        print(
            f"NO_MEDIDO: el borrador trae {len(cifras)} cifra(s) "
            f"({', '.join(token for _, token, _ in cifras[:5])}) y no hay --recibo que las sostenga"
        )
        return RC_NO_MEDIDO
    try:
        recibo = G.cargar_recibo(args.recibo) if args.recibo else None
    except (OSError, json.JSONDecodeError) as fallo:
        print(f"RECIBO_ILEGIBLE: {args.recibo}: {fallo}")
        return RC_ARGUMENTOS

    previo = G.medir(texto, args.repo, recibo=recibo)
    if previo["bloqueantes"]:
        print(f"NO_PUBLICADO: la compuerta bloquea por {', '.join(previo['bloqueantes'])}")
        for clase in previo["bloqueantes"]:
            for fallo in previo["clases"][clase]:  # type: ignore[index]
                print(f"  - {clase}: {fallo}")
        if previo["rc"] in (RC_PROCEDENCIA, RC_ATRIBUCION):
            return int(previo["rc"])
        return RC_BORRADOR
    if previo["rc"] == RC_NO_MEDIDO:
        print(f"NO_MEDIDO: {previo['no_medido']}")
        return RC_NO_MEDIDO

    donde = f"comentario {args.comentario}" if args.comentario else f"issue {args.issue}"
    trazadas = f" · {len(cifras)} cifras contra el recibo" if cifras else " · sin cifras"
    if not args.aplicar:
        print(
            f"SIN_APLICAR: {args.repo} {donde} · {len(texto)} caracteres · "
            f"{previo['palabras']} palabras · compuerta en verde{trazadas}"
        )
        return RC_OK

    hecho = publicar(args.repo, texto, args.issue, args.comentario)
    vivo = leer_vivo(args.repo, int(hecho["id"]))

    divergencias = comparar(texto, vivo)
    if divergencias:
        print(f"TRANSPORTE_DIVERGENTE: {hecho['url']}")
        for fallo in divergencias:
            print(f"  - {fallo}")
        return RC_TRANSPORTE

    posterior = G.medir(vivo, args.repo, recibo=recibo)
    if posterior["bloqueantes"]:
        print(f"VIVO_NO_PASA: {hecho['url']} rompió {', '.join(posterior['bloqueantes'])}")
        return RC_VIVO
    if posterior["rc"] == RC_NO_MEDIDO:
        print(f"NO_MEDIDO en el byte vivo: {posterior['no_medido']}")
        return RC_NO_MEDIDO

    print(
        f"PUBLICADO Y VERIFICADO: {hecho['url']} · {len(vivo.rstrip())} caracteres · "
        f"{posterior['palabras']} palabras · dos compuertas en verde"
        + (f" · {len(cifras)} cifras contra el recibo" if cifras else "")
    )
    return RC_OK


if __name__ == "__main__":
    raise SystemExit(main())
