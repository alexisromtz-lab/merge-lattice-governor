# El oráculo contra el acto real, 28-Nov-2026 — 118 ramas abiertas de tres colas ajenas

**La pregunta que contesta:** `--prescribir` publica hoy dos capas —la **cota de clases** y la
**partición medida** con una fusión de tres vías contra el tronco—. ¿En qué dirección se puede
citar cada una? Concretamente: si la fusión dice «no choca», ¿se rebasa de verdad?

**La respuesta corta:** el lado bloqueado es **exacto** (49 de 49 contando la cola del corpus, 0
falsos rojos en 131 ramas) y el lado limpio **filtra pero no promete** (11 falsas limpias de 82,
13,4 %). La razón no es un defecto de implementación: `git merge-tree` funde dos árboles y
`git rebase` **reaplica commit a commit**. Una serie donde cada commit choca por separado puede
fundirse limpia en conjunto.

## Población medida

Los PRs **abiertos en el instante de la corrida**, enumerados con
`gh pr list --state open --limit 200`. No es una muestra: es la cola entera de cada repositorio,
y por eso la tabla se puede recalcular. Re-correr esto mañana mide **otra** población —la cola
se mueve—, y el instrumento que la mide es [`medir.sh`](medir.sh), no estas cifras.

| sujeto | tronco | medido (UTC) | ramas |
|---|---|---|---|
| `tiangolo/typer` | `origin/master` `6d6383f` | 2026-11-28T18:45:01Z | 46 |
| `encode/starlette` | `origin/main` `c150aac` | 2026-11-28T18:42:51Z | 30 |
| `python-attrs/attrs` | `origin/main` `af29c2a` | 2026-11-28T18:44:56Z | 42 |

## El resultado

`oráculo` = `git merge-tree --write-tree TRUNK <rama>` (RC 0 ⇒ «no choca»). `real` = `git rebase
TRUNK` de verdad, sobre una rama de prueba del clon desechable. El acto es el que se compara, no
una descripción del acto.

| cola | ramas | fusión limpia | `rebase` limpio | acuerdo | falsas limpias | falsos rojos |
|---|---|---|---|---|---|---|
| `tiangolo/typer` | 46 | 28 | 25 | 43 | 3 | **0** |
| `encode/starlette` | 30 | 17 | 12 | 25 | 5 | **0** |
| `python-attrs/attrs` | 42 | 37 | 34 | 39 | 3 | **0** |
| **total** | **118** | **82** | **71** | **107 (90,7 %)** | **11 (13,4 % de las 82)** | **0** |

Las once falsas limpias, nombradas: `typer` `pr-398`, `pr-1096`, `pr-1673` · `starlette`
`pr-2176`, `pr-3341`, `pr-3451`, `pr-3511`, `pr-3698` · `attrs` `pr-1429`, `pr-1488`, `pr-1652`.
Están en las tres columnas `oraculo=LIMPIO` / `rebase=CONFLICTO` de cada TSV, con su número de
commits propios, para que se puedan auditar una por una.

La misma corrida sobre la **cola del corpus** (13 PRs abiertos, tronco `e0c8f38c`, 28-Nov-2026)
dio 13 bloqueadas de 13, y las 13 chocaron al rebasar: **49 de 49 en el lado bloqueado**, sin un
falso rojo. La cola del corpus se midió aparte y no se guarda aquí (es un repositorio privado);
lo que se guarda es su conteo.

## Por qué la falsa limpia existe, y por qué no se cierra con este oráculo

La fusión de tres vías calcula el árbol **final** del acto; el rebase aplica los commits **uno por
uno** sobre una base móvil. Dos commits que chocan por separado —porque el primero deja el archivo
en un estado que el segundo vuelve a tocar— producen una fusión limpia agregada. Dos de las once
falsas limpias de esta tabla guardan además un **merge interno** (`REBASAR_CON_MERGE_INTERNO`),
donde el replay re-ejecuta una resolución que ningún árbol guarda.

De ahí la regla que el instrumento publica y este directorio respalda:

> **`BLOQUEADO_POR_TRONCO` es exacto: la rama choca. `REBASE_LIMPIO` es un filtro: separa el
> 31 % bloqueado sin fallar una sola vez, y de las que declara libres falla 13 de cada 100.**

## Lo que esta medición no mide

- **Los merge drivers.** `git merge-tree` no aplica `.gitattributes` (`merge=...`): el veredicto
  es el del merge genérico. Las rutas con driver viajan aparte, en `drivers()`.
