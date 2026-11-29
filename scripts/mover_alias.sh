#!/usr/bin/env bash
# Mueve los alias flotantes (v0 y su heredado v) al commit de una versión exacta.
#
# El alias tiene que quedar como etiqueta LIGERA sobre el **commit**. Si apunta al
# objeto `tag` de la versión —`git tag -f v0 v0.10.8`, sin `^{commit}`—, el censo
# lo reprueba con `flotante 'tag': un puntero que se mueve no puede llevar fecha
# propia` y el `ci` de la etiqueta recién publicada se pone rojo: el canal queda
# roto justo cuando el release ya está afuera (medido el 29-Nov-2026, tres rojos
# al mover los alias de v0.10.8).
#
# Sin `--empujar` no toca el remoto: mover el canal es un acto y se declara.
set -euo pipefail

version="${1:-}"
if [ -z "$version" ]; then
  echo "uso: mover_alias.sh vX.Y.Z [--empujar]" >&2
  exit 20
fi
empujar=0
[ "${2:-}" = "--empujar" ] && empujar=1

tipo=$(git cat-file -t "refs/tags/$version" 2>/dev/null) || {
  echo "mover_alias: no hay etiqueta $version en este árbol" >&2
  exit 1
}
if [ "$tipo" != "tag" ]; then
  echo "mover_alias: $version es '$tipo', no 'tag': una versión exacta se publica anotada" >&2
  exit 1
fi

commit=$(git rev-parse "$version^{commit}")
for alias in v0 v; do
  git tag -f "$alias" "$commit" >/dev/null
  medido=$(git cat-file -t "$alias")
  if [ "$medido" != "commit" ]; then
    echo "mover_alias: $alias quedó como '$medido' y debe ser 'commit'" >&2
    exit 1
  fi
  echo "ALIAS · $alias -> ${commit:0:7} · $medido"
done

if [ "$empujar" -eq 1 ]; then
  git push -f origin refs/tags/v0 refs/tags/v
else
  echo "SIN EMPUJAR · repetir con --empujar para mover el canal remoto"
fi
