# Recibo de cola ajena — `runatlantis/atlantis` (209 PRs)

Medición de sólo lectura sobre **los 209 PRs abiertos** de
[`runatlantis/atlantis`](https://github.com/runatlantis/atlantis) el 2026-11-28, tronco
`origin/main` @ `3eb2aa6e`. Cero escrituras en el repositorio auditado: clon completo en ruta
temporal, purgado al terminar. El recibo crudo está en `recibo.json` (280 360 B,
`md5 c9e3c17db0c7e489948b030a2e32d14e`).

Es el sujeto más grande medido hasta ahora y el primero de infraestructura empresarial
(Terraform / OpenTofu, 9 374 estrellas, 71 802 KB). El instrumento no compila ni ejecuta el
proyecto: sólo pide a `git merge-tree --write-tree` el veredicto de cada punta contra el tronco.

## Resultado medido

| clase | PRs |
|---|---|
| `REBASAR_LIBRE` — sin merge interno y sin clase de identidad compartida con el tronco | 37 |
| `REBASAR_CON_RIESGO` — rebasa por tres vías, pero la rama y el tronco tocan la misma clase de identidad (el par de rename incluido) | 68 |
| `REBASAR_CON_MERGE_INTERNO` — sin clases comunes, pero su historia interna tiene merges | 7 |
| `AL_DIA` — 0 commits atrás | 2 |
| **`BLOQUEADO_POR_TRONCO`** — ya choca con `main` **antes** de correr CI | **95** |
| `NO_MEDIDO` · `SIN_TRABAJO` | 0 · 0 |

**95 de 209 (45,5 %)** están condenados a chocar contra el tronco: correr su suite completa es
gasto seguro sin posibilidad de merge.

Partición por soporte de archivo: **71 lotes** cubren los 209 PRs — el mayor con 39 PRs, 38 lotes
de un solo PR. La cota inferior probada también es 71 (`minimo_probado = true`), así que la
partición es **óptima**: 209 corridas seriales se pueden cubrir con 71 (−66,0 %).

| archivo cuello | PRs bloqueados que lo tocan |
|---|---|
| `runatlantis.io/docs/server-configuration.md` | 33 |
| `server/server.go` | 28 |
| `cmd/server.go` | 18 |
| `server/user_config.go` | 15 |
| `server/events/project_command_runner.go` | 12 |

De los 95 bloqueados, **33 chocan en un solo archivo** y **9 chocan únicamente** en
`runatlantis.io/docs/server-configuration.md`: un archivo de documentación encabeza la cola.

| ref | commits atrás | veredicto | archivos |
|---|---|---|---|
| `#7150` | 0 | `AL_DIA` | — |
| `#7145` | 11 | `REBASAR_CON_RIESGO` | — |
| `#3345` | 101 | `REBASAR_CON_MERGE_INTERNO` | — |
| `#2782` | 1 890 | `BLOQUEADO_POR_TRONCO` | `runatlantis.io/docs/server-configuration.md`, `server/controllers/events/events_controller_e2e_test.go`, `server/controllers/locks_controller.go` |

Coste: **6 min 08 s** para 209 ramas en una sola máquina (1,76 s/rama), sin runners de CI.

## Reproducción

```bash
git clone --quiet https://github.com/runatlantis/atlantis.git && cd atlantis
refs=(); for n in $(gh pr list --repo runatlantis/atlantis --state open --limit 250 --json number --jq '.[].number'); do
  refs+=(--ref "pr/$n"); git fetch -q origin "refs/pull/$n/head:refs/remotes/pr/$n"
done
uvx --from https://github.com/alexisromtz-lab/merge-lattice-governor/releases/download/v0.10.3/merge_lattice_governor-0.10.3-py3-none-any.whl \
  merge-lattice-governor --prescribir --sin-plan --sin-parejas --lotes --json --base origin/main "${refs[@]}"
```

El wheel del release v0.10.3 se verificó en frío con `uvx` y `env -i` el 2026-11-28 sobre otro
sujeto (RC 0, 9 s, salida idéntica byte a byte, `md5 6627aa31`): no necesita PyPI ni token.

## Qué no afirma

- **La partición supone el rebase previo.** `precondicion.cumplida = false` (2 de 209 ya
  rebasadas): los 71 lotes son un plan de aterrizaje, no una medición de la cola tal cual.
- **La dirección permisiva no es exacta.** Sobre 131 ramas medidas antes, 11 de 82 veredictos
  «limpio» chocaron en commits intermedios o merges internos (13,4 %). La dirección prohibitiva
  —`BLOQUEADO_POR_TRONCO` ⇒ el rebase choca— es la que tiene 0 falsos rojos (49/49).
- **`--lotes` colora el soporte de archivo, no mide el grafo de Atlantis.** Que dos PRs toquen
  archivos disjuntos es condición necesaria para planificar en paralelo, no suficiente: el estado
  de Terraform y el `workspace` no están en el árbol de git.
- **Un lote no es una corrida de CI barata.** Agrupa PRs que pueden evaluarse sin pisarse; el
  coste de cada corrida sigue siendo del proyecto.
- **Nada de esto es una propuesta de parche a Atlantis.** No se leyó su planificador ni su
  gestor de locks; se midió su cola desde fuera.