- **El rebase con `--rebase-merges`.** Aquí el acto real es `git rebase` a secas; una rama con
  merges internos puede comportarse distinto bajo `--rebase-merges`, y el instrumento la publica
  como lo que es: `REBASAR_CON_MERGE_INTERNO`, no probada.
- **La partición del instrumento no es la tabla.** `particion` incluye `AL_DIA` y `SIN_TRABAJO`
  (ramas que no piden acto: no entran en el acuerdo), y una rama en el tronco no consulta la
  fusión. En `starlette`, `REBASE_LIMPIO 16 + AL_DIA 1 = 17` = las fusiones limpias del TSV.

## Cómo se recalcula

Un clon **completo**: con `--filter=blob:none` la fusión no puede leer y el instrumento para con
`RC 2` y su remedio declarado, en vez de publicar una limpia que no midió.

```console
$ PY=/ruta/al/intérprete  # con el paquete instalado o PYTHONPATH al árbol
$ ./medir.sh tiangolo/typer /tmp/typer
### tiangolo/typer · tronco=origin/master (6d6383f) · PRs abiertos=46 · 2026-11-28T18:45:01Z
RESUMEN · tiangolo/typer · ramas=46 · oraculo_limpio=28 · real_limpio=25 · acuerdo_oraculo=43/46
falsas_limpias (oráculo limpio, el rebase choca): ['pr-398', 'pr-1096', 'pr-1673']
falsos_rojos (oráculo choca, el rebase pasa): ninguno
```

Dependencias: `git` ≥ 2.38 (`merge-tree --write-tree`) y `gh` para enumerar la cola. El clon y las
ramas de prueba viven en un `mktemp -d` que el `trap` borra al salir: **cero escrituras en el
repositorio auditado**.

## El wheel publicado, en frío (esto es lo que ve un tercero)

No basta con que el árbol haga esto: el wheel que un cliente descarga del release tiene que
reproducirlo solo. Medido el 28-Nov-2026 con `env -i` y `HOME` efímero, sin el repositorio del
instrumento en disco, contra `encode/starlette` fijado en el mismo tronco del TSV (`c150aac3`) y
5 de sus 30 ramas:

```console
REBASE_LIMPIO 1 · BLOQUEADO_POR_TRONCO 4 · NO_MEDIDO 0 · AL_DIA 0 · SIN_TRABAJO 0
  · pr-1858  atrás 767  BLOQUEADO_POR_TRONCO: 5 archivo(s) chocan contra el tronco
  · pr-2176  atrás 75   REBASE_LIMPIO: la fusión con el tronco no choca, aunque 5 clase(s) común(es) lo dejaban abierto
  · pr-2403  atrás 359  BLOQUEADO_POR_TRONCO: 3 archivo(s) chocan contra el tronco
  · pr-2925  atrás 202  BLOQUEADO_POR_TRONCO: 4 archivo(s) chocan contra el tronco
  · pr-2955  atrás 317  BLOQUEADO_POR_TRONCO: 2 archivo(s) chocan contra el tronco
  el oráculo es la fusión de tres vías (merge-tree) de la rama con el tronco…
```

Las cinco filas coinciden con el TSV —archivos incluidos— y `pr-2176` es **una de las once falsas
limpias**: el instrumento la declara `REBASE_LIMPIO` con la misma honestidad con la que la tabla la
desmiente. El recibo completo está en [`frio.txt`](frio.txt).

El mismo comando sobre el clon parcial `--filter=blob:none` **no adivina**: para con `RC 2`, nombra
el blob que falta y el remedio ([`frio-clon-parcial.txt`](frio-clon-parcial.txt)). Una versión que
publicara «limpia» ahí sería la falsa limpia peor: la que no se midió.

## Índice

| archivo | qué es |
|---|---|
| [`medir.sh`](medir.sh) | el instrumento: descarga la cola, pide el recibo, rebasa de verdad y compara |
| [`frio.txt`](frio.txt) | el wheel del release `v0.10.3`, bajo `env -i`, sobre 5 ramas de `starlette` |
| [`frio-clon-parcial.txt`](frio-clon-parcial.txt) | el mismo comando con `--filter=blob:none`: `RC 2`, no un «limpia» sin medir |
| `<cola>.tsv` | una fila por rama: `ref · propios · oraculo · rebase · archivos` |
| `<cola>.resumen` | el acuerdo, la partición del instrumento y las dos listas de desacuerdo |
| `<cola>.json` | el recibo completo del instrumento (`schema/1`), con `particion` y `prescripcion[].chocan` |
| `<cola>.txt` | el mismo recibo, en el texto que lee una persona |
