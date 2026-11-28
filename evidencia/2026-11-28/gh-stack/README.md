# Recibo de cola ajena — `github/gh-stack`

Medición de sólo lectura sobre los **6 PRs abiertos** de [`github/gh-stack`](https://github.com/github/gh-stack)
el 2026-11-28, tronco `origin/main` @ `80b6d6e`. Cero escrituras en el repositorio auditado: clon
completo en ruta temporal, purgado al terminar. El recibo crudo está en `recibo.json`.

Este recibo responde a la feature request [`gh-stack#395`](https://github.com/github/gh-stack/issues/395)
(*«Add merge queue CI optimisation»*, `topic: merge queue`): el ahorro que pide es de **dominancia**
—saltar CI en los PRs intermedios de un stack—, y el que mide este instrumento es de **conmutación**
—qué PRs pueden compartir corrida de cola porque no se pisan—. Son dos ejes del mismo orden parcial.

## Resultado medido

| clase | PRs |
|---|---|
| `REBASE_LIMPIO` — rebasa sin conflicto contra `main` | 3 |
| `BLOQUEADO_POR_TRONCO` — ya choca con `main` antes de correr CI | 2 |
| `AL_DIA` | 1 |
| `NO_MEDIDO` · `SIN_TRABAJO` | 0 · 0 |

| ref | commits atrás | veredicto | archivos en choque |
|---|---|---|---|
| `#651` | 0 | `AL_DIA` | — |
| `#631` | 1 | `REBASAR_LIBRE` | — |
| `#612` | 4 | `REBASAR_CON_RIESGO` | — (toca `cmd/sync.go`) |
| `#609` | 4 | `BLOQUEADO_POR_TRONCO` | `cmd/sync.go` |
| `#608` | 4 | `REBASAR_CON_RIESGO` | — (toca `cmd/utils.go`) |
| `#82` | 117 | `BLOQUEADO_POR_TRONCO` | `cmd/checkout.go`, `cmd/init.go`, `cmd/merge.go` |

Partición por soporte de archivo: **4 lotes** para 6 PRs — `[#608 #651] [#612] [#609 #631] [#82]`.
La cota inferior probada también es 4, así que la partición es óptima. De los **15 pares**, **7
conmutan** y 8 no; sólo `#612`/`#609` serializan de verdad (mismo archivo).

## Reproducción

```bash
git clone --depth 1 https://github.com/github/gh-stack.git && cd gh-stack
for n in 651 631 612 609 608 82; do git fetch -q origin "pull/$n/head:refs/heads/pr-$n"; done
uvx --from https://github.com/alexisromtz-lab/merge-lattice-governor/releases/download/v0.10.3/merge_lattice_governor-0.10.3-py3-none-any.whl \
  merge-lattice-governor --prescribir --sin-plan --sin-parejas --lotes --json --base origin/main \
  --ref pr-651 --ref pr-631 --ref pr-612 --ref pr-609 --ref pr-608 --ref pr-82
```

Medido el 2026-11-28: **RC 0 en 9 s** con `uvx` y el wheel del release, salida idéntica byte a byte
a la corrida local desde el árbol (mismo `md5 6627aa31`, 5 477 B).

## Qué no afirma

- **La partición supone el rebase previo.** `precondicion.cumplida = false`: los `REBASE_LIMPIO`
  tendrían que rebasarse primero; los 4 lotes son un plan, no una medición de la cola tal cual.
- **La dirección permisiva no es exacta.** Sobre 131 ramas medidas (118 de `typer`/`starlette`/`attrs`
  \+ 13 del corpus), 11 de 82 veredictos «limpio» chocaron en commits intermedios o merges internos
  (13,4 %). «Limpio» es un filtro barato, no una garantía; la dirección prohibitiva es la que tiene
  0 falsos rojos (49/49).
- **6 PRs es una cola pequeña.** El ahorro de 6→4 no es extrapolable; el recibo grande es el de
  `cli/cli` (58 PRs, 32 bloqueadas) en `../cli-cli/`.
- **No mide dominancia de stack.** El «sólo CI en el último PR del stack» de `gh-stack#395` necesita
  la cadena `gh-readonly-queue`, que este instrumento no lee.
