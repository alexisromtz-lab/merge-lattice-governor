# Recibo de cola ajena — `cli/cli` (GitHub CLI)

Medición de sólo lectura sobre los **58 PRs abiertos** de [`cli/cli`](https://github.com/cli/cli)
el 2026-11-28, tronco `origin/trunk` @ `aec380891`. Cero escrituras en el repositorio auditado:
el clon fue efímero y se purgó al terminar. El recibo crudo está en `recibo.json`.

## Resultado medido

| clase | PRs |
|---|---|
| `BLOQUEADO_POR_TRONCO` — ya choca con `trunk` antes de correr CI | 32 |
| `REBASE_LIMPIO` — rebasa sin conflicto contra `trunk` | 24 |
| `AL_DIA` | 2 |
| `NO_MEDIDO` | 0 |
| **total** | **58** |

- Pares de PRs: **1 653** · soporte de archivos disjunto (seguros de agrupar): **1 406** · no seguros: **247**.
- Corridas de CI para las 24 limpias: **K = 14** lotes (cota inferior probada: 14), frente a 24 seriales.
- Archivos cuello (aparecen en más de un PR): `pkg/cmd/api/api.go` 14 · `pkg/cmd/api/api_test.go` 13 ·
  `internal/config/config.go` 12 · `pkg/cmd/auth/status/status.go` 12 · `pkg/cmd/pr/create/create_test.go` 12 ·
  `git/client.go` 11 · `git/client_test.go` 11 · `internal/gh/gh.go` 11.
- Coste: **5 min 07 s** de una sola máquina, 0 runners de CI, 103 MB de clon efímero.
- Estado del tronco: sólo 2 de 58 ramas estaban rebasadas; la más atrasada, `pr-9847`, a 4 544 commits.

## Cómo se reproduce

```bash
git clone --no-checkout https://github.com/cli/cli /tmp/cli && cd /tmp/cli
gh pr list --repo cli/cli --state open --limit 100 --json number --jq '.[].number' > /tmp/prs.txt
while read -r n; do git fetch -q origin "pull/$n/head:refs/heads/pr-$n"; done < /tmp/prs.txt
merge-lattice-governor --repo . --base origin/trunk \
  $(sed 's/^/--ref pr-/' /tmp/prs.txt) \
  --prescribir --sin-plan --sin-parejas --lotes --json > recibo.json
```

El clon **no** puede ser parcial (`--filter=blob:none`): `git merge-tree --write-tree` lee blobs, y el
instrumento se detiene con RC 2 nombrando el blob faltante en vez de emitir un falso limpio. Medido:
`git fetch --refetch --filter=blob:limit=1m` dejó un blob pendiente y la corrida abortó igual.

## Qué no afirma

- La promesa fuerte del instrumento es **post-rebase**. En pre-rebase la dirección permisiva tiene
  falsos limpios (13,4 % medido sobre 82 ramas; el campo `marco` de este recibo declara 40 falsos
  seguros de 105 en esta corrida). La dirección prohibitiva sí es fiable: **0 falsos rojos de 49**
  ramas bloqueadas en la calibración.
- `K = 14` cuenta corridas de CI de las ramas limpias, no tiempo de revisión humana.
- `BLOQUEADO_POR_TRONCO` dice que el merge de tres vías choca hoy contra `trunk`; no dice que el PR
  sea inválido ni que su autor deba abandonarlo.
