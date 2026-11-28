#!/usr/bin/env bash
# Qué rama se rebasa sola y cuál está bloqueada por el tronco: el oráculo contra el acto real.
#
# Uso:  PY=<intérprete con el paquete> ./medir.sh <dueño/repo> <prefijo-de-salida>
#
# Escribe <prefijo>.json (recibo del instrumento), <prefijo>.txt (su texto), <prefijo>.tsv
# (rama · commits propios · oráculo · rebase real · rutas en conflicto) y <prefijo>.resumen.
# Un clon COMPLETO: `--filter=blob:none` no sirve aquí, la fusión lee blobs (RC 2, remedio declarado).
set -u
slug="${1:?dueño/repo}"; out="${2:?prefijo}"
: "${PY:?falta PY}"
T=$(mktemp -d "${TMPDIR:-/tmp}/mlg-rec.XXXXXX")
trap 'rm -rf "$T"' EXIT
R="$T/repo"
git clone -q --no-checkout "https://github.com/$slug" "$R" || exit 3
cd "$R" || exit 3
TRUNK=$(git symbolic-ref refs/remotes/origin/HEAD | sed 's|refs/remotes/||')
git checkout -q -B main "$TRUNK" || exit 3
refs=(); propios=()
while read -r n; do
  [ -n "$n" ] || continue
  git fetch -q origin "refs/pull/$n/head:refs/heads/pr-$n" 2>/dev/null || continue
  refs+=(--ref "pr-$n")
done < <(gh pr list --repo "$slug" --state open --limit 200 --json number --jq '.[].number' | sort -n)
n_ramas=$((${#refs[@]} / 2))
echo "### $slug · tronco=$TRUNK ($(git rev-parse --short "$TRUNK")) · PRs abiertos=$n_ramas · $(date -u +%FT%TZ)"
[ "$n_ramas" -gt 0 ] || exit 4

"$PY" -m merge_lattice_governor --repo "$R" --base "$TRUNK" --lotes --sin-plan --prescribir \
  --jobs 8 --json "${refs[@]}" > "$out.json" 2> "$out.json.err" || echo "AVISO: el recibo JSON salió con RC $?"
"$PY" -m merge_lattice_governor --repo "$R" --base "$TRUNK" --lotes --sin-plan --prescribir \
  --jobs 8 "${refs[@]}" > "$out.txt" 2> "$out.txt.err" || echo "AVISO: el recibo de texto salió con RC $?"

printf 'ref\tpropios\toraculo\trebase\tarchivos\n' > "$out.tsv"
for ((i = 0; i < ${#refs[@]}; i += 2)); do
  ref="${refs[$((i + 1))]}"
  propios=$(git rev-list --count "$TRUNK..$ref" 2>/dev/null || echo 0)
  salida=$(git merge-tree --write-tree --no-messages --name-only "$TRUNK" "$ref" 2>/dev/null); rc=$?
  if [ "$rc" -eq 0 ]; then ora="LIMPIO"; arch="-"; else
    ora="CONFLICTO"; arch=$(printf '%s\n' "$salida" | tail -n +2 | paste -sd, -); [ -n "$arch" ] || arch="OTRO"
  fi
  git checkout -q -B "test-$ref" "$ref" 2>/dev/null || { git checkout -q main; continue; }
  if git rebase -q "$TRUNK" >/dev/null 2>&1; then real="LIMPIO"; else real="CONFLICTO"; fi
  printf '%s\t%s\t%s\t%s\t%s\n' "$ref" "$propios" "$ora" "$real" "${arch:--}" >> "$out.tsv"
  git rebase --abort >/dev/null 2>&1 || true
  git checkout -q main; git branch -qD "test-$ref" >/dev/null 2>&1 || true
done
"$PY" - "$out" "$slug" <<'PY' | tee "$out.resumen"
import json, sys
base = sys.argv[1]
try:
    d = json.load(open(base + ".json", encoding="utf-8"))
except Exception as e:                                    # el recibo no se pudo leer
    print(f"RECIBO ILEGIBLE {base}.json: {e}"); d = {}
filas = [l.rstrip("\n").split("\t") for l in open(base + ".tsv", encoding="utf-8") if l.strip()][1:]
part = d.get("particion") or {}
chocan = {p["ref"]: p.get("chocan") for p in (d.get("prescripcion") or [])}
ac_ora = ac_herramienta = 0
falsas_limpias, falsos_rojos = [], []
for ref, propios, ora, real, arch in filas:
    ac_ora += ora == real
    if ora == "LIMPIO" and real != "LIMPIO":
        falsas_limpias.append(ref)
    if ora != "LIMPIO" and real == "LIMPIO":
        falsos_rojos.append(ref)
    c = chocan.get(ref)
    if c is not None:
        ac_herramienta += (not c) == (real == "LIMPIO")
n = len(filas); oraculo_limpio = sum(1 for f in filas if f[2] == "LIMPIO")
real_limpio = sum(1 for f in filas if f[3] == "LIMPIO")
print(f"RESUMEN · {sys.argv[2]} · ramas={n} · oraculo_limpio={oraculo_limpio} · real_limpio={real_limpio}"
      f" · acuerdo_oraculo={ac_ora}/{n} · acuerdo_instrumento={ac_herramienta}/{n}")
print("particion del instrumento:", part)
print("falsas_limpias (oráculo limpio, el rebase choca):", falsas_limpias or "ninguna")
print("falsos_rojos (oráculo choca, el rebase pasa):", falsos_rojos or "ninguno")
PY
