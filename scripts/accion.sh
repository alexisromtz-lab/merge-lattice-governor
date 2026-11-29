#!/usr/bin/env bash
# Cuerpo de la acción compuesta: arma el argv desde las entradas y devuelve el RC del
# gobernador sin traducirlo. Un RC traducido aquí sería un segundo contrato que puede
# divergir del primero; el que manda es el del CLI.
#
# Corrible fuera de CI con las mismas variables que declara action.yml:
#   INPUT_BASE=origin/main INPUT_HOLGURA=46.62 INPUT_REFS="origin/pr-1 origin/pr-2" \
#   GITHUB_WORKSPACE=$PWD scripts/accion.sh
set -uo pipefail

repo="${INPUT_REPO:-${GITHUB_WORKSPACE:-$PWD}}"
base="${INPUT_BASE:-origin/main}"
holgura="${INPUT_HOLGURA:-}"
refs="${INPUT_REFS:-}"
extra="${INPUT_ARGUMENTOS:-}"
salida="${INPUT_SALIDA_JSON:-}"
lotes="${INPUT_LOTES:-}"

# Modo cola: la población la declara la API, así que `refs` y la cubeta no aplican.
# Sin esta rama, la guarda COLA_TRUNCADA viviría sólo en el CLI y la entrada que la
# enciende sería decorativa: exactamente el defecto que el paquete cobra.
cola="${INPUT_COLA:-}"
parcial="${INPUT_PERMITIR_PARCIAL:-false}"
modo_plan=1
if [ -n "$cola" ]; then
  modo_plan=0
  argv=(queue --repo "$cola")
  # shellcheck disable=SC2206  # el operador declara argumentos sueltos a propósito
  if [ -n "$extra" ]; then argv+=($extra); fi
  if [ "$parcial" = "true" ]; then argv+=(--permitir-parcial); fi
else

# --lotes y --sin-plan no deciden un plan, así que no piden cubeta. La holgura se exige
# sólo cuando hay plan que decidir; el resto de los modos se lo dice el CLI, no este cuerpo.
sin_cubeta=0
if [ "$lotes" = "true" ]; then sin_cubeta=1; fi
case " $extra " in
  *" --lotes "*|*" --sin-plan "*|*" --prescribir "*) sin_cubeta=1;;
esac
if [ -z "$holgura" ] && [ "$sin_cubeta" -eq 0 ]; then
  echo "merge-lattice-governor: falta el input holgura-inicial" >&2
  echo "una solvencia sin punto de partida es una ficción: el plan se declara NO_MEDIDO" >&2
  exit 2
fi
if [ -z "$refs" ]; then
  echo "merge-lattice-governor: falta el input refs (separadas por espacio o coma)" >&2
  exit 2
fi

argv=(--repo "$repo" --base "$base")
if [ -n "$holgura" ]; then argv+=(--holgura-inicial "$holgura"); fi
if [ "$lotes" = "true" ]; then argv+=(--lotes); fi
for ref in ${refs//,/ }; do
  argv+=(--ref "$ref")
done
if [ -n "${INPUT_RATIO:-}" ]; then argv+=(--ratio "$INPUT_RATIO"); fi
if [ -n "${INPUT_BANDA:-}" ]; then argv+=(--banda "$INPUT_BANDA"); fi
# shellcheck disable=SC2206  # el operador declara argumentos sueltos a propósito
if [ -n "$extra" ]; then argv+=($extra); fi
fi

# Una corrida, dos lecturas del mismo sujeto: el JSON es el recibo y el texto es lo que
# se publica. Correr dos veces serían dos mediciones que pueden discrepar, y el texto no
# se re-renderiza aquí: su único escritor es el CLI.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
recibo="$tmp/plan.json"
legible="$tmp/resumen.txt"

if [ "$modo_plan" -eq 1 ]; then
  merge-lattice-governor "${argv[@]}" --json --resumen "$legible" > "$recibo"
  rc=$?
else
  # `queue` no tiene `--resumen`: el texto se re-renderiza desde el recibo con
  # `--recibo`, que es aritmética pura —cero red, cero git—, así que no hay dos
  # mediciones que puedan discrepar.
  merge-lattice-governor "${argv[@]}" --json > "$recibo"
  rc=$?
  if [ -s "$recibo" ]; then
    merge-lattice-governor queue --recibo "$recibo" > "$legible"
  fi
fi

if [ -n "$salida" ] && [ -s "$recibo" ]; then
  mkdir -p "$(dirname "$salida")"
  cp "$recibo" "$salida"
  echo "merge-lattice-governor: JSON en $salida · RC $rc" >&2
elif [ -s "$legible" ]; then
  cat "$legible"
fi

# El certificado sale del recibo, no del texto. En modo plan no hay lotes que certificar:
# publicar un cero ahí sería una cifra que el recibo no contiene.
if [ -n "${GITHUB_OUTPUT:-}" ] && [ -s "$recibo" ]; then
  "${PYTHON:-python3}" - "$recibo" "$GITHUB_OUTPUT" <<'PY'
import json, sys

datos = json.load(open(sys.argv[1], encoding="utf-8"))
if "numero_de_lotes" not in datos:
    sys.exit(0)
precondicion = datos.get("precondicion") or {}
with open(sys.argv[2], "a", encoding="utf-8") as salida:
    salida.write("lotes=%d\n" % datos["numero_de_lotes"])
    salida.write("cota_inferior=%d\n" % datos["cota_inferior"])
    salida.write("minimo_probado=%s\n" % ("true" if datos.get("minimo_probado") else "false"))
    salida.write("precondicion=%s\n" % ("true" if precondicion.get("cumplida") else "false"))
PY
fi

# El plan en la pestaña Summary: el número de corridas de CI se lee sin descargar nada.
if [ -n "${GITHUB_STEP_SUMMARY:-}" ] && [ -s "$legible" ]; then
  {
    echo "### merge-lattice-governor · RC $rc"
    echo
    echo '```'
    cat "$legible"
    echo '```'
  } >> "$GITHUB_STEP_SUMMARY"
fi

exit $rc
