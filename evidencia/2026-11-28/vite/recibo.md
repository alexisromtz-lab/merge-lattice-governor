# Cola de `vitejs/vite`

Medido con `merge-lattice-governor 0.10.3` el 2026-11-28 sobre el tronco `main@7d0c054f`.

- **300 PRs abiertos** (42 en borrador) · antigüedad mediana 91.9 días · p90 607.8 · máxima 1172.2
- **138 de 290 (47.6%)** chocan contra el tronco **antes** de consumir un segundo de CI
- **152** rebasan limpias · 0 no medibles · 10 al día
- **33 lotes** de CI sin choque posible (cota inferior 33, mínimo probado: True) frente a 300 corridas seriales
- Coste de la medición: **316.06 s** (1.054 s/rama), cero runners

## Archivos cuello de botella

| ruta | ramas que chocan ahí |
|---|---:|
| `packages/vite/src/node/plugins/css.ts` | 14 |
| `pnpm-lock.yaml` | 14 |
| `packages/vite/src/node/config.ts` | 11 |
| `packages/vite/src/node/server/index.ts` | 11 |
| `packages/vite/src/node/plugins/importAnalysis.ts` | 9 |
| `packages/vite/src/node/plugins/importAnalysisBuild.ts` | 9 |
| `packages/vite/src/node/plugins/worker.ts` | 8 |
| `packages/vite/src/node/server/middlewares/indexHtml.ts` | 8 |
| `packages/vite/src/node/plugins/html.ts` | 7 |
| `packages/vite/src/node/utils.ts` | 7 |

## Qué no afirma

- La disyunción de archivos es **cota superior** de paralelismo: dos ramas en archivos distintos pueden chocar igual por semántica (rename de export, cambio de firma).
- `BLOQUEADO_POR_TRONCO` tiene **0 falsos bloqueos** sobre 340 rebases reales; la dirección permisiva conserva ~13 % de falsas limpias en ramas con merges internos.
- No es un parche ni un cambio en el repositorio auditado: es lectura sobre un clon efímero ya purgado.

Procedencia: `md5 743fe9fa893ce0c920511cfccfd542c1` · 272890 B de crudo en `recibo.json`.
