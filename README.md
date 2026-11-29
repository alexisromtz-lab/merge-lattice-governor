# merge-lattice-governor

[![ci](https://github.com/alexisromtz-lab/merge-lattice-governor/actions/workflows/ci.yml/badge.svg)](https://github.com/alexisromtz-lab/merge-lattice-governor/actions/workflows/ci.yml) ![python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue) ![deps](https://img.shields.io/badge/dependencies-0-brightgreen) ![license](https://img.shields.io/badge/license-MIT-blue) [![doi](https://zenodo.org/badge/DOI/10.5281/zenodo.24548463.svg)](https://doi.org/10.5281/zenodo.24548463)

**El orden en que aterrizas tus ramas decide si el trinquete aguanta.** Este CLI mide las
masas de cada rama, comprueba qué parejas conmutan de verdad (texto **y** símbolos), y
resuelve por programación dinámica la secuencia exacta en la que **cada prefijo** sigue
siendo solvente.

Sin dependencias. Python ≥ 3.11. Cero escrituras en el repositorio que audita. La suite
tampoco arrastra ninguna: `python -m unittest discover -s tests -t .` corre en un intérprete
pelado —347 pruebas, y el número no se copia aquí: `tests/test_paridad_readme.py` lo cuenta
con el propio descubridor en cada corrida y falla si esta portada cita otro—.

```console
$ pip install git+https://github.com/alexisromtz-lab/merge-lattice-governor@v0.10.9
$ merge-lattice-governor --base origin/main --holgura-inicial -1020.35 \
    --ref rama-pago --ref pr-402 --ref pr-401 --ref pr-403
```

Sin PyPI todavía, pero **sin clonar**: el wheel viaja como artefacto inmutable del release,
así que un CI lo instala en una línea y sin compilar.

```console
$ uvx --from https://github.com/alexisromtz-lab/merge-lattice-governor/releases/download/v0.10.9/merge_lattice_governor-0.10.9-py3-none-any.whl merge-lattice-governor --version
$ pip install https://github.com/alexisromtz-lab/merge-lattice-governor/releases/download/v0.10.9/merge_lattice_governor-0.10.9-py3-none-any.whl
```

`uvx` exige el nombre PEP 427 completo (`nombre-versión-py3-none-any.whl`): un nombre
abreviado se rechaza antes de instalar. Comprobado el 28-Nov-2026 sobre el release de entonces
(`v0.10.7`): ese wheel instalado en un entorno vacío, sin el repositorio a la vista, respondía
`merge-lattice-governor 0.10.7` y su `--self-test` pasaba —la medición vale para el mecanismo,
y cada etiqueta nueva la repite el flujo `publicar`—. El wheel lo construye y lo adjunta el flujo
`publicar` en cada etiqueta `v*`, después de comprobar que la etiqueta y el manifiesto son el
mismo objeto, y sella las notas del release con `sha256` del artefacto y el comando exacto de
instalación derivados de ese árbol —una prueba de que la página de Releases y esta portada
citan lo mismo—; la subida a PyPI es el único paso que espera un registro fuera del código.

### Como hook de `pre-commit`

```yaml
repos:
  - repo: https://github.com/alexisromtz-lab/merge-lattice-governor
    rev: v0.10.9
    hooks:
      - id: merge-lattice-governor
        args: ["--base", "origin/main", "--holgura-inicial", "46.62",
               "--ref", "origin/pr-402", "--ref", "origin/pr-401"]
```

```console
$ pre-commit run merge-lattice-governor --hook-stage manual
```

Igual que su herramienta hermana, es un hook `manual`: el plan necesita la holgura
inicial y la lista de ramas, y esas dos cosas las declara quien opera la cola, no el
`git commit`.

### Como acción de GitHub (`uses:`)

```yaml
jobs:
  aterrizaje:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { fetch-depth: 0 }   # el predicado exacto necesita el historial
      - uses: alexisromtz-lab/merge-lattice-governor@v0.10.9
        with:
          holgura-inicial: "46.62"          # obligatoria: la ley de masa es tuya
          refs: "origin/pr-402 origin/pr-401 origin/pr-403"
          salida-json: artefactos/plan.json
```

El **RC del gobernador es el RC del paso**: un plan insolvente tumba el check en vez de
publicarse como verde. Entradas: `holgura-inicial` (obligatoria cuando hay plan) · `refs` ·
`base` (por defecto `origin/main`) · `repo` (vacío = el workspace) · `ratio` · `banda` ·
`lotes` · `argumentos` · `salida-json`.

Cinco salidas, y ninguna es un cero de relleno —si el recibo no trae el campo, la salida queda
vacía en vez de publicar un `0` que nadie midió—:

| salida | qué afirma |
|---|---|
| `rc` | el RC del gobernador, sin traducir: `0` solvente · `1` insolvente · `2` no medido |
| `lotes` | corridas de CI que propone el plan de lotes (vacía fuera de `lotes: true`) |
| `cota_inferior` | la clique de ramas que tocan un mismo archivo: nadie baja de ahí |
| `minimo_probado` | `true` si la voraz **alcanza** la cota: el número es mínimo, no una estimación |
| `precondicion` | `true` si todas las ramas están rebasadas al tronco, que es lo que el lote promete |

`lotes` viaja junto a `cota_inferior` a propósito: un «3 lotes» sin su cota es una cifra suelta,
y `minimo_probado` es lo que distingue un certificado de una heurística con suerte. El plan
legible se publica además en la pestaña **Summary** del paso, así que el número de corridas se
lee sin descargar el artefacto:

```yaml
      - id: cola
        uses: alexisromtz-lab/merge-lattice-governor@v0.10.9
        with:
          lotes: "true"
          refs: "origin/pr-402 origin/pr-401 origin/pr-403 origin/pr-405"
          salida-json: artefactos/lotes.json
      - if: steps.cola.outputs.minimo_probado == 'true'
        run: echo "corremos ${{ steps.cola.outputs.lotes }} veces, no más"
```

Con `lotes: "true"` la acción no pide cubeta y publica las **corridas de CI sin choque
posible** —el ahorro de minutos es el producto—.

Se recomienda fijar la etiqueta exacta (`@v0.10.9`): es la única cita que no cambia sola. El
canal flotante `@v0` —y su alias heredado `@v`— existe para probar la acción sin elegir
versión, y por eso mismo no sirve para citar un resultado: una referencia que se mueve no
puede llevar fecha.

Con `argumentos: "--prescribir"` la acción no ordena nada: publica **el acto que pide cada
rama** (`AL_DIA` · `REBASAR_LIBRE` · `REBASAR_CON_MERGE_INTERNO` · `REBASAR_CON_RIESGO` · `SIN_TRABAJO`), que es lo que se
consulta antes de decidir si el plan es siquiera el problema:

```yaml
      - uses: alexisromtz-lab/merge-lattice-governor@v0.10.9
        with:
          refs: "origin/pr-402 origin/pr-401 origin/pr-403"
          argumentos: "--prescribir"
          salida-json: artefactos/prescripcion.json
```

---

## Primer minuto: qué hay en tu cola, sin correr tu CI

Un clon parcial, una línea, y el reparto de tu cola abierta. No escribe en el repositorio
auditado, no ejecuta tu CI y agrupa por **soporte de archivo**, que es el atajo exacto del
teorema — no una aproximación.

```console
$ git clone --filter=blob:none --no-checkout -q https://github.com/<dueño>/<repo> /tmp/cola
$ cd /tmp/cola && git fetch -q origin '+refs/pull/*/head:refs/remotes/origin/pr/*'
$ merge-lattice-governor --repo /tmp/cola --base origin/HEAD --sin-plan --lotes --json \
    --ref origin/pr/123 --ref origin/pr/456      # una por PR abierta
```

Los números de PR abierta salen de la API pública (`/pulls?state=open`), **no** del clon: los
`refs/pull/*` incluyen también las cerradas, y medirlas todas describiría una cola que ya no
existe. `--base origin/HEAD` hace la receta independiente del nombre del tronco.

Medido el 28-Nov-2026 con el paquete instalado y `env -i PATH=/usr/bin:/bin`, sobre las PRs
abiertas de dos repositorios ajenos:

| sujeto | PRs | parejas | conmutan | chocan | lotes de CI | reloj |
|---|---|---|---|---|---|---|
| `tiangolo/typer` | 46 | 1 035 | 823 | 212 | 16 | 7,5 s tibio · 16,2 s frío |
| `encode/httpx` | 40 | 780 | 714 | 66 | 7 | 6,7 s |

El reparto es el mismo en tres modos —caché tibia, `env -i` y clon recién traído, RC 0—: la
cifra es del objeto, no del intérprete. El reloj sí cambia con el modo y se publica con él:
`typer` tardó **7,5 s** con el almacén tibio y **16,2 s** sobre un clon recién traído, porque
la primera corrida paga leer el árbol que acaba de llegar. El clon parcial tardó 1,7 s y
traer sus 1 225 refs de PR entre 5,1 s y 7,5 s según la red. `--lotes` agrupa por árbol, no
por contenido: no necesita los blobs, que es justo lo que el clon parcial no trae.

Qué significa el resultado, en una frase que se le puede decir a un equipo: **212 de las
1 035 parejas de PRs abiertos de `tiangolo/typer` no pueden conmutar**, así que esa cola no
es una fila. Un merge queue que los serialice uno a uno paga 46 corridas de CI; agrupando por
soporte de archivo, la misma cola cabe en 16 — el número que costó, no un mínimo demostrado.

Lo que esto **no** dice: si tus PRs compilan. Dice qué parejas no conmutan y en cuántos lotes
cabe tu cola.

### Tres colas más, y el tope que hay que subir (29-Nov-2026)

La misma pregunta por la vía sin clon que abre la sección siguiente, sobre tres colas de tamaño
muy distinto —la tercera con más de un centenar de PRs abiertos, que ninguna de las anteriores
tenía—. Modo declarado: `mlg queue --repo <dueño>/<repo> --limite 300 --json`, vista `files`,
Python 3.12, una corrida por sujeto:

| sujeto | PRs abiertos | parejas | conmutan | chocan | lotes de CI | reloj |
|---|---|---|---|---|---|---|
| `pallets/flask` | 3 | 3 | 3 | 0 | 1 | 1,0 s |
| `fastapi/fastapi` | 47 | 1 081 | 938 | 143 | 12 | 2,6 s |
| `pytest-dev/pytest` | 260 | 33 670 | 24 888 | 8 782 | 105 | 13,2 s |

En `pytest-dev/pytest`, **8 782 de las 33 670 parejas de PRs abiertos no conmutan**: un merge
queue que los serialice paga 260 corridas de CI donde 105 bastan (59,6 %). En
`fastapi/fastapi` el reparto es 47 → 12 (74,5 %) y en `pallets/flask`, con tres PRs, no hay
reparto que hacer —una cola de tres también es una cola, y el instrumento no inventa
paralelismo donde no lo hay.

Las tres corridas se repitieron con el intérprete del sistema (3.9.6) y con 3.12: **las nueve
cifras del reparto salieron idénticas** y el reloj se movió (`fastapi` 5,3 s → 2,6 s, casi todo
en la primera llamada de la API). El reparto es del objeto; el reloj, del intérprete, de la red
y de la carga de la máquina, y por eso viaja al lado de la cifra y no dentro.

**El tope hay que subirlo, y se mide.** `--limite` vale **200** por defecto, y `gh` pagina sin
quejarse: la primera corrida sobre `pytest-dev/pytest` publicó **200** PRs, **19 900** parejas
y un plan de **86** lotes —todo autoconsistente— sobre una cola que la API declara de **260**.
La cifra no era falsa: era de otra población, y el recibo no la distinguía de la buena. Con el
tope subido, la misma cola son **260** PRs y **105** lotes. La población se declara antes que
el porcentaje, y aquí se declara subiendo el tope:

```console
$ mlg queue --repo <dueño>/<repo> --limite 300 --json   # o el tope cubre la cola, o no la describe
```

### La guarda: el tope no puede callar lo que falta (29-Nov-2026)

Pedir «sube el tope» era consejo, y un consejo no es una puerta. La corrida anterior a la
0.10.9 leía 200 de 260 PRs y publicaba el reparto sin nombrar los 60 que no miró: el grafo
inducido por lo leído **subestima** los choques, porque el PR 201 puede chocar con el lote 1 y
el recibo no tenía dónde decirlo. La guarda lo cierra con la igualdad de poblaciones,
`|U_leído| = |U_API|` —el total lo publica la misma API, en la misma corrida, con una consulta
`totalCount`— y tres estados declarados:

| estado | cuándo | sin `--permitir-parcial` |
|---|---|---|
| **completa** | `medidos == total` | `RC 0`, sin aviso |
| **`COLA_TRUNCADA`** | `medidos < total` | `RC 2`, nombra `medidos=k, total=N` |
| **`COLA_NO_MEDIDA`** | el total no se pudo leer | `RC 2`, con `total=NO_MEDIDO` |

`COLA_NO_MEDIDA` es un estado propio a propósito: un total que no se pudo medir **no es cero**
y no se degrada a «completa». El sello viaja dentro del recibo, en `completitud`, porque un
reparto sin su denominador no se audita después:

```console
$ mlg queue --repo curl/curl --limite 200 --json | jq .completitud
{ "medidos": 200, "total": 260, "parcial": true }
$ mlg queue --repo curl/curl --limite 200          # RC 2, COLA_TRUNCADA (medidos=200, total=260)
$ mlg queue --repo curl/curl --limite 200 --permitir-parcial   # RC 0, y el aviso se imprime igual
```

`--permitir-parcial` no borra el aviso: lo acepta. La corrida pasa, el sello queda `parcial:
true` y quien lea el recibo ve sobre qué población se calculó. La guarda cuesta una llamada
más por corrida de `queue` —sólo esa, no por PR— y **no** toca `--recibo`: recalcular desde un
recibo ya publicado sigue siendo cero red, porque la población viene dentro del recibo.

En la acción, la cola se audita con el input `cola` (`dueño/repo`), que corre `mlg queue` en
vez del plan, y `permitir-parcial` (`"false"` por omisión) expone la misma decisión sin
banderas escondidas:

```yaml
      - uses: alexisromtz-lab/merge-lattice-governor@v0.10.9
        with:
          cola: curl/curl            # audita la cola abierta, no un plan de refs
          argumentos: --limite 300   # el tope sigue siendo del CLI, no una entrada nueva
          # permitir-parcial: "true" # a sabiendas, y el recibo lo dirá
```

### Sin clonar: `mlg queue`

El mismo reparto, sin disco y sin `git`: los soportes salen de `files`, que la API ya publica
por cada PR abierta.

```console
$ mlg queue --repo <dueño>/<repo>            # cero clon, cero escrituras
$ mlg queue --repo <dueño>/<repo> --exacto   # + una llamada por PR cortado en 100 rutas
$ mlg queue --repo <dueño>/<repo> --compare  # + una llamada por PR, contra la base común
$ mlg queue --repo <dueño>/<repo> --json     # el recibo que sostiene cada cifra
```

Hay tres vías y no son la misma medida: la lista de `files` difunde contra la base registrada
del PR —rápida y **optimista**—, `/compare` difunde contra la **base común** —la misma que la
historia— y el clon difunde contra el punto de fork. Medido el 28-Nov-2026 sobre `cli/cli`
(58 PRs abiertos):

| | `files` (por defecto) | `--compare` | historia (`recibo_cola.py`) |
|---|---|---|---|
| parejas en conflicto | **153** | 206 | 247 |
| lotes para la cola | 8 | 13 + 1 solo | 14 |
| coste | 7,8 s | 1 min 18 s | 5 min 07 s |

`--compare` **no es un pre-filtro: reproduce la historia**. Sobre los 57 PRs que puede medir,
los 57 conjuntos de rutas son idénticos a los del clon, el grafo de choques coincide pareja a
pareja (206 sobre 1 596) y la partición en 13 lotes es la misma; el PR 58 trae 314 rutas, tope
del endpoint en 300, así que se declara en `sin_medir` y corre solo —la columna «+ 1 solo»— en
vez de adivinar. Cuesta 3,9 veces menos que el clon y acierta lo mismo.

La vía por defecto **sí es un pre-filtro, no un veredicto**, y la diferencia está medida. Sobre
`github/gh-stack` (6 PRs) los seis conjuntos son idénticos a los del clon. Sobre `cli/cli`
**51 son idénticos y 7 no** — y en los 58 la API calla rutas, nunca las inventa: cero
contradicciones de `API ⊆ git` en 1 653 parejas. Lo que sigue se deduce de ahí:

Los 153 choques que declara **son reales**; las 1 500 parejas que declara libres incluyen 94
que no lo están. Un pre-filtro que acierta el 62 % de los conflictos en 1/39 del tiempo sirve
para descartar, no para prometer: antes de fusionar en lote se remide con `--compare`.

Las dos causas de la diferencia se nombran, y las dos tienen arreglo sin clonar:

- **`gh pr list --json files` corta en 100 rutas** — no en 300. Dos PRs de `cli/cli` venían
  con 100 declaradas y 195 y 314 reales. `--exacto` los recupera paginando `/pulls/N/files`;
  si eso también topa, el PR se declara en `sin_medir`, corre solo y queda fuera del
  denominador, porque el error peligroso no es perder paralelismo: es prometer un lote que
  choca.
- **La base que publica GitHub no es la del rebase.** GitHub difunde el PR contra la punta de
  su base registrada, más nueva que el punto de fork, así que las rutas que el tronco ya aplicó
  desaparecen del conjunto. **`--compare` lo arregla**: pide el diff contra la base común y
  recupera exactamente la vista de la historia. Por eso cada vía publica su propia **garantía**
  en el JSON (`garantia`): la vía por defecto sólo puede prometer una dirección.

Un *rename* aporta las dos rutas en las tres vías (`previousFilename` y `previous_filename`), así
que el soporte queda como superconjunto: la misma dirección conservadora que `--no-renames`.

`mlg queue --recibo <evidencia.json>` recalcula desde un recibo ya publicado, con cero red y
cero `git`, y encadena con la compuerta en un solo paso:

```console
$ mlg queue --recibo evidencia/2026-11-28/gh-stack/recibo.json          > resumen.txt
$ mlg queue --recibo evidencia/2026-11-28/gh-stack/recibo.json --json   > plan.json
$ python scripts/gate_salida_externa.py --archivo resumen.txt \
    --recibo plan.json --perfil informe        # RC 0 · PUBLICABLE
```

El resumen que imprime **nace publicable**: no usa el vocabulario interno y cada cifra suya
existe en el JSON que lo acompaña. Sin `--recibo` la compuerta responde RC 2 `NO_MEDIDO`
—13 cifras sin respaldo—, que es el veredicto correcto y no un fallo de la cadena.

La cuarta vez que este corpus cobra el mismo defecto fue aquí: con dos lotes el resumen
enumeraba cada uno (`lote 3:`) y el verde se sostenía, pero con 30 los ordinales `23`, `24`,
`27`, `29` no existen en el recibo y la compuerta los nombraba `FUERA_PROCEDENCIA`. La
viñeta sin número es el arreglo, y `test_el_resumen_de_una_cola_larga_tambien_es_publicable`
lo mide con 30 lotes —no con dos— porque el tamaño es justo la variable que escondía el rojo.

### La fibra: la cola no es absoluta, es una sección

Un conflicto de cola no es propiedad del repositorio: es propiedad del par
`(cola, commit cabeza de la rama base)`. Entre dos corridas entra un merge a la rama
destino y **las aristas de choque se recomponen** aunque la cola sea la misma. Sin
`base_sha`, dos recibos con números distintos no son comparables y ninguno es peritaje.

Por eso cada recibo publica la fibra sobre la que se midió:

```console
$ mlg queue --repo <dueño>/<repo> --compare --json | jq '{vista, base, base_sha}'
{
  "vista": "base-comun-que-publica-github",
  "base": "master",
  "base_sha": "fccb17ebfabc46addc652c458993b54c3bf64a75"
}
```

`base_sha` sale de `git/ref/heads/<base>`, sin clonar. Si la llamada falla, el campo dice
`NO_MEDIDO` —nunca `null`, nunca un sha inventado— y `--recibo` lo propaga al recalcular,
de modo que recalcular un recibo no le cambia la fibra.

### La réplica: otro sujeto, `default_branch` que no es `main`

La isometría `--compare` ↔ clon medida en `cli/cli` podía ser un accidente de ese
repositorio. Se replicó el 29-Nov-2026 sobre **`curl/curl`** —61 PRs abiertos, base
`master`, no `main`— y los tres invariantes se sostuvieron:

| | `--compare` | historia (`recibo_cola.py`) |
|---|---|---|
| conjuntos de rutas idénticos al clon | **61 / 61** | — |
| parejas en conflicto / libres | 552 / 1 278 | 552 / 1 278 |
| lotes / cota inferior | 30 / 30 | 30 / 30 |
| coste | 78 s | 548 s (**0,142**) |

Cero PRs en `sin_medir` —el de 314 rutas de `cli/cli` era el tope del endpoint, no el
tamaño de la cola— y el ratio baja de 0,25 a **0,142**: la ventaja crecía con la cola, no
se diluía. La paridad se midió conjunto por conjunto con `git diff --name-status -M
--diff-filter=ACDMR origin/master...mlg/pr-N` sobre un clon parcial: el recibo del clon
**no publica `soportes`** —sus `ramas` son sólo nombres—, así que compararlo contra
`--compare` exige leer el diff aparte.

### Los hilos de `--compare`: 78 s → 24 s, mismos soportes

Las 61 llamadas a `/compare` son independientes y de sólo lectura, así que van en hilos
(`--jobs`, por defecto **8**): **78 s → 24 s** (3,25×) sobre los 61 PRs, con los 61
conjuntos de rutas **idénticos** a la corrida en serie. El resultado se recoge con
`pool.map`, que preserva el orden de entrada: el recibo paralelo es el mismo recibo.
Lo que no se abarata es la llamada por PR —el techo es la API, no el cálculo—, igual que
en la matriz por parejas.

## El problema

Con 8–30 PRs abiertos, un merge queue ordena por llegada. Nadie te dice que la rama que
llegó tercera consume el presupuesto que la séptima necesitaba para no romper el trinquete,
ni que dos ramas que Git fusiona «limpias» declaran el mismo `test_35` en la misma clase y
Python resuelve el empate **borrando un test en silencio**.

Cuatro puntos ciegos, los cuatro medidos:

| Punto ciego | Qué se pierde | Cómo lo mide esta herramienta |
|---|---|---|
| El orden no se mira | un prefijo insolvente aunque el final sea verde | DP exacto sobre subconjuntos: `factible[S]` sólo si **algún** orden de `S` deja todos sus prefijos `> 0` |
| La base es global | conflictos inventados al comparar N ramas de un mismo tronco | `git merge-base` **por pareja** para conflicto y **por rama** para masa |
| El merge «limpio» puede estar gobernado | 13 verdes falsos en 105 pares: un `merge=<driver>` no deja marcas | `merge-tree --write-tree` sobre un ODB desechable + `NO_MEDIDO` cuando decide un driver |
| El merge textual no ve identificadores | shadowing silencioso de métodos de test | AST de ambos lados: misma clase, mismo ordinal, distinto nombre |

## La ley

Tres identidades, las mismas que certifica el corpus de `platino-labs`:

```
techo    = BANDA_TECHO · producto            producto = vivo + sim
cubeta   = arnés − RATIO_LINEA_BASE · vivo
Δholgura = BANDA_TECHO·(Δvivo+Δsim) + RATIO_LINEA_BASE·Δvivo − Δarnés
```

Con `BANDA_TECHO = 0.05`, `RATIO_LINEA_BASE = 1.3698`, y la clasificación por ruta:
`tools/ tests/ .github/ pre-write-gate/` → **arnés**; `sim/` → **simulación**; el resto del
código → **producto vivo**; un archivo sin extensión de código (`.md`, `.json`, `.html`) no
mueve la masa.

Una rama con `Δholgura` negativo no es una rama mala: es una rama que **necesita que otra
abra la banda antes**. Eso es exactamente lo que ordena el planificador.

## Errata: 13 verdes falsos, y el predicado que los cierra

La 0.2.x decidía el conflicto textual buscando las marcas `<<<<<<< .our` en la salida de
`git merge-tree <base> <a> <b>`. Ese predicado **miente en silencio** cuando una ruta está
gobernada por un `merge=<driver>`: el driver se ejecuta dentro de `merge-tree`, no deja
marcas, y la ruta se lee limpia aunque el merge real se detenga o aborte.

Medido el 26-Nov-2026 sobre las 105 parejas de la cola de 15 PRs, contra un oráculo
independiente (`git merge-tree --write-tree`, que sí ejecuta el driver):

| | 0.2.x (marcas) | 0.3.0 (exacto) |
|---|---|---|
| `CONFLICTO_TEXTUAL` | 61 | **74** |
| `CONMUTA_LIMPIO` | 44 | **26** |
| `NO_MEDIDO` | 0 | **18** |
| discrepancias vs oráculo | **13 / 105** | **0 / 105** |

Las 13 caían todas en dos rutas: `INVENTARIO_INSTRUMENTOS.md` y
`tests/test_indice_privado.py`, gobernadas por `merge=platino-derivado` — un driver que
**para diseño**. El diferencial completo (105 parejas, 116 s, 0 discrepancias) se corrió una
vez por fuera de la suite; lo que la suite fija en `tests/test_teorema.py::DiferencialCLI` es
que el atajo y el merge dan el mismo veredicto en los casos sintéticos, para que la
equivalencia no dependa de una corrida que ya pasó.

Y hay una clase más que ninguna marca puede ver: **el driver corre aunque el merge
genérico sea limpio**. Cinco parejas de la cola cambian las dos lados una ruta gobernada sin
ninguna marca de conflicto; el merge real igual invoca el driver. Regla adoptada: si los dos
lados cambian una ruta con `merge=<nombre>` y `nombre != text`, el par es **`NO_MEDIDO`** —
el driver decide en el merge real y este instrumento no lo ejecuta. `--ignorar-driver` es la
aproximación declarada, no el default.

**Cómo se mide el oráculo sin escribir en el repositorio auditado:** un `git init` no-bare
en `tempfile.mkdtemp()` cuyo `.git/objects/info/alternates` apunta al ODB del sujeto. El
`merge-tree --write-tree` escribe sus objetos en ese ODB desechable, no en el del sujeto, y
el árbol se borra al salir. Dos trampas medidas y cerradas: `merge-tree` con un *nombre* de
ref que no existe devuelve **RC 1 y stdout vacío** —indistinguible de un conflicto si sólo
se mira el código—, así que las refs se resuelven a OID antes; y `-c core.quotepath=false`
va **antes** del subcomando.

## Teorema: soporte disjunto, y por qué el atajo es exacto

Con **una sola base común**, dos conjuntos de cambios con soporte de archivos disjunto no
pueden chocar: el merge es su unión. No es una regularidad empírica, es un teorema, y basta
para no mergear una cuarta parte de la matriz.

Medido sobre la cola: **25 de 105** parejas tienen soporte disjunto, **25 conmutan**. Sin
una sola violación. El atajo se puede apagar con `--sin-optimizar`, y el diferencial
correspondiente (`clase` y `textual` idénticos en 105/105) es lo que convierte el atajo en
un teorema medido en vez de una opinión: en la corrida completa, `DECISIÓN` publica
`TEOREMA 25 · MEDIDO 80` y las 105 parejas dan el mismo veredicto por los dos caminos.

Corolario que el teorema **no** autoriza: soporte común no implica conflicto. En la misma
cola, 26 parejas limpias incluyen parejas que tocan el mismo archivo en regiones distintas.

### El borde: archivo frente a directorio

«Soporte disjunto» no basta si se lee como igualdad de rutas. Un archivo `dw` en una rama y
un archivo `dw/inner.txt` en la otra **no comparten ninguna ruta** y el merge choca igual:
las dos ramas quieren nombres incompatibles para el mismo prefijo. Medido el 28-Nov-2026 en
un repositorio sintético: el atajo devolvía `TEOREMA` (conmutan) y `git merge-tree` devolvía
RC 1 con `CONFLICT (file/directory)` y `dw` desplazado a `dw~<oid>`.

Desde 0.9.0 el atajo exige soporte disjunto **y** ausencia de choque de prefijo, y el
veredicto publica `prefijo[]` cuando la pareja se midió por esa razón. El mismo predicado
gobierna `--lotes`: una arista entre `d` y `d/x` dentro de un lote prometido sería un lote
que no compila. Coste medido en la cola real: `0` parejas con choque de prefijo sobre las
190 de la muestra, matriz idéntica.

### La segunda poda: misma firma `(modo, blob)`

Soporte común tampoco implica conflicto cuando las dos ramas piden **el mismo estado**: si en
cada ruta común quedan los mismos bytes y el mismo modo, el merge es `x ⊔ x = x` y no hay
nada que correr. La firma es el par `(modo, blob)`, no el blob: dos ramas que dejan los mismos
bytes pero una lo marca ejecutable (`100755` frente a `100644`, o un symlink `120000`) chocan
con `CONFLICT (add/add)`. Medido el 26-Nov-2026 en repositorio sintético: mismo blob y mismo
modo ⇒ merge limpio en las dos órdenes, con una sola copia del archivo; mismo blob y modo
distinto ⇒ RC 1 en las dos órdenes.

Desde 0.10.0 el atajo aplica también cuando todas las rutas comunes tienen la misma firma, y
el veredicto publica `idempotentes[]`. El diferencial `--sin-optimizar` sigue siendo la
prueba: para la pareja idempotente devuelve `MEDIDO`, la misma `clase` y `textual` vacío.

Masa medida en la cola real (las 20 ramas más recientes de `platino-labs`, 190 parejas,
26-Nov-2026): `IDEMPOTENTES 28 ruta(s) en 4 pareja(s)`, `prefijo` vacío en 190/190. La poda
**no movió un solo veredicto** en esa cola —las cuatro parejas chocan en otras rutas— y no
tiene por qué moverlo: lo que quita son 28 rutas que ya no hay que reconciliar a mano, porque
su merge es `x ⊔ x`. El caso en que sí decide es la pareja que sólo toca firmas idénticas: ahí
devuelve `TEOREMA` y el diferencial lo confirma con un merge limpio.

Reproducción: `git for-each-ref --sort=-committerdate --format='%(refname:short)' refs/heads |
head -20` sobre `platino-labs`, con `--sin-plan --json --jobs 8`. La muestra se mueve con el
reloj: la cifra vale `@ 26-Nov-2026`, no como constante.

Y el marco importa: el teorema vale contra el **merge-base de la pareja**, no contra el
tronco. Medido el 25-Nov-2026 en `psf/requests`, 4 de 7 parejas conflictivas tenían soporte
disjunto *medido contra el tronco* y aun así chocaban — porque lo que chocaba era el lado
fresco contra los cambios que el tronco hizo desde la bifurcación del otro (`pr-7388`, 57
commits atrás). Ahí el soporte no es propiedad de la rama: es propiedad del marco.

## Atribución: el conflicto puede tener al tronco por contraparte

Una pareja que choca no siempre se repara reordenando. Si cada ruta en conflicto ya choca
entre una de las ramas y el tronco —`merge-tree(tronco, ref)`, cuya base es el punto de
bifurcación, que es exactamente el conflicto que encuentra un `git rebase`— la contraparte
es el **tronco**: reordenar no lo toca y el acto único es rebasar.

Medido en la cola: **57 pares atribuidos al tronco · 4 al par**. La fricción por rama
(`ramas[].friccion_con_tronco`) se publica aparte, porque es un hecho de la rama y no de la
pareja: **0 rutas en 8 de las 15 ramas** y **1–6 en las otras 7**, con
`orquestador-video-20261110` a la cabeza (6 rutas: `.gitignore`,
`.github/copilot-instructions.md`, dos tests y `tools/hooks/pre_push_map.json`).

## Prescripción: el acto, antes de ejecutarlo (`--prescribir`)

La atribución dice *cuándo* el acto es rebasar. `--prescribir` lo publica rama a rama en dos
capas que no dicen lo mismo: la **cota de clases** —dos `git diff` y un `rev-list` por rama,
sin leer un solo blob— y la **partición medida** —una fusión de tres vías con el tronco por
rama—. Los cinco estados de abajo son la cota:

| estado | significado |
|---|---|
| `SIN_TRABAJO` | **0 commits propios**: la rama ya está en el tronco, no pide aterrizaje ni rebase |
| `AL_DIA` | la rama contiene el tronco y tiene trabajo propio: no pide acto |
| `REBASAR_LIBRE` | **0 clases de identidad** tocadas por los dos lados **e historia lineal**: rebase sin conflicto textual |
| `REBASAR_CON_MERGE_INTERNO` | clases disjuntas pero **la rama guarda un merge**: el replay lo re-ejecuta y la resolución no se reproduce. No se prueba nada: `clases_comunes` sale vacía y `riesgos` publica lo que la rama toca |
| `REBASAR_CON_RIESGO` | las clases comunes, para que el operador sepa qué archivos verá |

Y la ley que lo sostiene, medida el 27-Nov-2026:

> **La identidad de una ruta no es su nombre.** Comparando **nombres**, 11 de 17 conflictos
> de rebase quedaban fuera de la predicción en los PRs abiertos más viejos de `psf/requests`:
> el tronco había renombrado `requests/models.py` → `src/requests/models.py` y la rama tocó
> el nombre viejo, así que los conjuntos de nombres salían disjuntos y el par se leía «libre».
> Agrupando los nombres por clase de rename (`-M`, union-find): **0 de 17 fuera**. Sobre la
> cola del corpus: **0 de 10**. Total: **27 ramas, 27 conflictos, 0 fuera.**

Es **cota superior, no igualdad**: `orquestador-video-20261110` predijo 20 archivos y chocó
en 4; `espejo-publicaciones-20261111` predijo 2 y chocó en 0. Sirve para descartar gratis
—un `REBASAR_LIBRE` está probado sin merge-tree—, no para prometer.

**Corrección v0.8.0 — el descarte pedía una condición más.** Disjuntas las clases, la prueba
se apoyaba en que «no hay commit que reproducir ⇒ no hay ruta que ver». Falso para una rama
con un merge dentro: la base efectiva del replay es **anterior** al `merge-base` y el
conflicto puede caer en una ruta que ninguna de las dos listas netas publica como común.
Medido el 26-Nov-2026 sobre tres sujetos (210 ramas con trabajo, rebase real): de **23
`REBASAR_LIBRE`, las 22 con historia lineal rebasaron limpias y la única con merge interno
—`psf/requests` `pr/7065`, merge `fe0853c6`— paró en 3 conflictos**. Su merge es *malvado*:
`git merge-tree` de sus propios padres choca en los mismos 3 archivos. Por eso `REBASAR_LIBRE`
exige ahora `git rev-list --merges --count base..ref == 0`, y esa rama se publica como
`REBASAR_CON_MERGE_INTERNO`. Cuesta **una llamada más, sólo en la rama que iba a ser libre**.
El kit que recalcula estas cifras —sondas, TSV de cobertura y las 23 ramas con su veredicto—
está en [`evidencia/2026-11-26/`](evidencia/2026-11-26/README.md), sin red y sin ZIP.

**Contra el acto real**, no contra un oráculo: 28 ramas del corpus rebasadas de verdad
(`git rebase origin/main` con HEAD en la rama) el 27-Nov-2026. **14 `REBASAR_LIBRE` ⇒ 14
rebases limpios**; 14 `REBASAR_CON_RIESGO` ⇒ **10 con conflicto** (14 rutas) y 4 limpios;
**0 rutas fuera de las clases declaradas**. Un `REBASAR_LIBRE` no es una apuesta.

Sobre la cola de 15 PRs del 27-Nov-2026 (tronco `34ee1d2c8`): **7 `AL_DIA` · 1
`REBASAR_LIBRE`** (`agrupar-lectores`, 3 commits atrás) · **7 `REBASAR_CON_RIESGO`**
(`orquestador-video` con 20 archivos en juego, el resto 1–2). No cambia el RC: es el acto,
no el veredicto.

### La partición medida: `REBASE_LIMPIO` no es `REBASAR_LIBRE`

La cota tenía un techo que no era de implementación. Sobre **118 ramas abiertas de tres colas
públicas** (28-Nov-2026) acertaba **73**; la partición medida —una `git merge-tree
--write-tree` por rama contra el tronco, la misma que atribuye los conflictos de la matriz—
acertó **107 (90,7 %)**, y su lado bloqueado no falló ni una vez:

| cola | ramas | fusión limpia | `git rebase` limpio | acuerdo | falsas limpias | falsos rojos |
|---|---|---|---|---|---|---|
| `tiangolo/typer` | 46 | 28 | 25 | 43 | 3 | **0** |
| `encode/starlette` | 30 | 17 | 12 | 25 | 5 | **0** |
| `python-attrs/attrs` | 42 | 37 | 34 | 39 | 3 | **0** |
| **total** | **118** | **82** | **71** | **107** | **11** | **0** |

En la cola del corpus (13 PRs abiertos, tronco `e0c8f38c`) las 13 salieron bloqueadas y las
13 chocaron al rebasar de verdad: **49 de 49 en el lado bloqueado**, sin un falso rojo.

**Por qué la falsa limpia existe, y por qué no se cierra con este oráculo:** `git merge-tree`
funde dos árboles; `git rebase` **reaplica commit a commit**. Una serie donde cada commit choca
por separado puede fundirse limpia en conjunto — y dos de las once falsas limpias guardan un
merge interno, donde el replay re-ejecuta una resolución que el árbol no guarda. Por eso el
veredicto se publica en la dirección que sí es exacta: la lista de bloqueadas. `REBASE_LIMPIO`
**filtra** —separa el 31 % bloqueado sin fallar una sola vez, y de las que declara libres falla
13 de cada 100 al rebasarse de verdad—; **no promete**.

```console
$ merge-lattice-governor --repo /tmp/cola --base origin/main --prescribir --sin-plan --ref origin/pr/1858
PRESCRIPCIÓN · el acto que pide cada rama (fusión de tres vías contra el tronco)
  REBASE_LIMPIO 16 · BLOQUEADO_POR_TRONCO 13 · NO_MEDIDO 0 · AL_DIA 1 · SIN_TRABAJO 0
  cota de clases: REBASAR_LIBRE 4 · REBASAR_CON_RIESGO 22 · REBASAR_CON_MERGE_INTERNO 3
  · <ref>  atrás <n>  BLOQUEADO_POR_TRONCO: <k> archivo(s) chocan contra el tronco
      <ruta que choca contra el tronco>
  · <ref>  atrás <n>  REBASE_LIMPIO: la fusión con el tronco no choca, aunque <k> clase(s)
      común(es) lo dejaban abierto
```

Coste medido sobre las 30 ramas de `encode/starlette`, un solo hilo: **35,0 s con la fusión y
13,0 s con `--sin-friccion`** — 0,73 s por rama. Se paga una vez y se ahorra el rebase que iba
a fallar. `--sin-friccion` la apaga: entonces **ninguna** rama se declara limpia y la partición
publica `NO_MEDIDO` con su conteo, porque no medir no es cero.

Límites declarados: la fusión no aplica `.gitattributes` merge drivers, así que el veredicto es
el del merge genérico (una ruta que decide un driver viaja aparte en `drivers()`); y **necesita
blobs**, así que el clon parcial `--filter=blob:none` de «Primer minuto» sirve para `--lotes`
pero no para esto: ahí `merge-tree` no puede leer y el proceso para con `RC 2` y su remedio
declarado —un clon sin `--filter`—, en vez de publicar una limpia que no midió.

El kit que recalcula estas cifras —el instrumento, un TSV por cola con las 118 ramas y su doble
veredicto, las once falsas limpias nombradas y los recibos `--json`— está en
[`evidencia/2026-11-28/rebase/`](evidencia/2026-11-28/rebase/README.md), sin red y sin ZIP.

```console
$ merge-lattice-governor --base origin/main --prescribir --sin-plan --ref origen/rama-a --json
```

La salida de texto publica `SIN_TRABAJO` en **una línea agregada** y saca esas refs del
cuerpo: una rama que ya está en el tronco no es una rama de la cola, y listarla rama a rama
era lo que hacía parecer que la cola tenía 275 miembros.

```console
$ merge-lattice-governor --base origin/main --prescribir --sin-friccion
PRESCRIPCIÓN · el acto que pide cada rama (clases de rename, lectura pura)
  AL_DIA 7 · REBASAR_LIBRE 2 · REBASAR_CON_RIESGO 53
  SIN_TRABAJO 213: sus commits ya están en el tronco, no piden aterrizaje ni rebase
  REBASAR_CON_MERGE_INTERNO 1: la rama guarda un merge que el replay re-ejecuta,
  así que no se prueba nada
  · <ref>  atrás <n>  rebase sin riesgo textual medible
  · <ref>  atrás <n>  rebase con <m> merge(s) interno(s): <k> archivo(s) propio(s) en juego
      <ruta que la rama toca>
  · <ref>  atrás <n>  rebase con <k> archivo(s) en juego
      <ruta que puede chocar>
      … N más
  cota superior: 0 clases comunes e historia lineal ⇒ rebase sin conflicto textual;
  con clases, la lista es lo que puede chocar, no lo que chocará
```

Sin la fusión (`--sin-friccion`) la salida vuelve a la cota y el título lo dice; con ella, cada
rama cae en `REBASE_LIMPIO` o `BLOQUEADO_POR_TRONCO` y el nombre viejo sigue a la vista como
`cota de clases`, para que las dos capas se puedan contrastar en la misma pantalla.

El agregado y la línea `SIN_TRABAJO` son los medidos sobre la cola del 28-Nov-2026; las filas
por rama van con marcadores porque son 62.

### La copia hardera cuesta 32× y no compró ni una ruta (`--copias`)

`--find-copies-harder` sólo añade copias **desde fuentes que el diff no modificó** —los
renombrados ya los detecta `-M`—. Medido el 25-Nov-2026 sobre las **155 ramas vivas** del
corpus (12 000 commits), con el mismo binario y la misma caché:

| | `--prescribir` completo | por diff |
|---|---|---|
| sin el flag (**default**) | **40 s** | 101 ms |
| con `--copias` | **209 s** | 3 283 ms |

**5,2× de reloj para 0 veredictos.** Los tres estados salieron idénticos —`AL_DIA 18 ·
REBASAR_LIBRE 9 · REBASAR_CON_RIESGO 128`— y el cuerpo de la salida con `--copias` reproduce
**byte a byte** el de la versión anterior: el flag no cambió ni un renglón del censo. Lo que
sí cambia es **la lista de clases** de 22 de las 137 ramas: se estrecha, porque una copia que
sólo el flag veía entraba en la clase de identidad como si fuera una arista.

¿Y ese estrechamiento pierde cobertura? Se rebasaron **de verdad** las 22 ramas
(`git rebase --rebase-merges` sobre el tronco medido, en un clon `--shared`): las 22
conflictúan, produciendo **67 rutas** en conflicto.

- dentro de la cota ancha: **3** rutas
- dentro de la cota estrecha: **3** rutas — las mismas tres
- rutas que **sólo** la cota ancha cubría: **0**

De ahí sale una ley que la tabla anterior no podía ver:

> **La prescripción es función del diff neto `base..ref`; el acto re-aplica el grafo de
> commits.** Las tres rutas que la cota no ve son exactamente las rutas que el diff neto
> **no puede ver** y el replay **sí**: dos archivos creados y borrados dentro de la rama
> (aparecen en `git log --name-only`, no en `git diff --name-only`), y uno modificado sólo
> del lado de la rama, cuyo conflicto vive dentro de un merge que el replay re-ejecuta.

No es un defecto del flag: es el borde donde la cota y el acto dejan de hablar del mismo
objeto. Un `REBASAR_LIBRE` sigue probado; una lista de `riesgos` sigue siendo lo que **puede**
chocar.

El mismo día, dos `git rev-list --count` se sustituyeron por uno solo
(`--left-right --count`, que publica el par `(atrás, adelante)`): **57 ms frente a 228 ms**,
mismo número campo a campo.

```console
$ merge-lattice-governor --base origin/main --prescribir            # 40 s, 155 ramas
$ merge-lattice-governor --base origin/main --prescribir --copias   # 209 s, la cota ancha
```

### La matriz por parejas es O(N²), y por eso trae hilos (`--jobs`)

`--prescribir` es lineal en llamadas a git: **7,27 s** sobre 62 refs (28-Nov-2026). La
**matriz por parejas** no: un merge de prueba por par, ≈0,63 s cada uno, medido en un clon
del corpus con 190 parejas (20 refs) en **114,6 s** de serie. Extrapolado a 62 refs (1 891
parejas) son ≈20 min: la cifra que hace inútil la herramienta en un CI ajeno.

Lo que se puede abaratar sin tocar el teorema es el factor constante. Cada par es
independiente y de sólo lectura, así que la matriz corre en hilos: **114,6 s → 46,4 s
(`--jobs 8`) y 43,8 s (`--jobs 16`)** sobre las mismas 190 parejas, con las 190 filas
idénticas campo a campo (`clase`, `textual`, `simbolica`, `decision`). Más de 8 hilos no
mejora: el coste es arrancar procesos, no calcular.

Dos precauciones que el paralelismo exige y que están en el código: el `git init` del oráculo
y la lectura de `.gitattributes` se hacen **en serie antes** de abrir el pool (son cachés
perezosas: llenarlas desde dos hilos es una carrera), y el resultado se recoge con
`pool.map`, que preserva el orden de entrada — la matriz no cambia de orden por paralelizarse.

### Censo de la cola: la población se declara antes que el porcentaje

`--prescribir` sobre las **309 ramas** `origin/worker/*` del clon desechable (28-Nov-2026, tronco
`34ee1d2c`, 258 bases distintas, un `diff` por base y por rama — no dos por rama) dio
`AL_DIA` 17 · `REBASAR_LIBRE` 224 · `REBASAR_CON_RIESGO` 68. **Ese 72,5 % era un artefacto
de población, y esta sección lo corrige.** De las 275 refs locales, **213 ya están contenidas
en el tronco** (`git merge-base --is-ancestor`): no tienen commits propios, rebasan limpias
por no tener nada que reaplicar y entraban como `REBASAR_LIBRE`. La población viva es **62**.

| estado (275 refs locales) | v0.6.0 | v0.6.1 |
|---|---|---|
| `SIN_TRABAJO` (ya en el tronco) | — | **213** |
| `AL_DIA` | 7 | 7 |
| `REBASAR_LIBRE` | **215** | **2** |
| `REBASAR_CON_RIESGO` | 53 | 53 |

**Dos poblaciones, no una.** El censo publicado en v0.6.0 enumeró **309** refs en el clon
desechable —34 más de las 275 que el árbol de trabajo tiene cargadas— y dio `AL_DIA` 17 ·
`REBASAR_LIBRE` 224 · `REBASAR_CON_RIESGO` 68. En **ese** marco las contenidas en el tronco son
**218** (`rev-list --count tronco..ref == 0`, medido): v0.6.1 las publica como `SIN_TRABAJO`,
`REBASAR_LIBRE` baja a **6** y quedan **91** vivas. La tabla de arriba es el marco del árbol de
trabajo (275 · 213 · 62) y es la que se rebasó de verdad. Las dos cuentas son correctas y nombran
poblaciones distintas; publicar una sola «la» cifra era el defecto.

**Contra el acto real, con la población declarada** (62 ramas vivas, clon desechable,
`git rebase --rebase-merges` sobre `34ee1d2c8`):

| prescrito | n | rebase limpio | conflicto |
|---|---|---|---|
| `AL_DIA` | 7 | **7** | 0 |
| `REBASAR_LIBRE` | 2 | **2** | 0 |
| `REBASAR_CON_RIESGO` | 53 | 7 | **46** |

**9 de 9 veredictos «sin riesgo» respetados y 0 falsos seguros**; las 46 en conflicto
publicaron **109 rutas, 1 fuera de las clases declaradas** (una `BITACORA/bloque-*.md`
nueva): **0,9 %**. El rezago no es el predictor, y ahora tampoco lo es el tamaño aparente de
la cola.

**El instrumento también tenía su marco.** Sin `--rebase-merges`, 3 ramas `AL_DIA` —con
mergers del tronco dentro de su historia— se leían en conflicto sobre `BITACORA/registro.jsonl`:
el aplanado reaplica commits que el tronco ya tiene. Con el instrumento corregido, 7/7 limpias.
Una rama que ya contiene el tronco no se rebasa: se mide con la pregunta correcta.

**El rezago no es el predictor** —medido sobre la misma cola del 28-Nov-2026—:

| rama | atrás | clases en juego |
|---|---|---|
| `mac/grafo-js-20261029` | **1793** | **2** |
| `voz-rebasada-20261121` | 12 | 1 |
| `cifras-vivas-20261120` | 113 | 5 |
| `voz-terreno-en-el-repo-20261110` | 496 | 2 |

Mil ochocientos commits de rezago con dos clases contra doce commits con una. Cualquier
umbral `τ_lag` que declare «reconstruir el diff neto en vez de rebasar» corta el conjunto
equivocado: **lo que decide es el traslape de clases de rename, no la distancia**.

**La 24/24 de v0.6.0, con su población:** el número se sostiene (24 ramas rebasadas de
verdad, 24 limpias), pero 213 de las 215 «LIBRE» de donde salió ya estaban en el tronco. Lo
que prueba la ley no es esa muestra: es la tabla de 62 ramas vivas de arriba, donde las
`REBASAR_CON_RIESGO` publican sus conflictos dentro de clase con **1 ruta fuera de 109**.

## Lotes: agrupar PRs que conmutan en una sola corrida de CI (`--lotes`)

En un equipo mediano el coste no es el merge: es quemar minutos de CI en serie sobre PRs que
**algebraicamente conmutan**. `--lotes` colorea el grafo de choque y publica las corridas
mínimas sin un solo merge:

```console
$ merge-lattice-governor --base main --lotes --ref rama-a --ref rama-b --ref rama-c --ref rama-d
SUJETO · 4 ramas · tronco main (d434ce8c)
LOTES · 2 corrida(s) de CI · soporte por archivo o prefijo, sin un merge
  pares 6 · seguros 5 (soporte disjunto) · no seguros 1 (comparten archivo o se pelean por un nombre)
  cota inferior del número de lotes: 2 (ramas que tocan un mismo archivo)
  lote 1 (3): rama-a, rama-b, rama-c
  lote 2 (1): rama-d
  la voraz alcanza la cota inferior: el número de lotes es mínimo
  precondición CUMPLIDA · 4 de 4 ramas rebasadas al tronco: el lote se promete sobre esta cola
```

El tronco avanza un commit y **la partición no cambia**, pero ya no vale: las cuatro ramas
publican como suyo lo que el tronco movió.

```console
  precondición INCUMPLIDA · 4 de 4 ramas atrasadas respecto al tronco (peor: rama-a atrás 1); una rama atrasada hay que rebasarla antes: reordenar el plan no lo repara
  a rebasar: rama-a(-1), rama-b(-1), rama-c(-1), rama-d(-1)
```

**El álgebra.** Tras rebasar, dos ramas comparten el tronco como **base común**; un merge a
tres bandas con una sola base no puede chocar entre conjuntos de cambios sobre archivos
disjuntos —donde «disjuntos» incluye que ninguna ruta sea directorio de la otra: `dw` frente
a `dw/inner.txt` no comparten ruta y chocan igual—. Entonces cada clase de color de un grafo
donde la arista es «comparte archivo o prefijo» es un lote que se integra y se prueba entero,
sin conflicto. Coste: **un `diff` por rama**, no `N(N-1)/2` merges.

**La precondición es el error caro, y ya no se declara: se mide.** La relación es un
enunciado sobre merges **post-rebase**. Medida contra parejas **pre-rebase** —cada rama con
su propia base— publica **40 pares seguros falsos de 105** en la cola del corpus: el choque no
viene del par, viene de que la rama está atrasada y el tronco le tocó el mismo archivo.
Reordenar el plan no lo repara; rebasar sí. Es la tercera aparición de la misma forma —deuda
sin techo, base global frente a `merge-base` por pareja, soporte sin marco—: **una métrica sin
su marco miente en silencio.**

Por eso `--lotes` cuenta, por rama y sin leer un blob (`rev-list --left-right --count`), los
commits del tronco que la rama no tiene, y nombra las que hay que rebasar. Cuesta **una
llamada por rama**: medido el 28-Nov-2026 sobre una cola real de 14 PRs, la salida entera pasó
de 6,0 s a 6,8 s. Esa misma cola publica la trampa: 91 parejas, 50 seguras, mínimo 7 corridas
de CI —y **13 de sus 14 ramas atrasadas**, la peor 849 commits, de las cuales **13 no rebasan
limpias**: chocan con un archivo que el tronco movió antes de que el par importe. El plan de
lotes supone una cola viva; la primera tarea de una cola muerta no es reordenarla.

**Medido sobre el marco correcto** (clon desechable, 28-Nov-2026):

| muestra | pares | seguros → limpios | no seguros → conflicto |
|---|---|---|---|
| 15 ramas de la cola, rebasadas | 10 | **9/9** | **1/1** (en el archivo exacto declarado) |
| 24 ramas `REBASAR_LIBRE` de v0.6.0, rebasadas † | 276 | **276/276** | — (ninguna comparte archivo) |

† La muestra de 24 salió de las 215 «LIBRE» de v0.6.0, de las que **213 ya estaban en el
tronco** (§ *la población se declara antes que el porcentaje*): el número se sostiene, la
población no probaba lo que parecía. La fila que prueba la ley es la de 15 ramas.

**Cotas.** `χ(G) ≥ ω(G)`, y `ω(G) ≥ max_archivo |{ramas que lo tocan}|` —toda rama que toca
un archivo es adyacente a todas las demás que lo tocan— es exacta y gratis. La coloración
voraz por grado decreciente da la cota por arriba y **no es mínima**: la coloración exacta es
NP-dura. Cuando ambas coinciden, la salida lo dice (`el número de lotes es mínimo`).

**Y coinciden siempre en lo medido.** El hueco `voraz − cota` es **0 en 6 de 6 colas**
(29-Nov-2026): `gh-stack` 4/4, `vitejs/vite` 33/33, `curl/curl` 30/30, `python-poetry/poetry`
12/12, `cli/cli` 14/14, `atlantis` 71/71. La población cubre de 6 a 71 PRs, y en todas el
recibo publica `minimo_probado: true` con el certificado al lado: no hace falta coloración
exacta para prometer un plan mínimo en una cola real. El falsador de esa frase es un solo
recibo con `numero_de_lotes > cota_inferior`; el día que exista, la salida deja de decir
«mínimo» sola y esta línea se borra. Que la salida **sepa** decirlo no se supone: lo ejerce
`tests/test_lotes.py` sobre un ciclo de cinco ramas —`χ = 3`, `ω = 2`—, donde el recibo
publica `minimo_probado: false` y el texto nombra el hueco en vez de prometer un mínimo.

**Límite declarado:** el soporte es por archivo. Dos ramas que tocan el mismo archivo en
líneas distintas pueden mergear limpias y cuentan como `NO SEGURAS`. La relación sirve para
**prometer** lotes, no para descartar pares.

## Límite del driver: se nombra, no se ejecuta

Un `merge=<driver>` en `.gitattributes` corre dentro del merge real, y este instrumento no
lo ejecuta. Por eso el veredicto de esas parejas es **`NO_MEDIDO` con el nombre del driver**,
nunca «limpio»: un driver propio (union, ledger, derivado) puede resolver, abortar o
reescribir, y ejecutarlo desde un instrumento de lectura sería escribir en el sujeto.

## Límite del clon parcial: el predicado exacto lee blobs

`merge-tree --write-tree` **abre los blobs** del sujeto, así que un clon
`--filter=blob:none` (habitual en CI y en asistentes que ahorran disco) falla con
`unable to read blob object <oid>`. Medido el 26-Nov-2026 en `encode/httpx`: el clon
filtrado sale RC 2 nombrando la causa; `git fetch --refetch` repuebla casi todo pero dejó
**un blob pendiente** y volvió a fallar; el clon completo resolvió las 45 parejas
(**42 por teorema, 3 por merge**). El fallo es **ruidoso por diseño** —RC 2 con la causa y
el remedio—, nunca un verde silencioso. La 0.3.1 cambia el mensaje: antes culpaba a la
versión de git.

Réplica medida el 29-Nov-2026 sobre `curl/curl` (61 PRs): `--filter=blob:none` vuelve a
morir con `unable to read blob object` (RC 128) y el clon completo resuelve. Lo que sí
sirve el clon parcial es **leer soportes** con `git diff --name-status -M`, porque git
carga cada blob bajo demanda: por eso la paridad conjunto por conjunto de la sección
anterior se midió en 18 s y no en los 548 s del clon entero.

## Uso

```
merge-lattice-governor --repo . --base origin/main --holgura-inicial X \
                       [--ref REF ...] [--ratio R] [--banda B] \
                       [--max-n 18] [--prioridad RAMA=PESO ...] \
                       [--sin-parejas] [--sin-plan] [--sin-optimizar] \
                       [--prescribir] [--lotes] [--sin-friccion] [--ignorar-driver] \
                       [--jobs N] [--json] [--resumen RUTA] [--self-test] [--version]
```

La cola abierta de un repositorio ajeno tiene su propio verbo, y no clona:
`mlg queue --repo <dueño>/<repo> [--exacto] [--json | --recibo evidencia.json]` —
pre-filtro, no veredicto: declara sus choques ciertos, no certifica los ausentes.

`--holgura-inicial` es **obligatoria**: una solvencia sin punto de partida es una ficción.
Sólo `--sin-plan` la exime, porque un repositorio ajeno no declara esta ley de masa: ahí la
matriz se publica y el plan se declara `NO_MEDIDO` en vez de inventarse con otro techo.

| RC | Significado |
|---|---|
| `0` | el plan integra todas las ramas y ninguna pareja es incompatible |
| `1` | hay una rama que no cabe en ningún orden solvente, una pareja incompatible (conflicto textual, historias ajenas o colisión simbólica), o un duplicado interno en la rama auditada |
| `2` | entrada inválida, o `NO_MEDIDO`: un archivo que no se pudo leer como Python no es un par limpio |

Con `--sin-plan` el conflicto textual es el dato, no la parada: la matriz informa y sale
RC 0. Las otras dos clases **sí paran en ese modo**, y por razones distintas: una
`COLISION_SIMBOLICA_AST` es un hecho sobre el contenido —dos ramas que no pueden convivir—,
y un `NO_MEDIDO` es un archivo que no se pudo leer. `NO_MEDIDO` nunca degrada a 0 en ningún
modo.

Además del plan, imprime un bloque `OPERAR` con las líneas `git merge --no-ff` en el orden
resuelto — el plan no es una opinión, es un guion ejecutable.

Un conflicto textual **no** excluye la rama: se resuelve a mano y sigue. Pero el `git merge`
de ese paso sí se detiene, así que el guion lo dice debajo:

```
  git -C . merge --no-ff origin/pr-401 -m "merge: pr-401"
    ⚠ conflicto textual con pr-402 en tools/panel.py: el merge se detiene, resuelve y commitea
```

Medido el 26-Nov-2026 sobre una cola real de 15 PRs: **74 de 105 parejas** chocan de
verdad, y **61** de ellas en rutas que el merge genérico decide (las otras 13 las decide un
`merge=<driver>` declarado en `.gitattributes` y salen `NO_MEDIDO`). Un plan que imprimiera
`git merge` sin ese aviso fallaría en el primer paso del par, y quien lo corre por primera
vez leería el fallo como que la herramienta no funciona.

| bandera | qué cambia |
|---|---|
| `--sin-optimizar` | corre el merge también cuando el soporte es disjunto: diferencial del teorema, para auditar el atajo |
| `--sin-friccion` | no mide el choque de cada rama con el tronco (una menos por rama atrasada) |
| `--ignorar-driver` | no lee `.gitattributes`: el veredicto es el del merge genérico puro — aproximación declarada, no medida |
| `--jobs N` | hilos de la matriz por parejas (`0` = auto, tope 8; `1` = serie). El orden de la matriz no cambia |

## Ejemplo real

Corrida sobre un tronco de 209 713 líneas de producto. Holgura inicial **−1 020,35**
(deuda heredada, no de esta ventana). Bloque tal como lo imprimió **0.1.1**; 0.1.2 añade la
línea `CRITERIO` y la columna `NO_MEDIDO` a la matriz, sin cambiar ninguna cifra:

```
SUJETO · 4 ramas · tronco origin/main (34ee1d2c)
HOLGURA INICIAL -1020.35 · banda 0.05 · ratio 1.3698

  rama                        base         arnes    vivo     sim    Δholgura
  trinquete-vitrina           34ee1d2c         0    1029       0    +1460.97
  techo-vivo                  34ee1d2c        98       0       0      -98.00
  orden-b3                    34ee1d2c       145       0       0     -145.00
  panel-ratio                 34ee1d2c       151       0       0     -151.00

MATRIZ DE PAREJAS (6 pares)
  CONMUTA_LIMPIO 6 · COLISION_SIMBOLICA_AST 0 · CONFLICTO_TEXTUAL 0 · HISTORIAS_AJENAS 0

PLAN EXACTO · 4/4 integradas
  1. trinquete-vitrina      -1020.35 →      +440.62
  2. techo-vivo              +440.62 →      +342.62
  3. orden-b3                +342.62 →      +197.62
  4. panel-ratio             +197.62 →       +46.62
```

Sin la rama de pago el plan devuelve **0 integradas**: el trinquete no es una rama más, es
la que hace que las otras tres quepan. Y quitar una de las tres de cierre para meter otra
ramas distinta es una decisión aritmética, no de gusto.

## Lo que este instrumento declara y no mide

Un instrumento honesto dice dónde deja de ver.

- **Strictamente `> 0`.** Es **más estricto** que una ley que trunca la deuda a cero y
  cuenta cada toque de piso. Si tu invariante real es «deuda ≤ banda», una rama que aquí
  sale excluida puede ser legal allí: aquí se declara insolvente porque el prefijo queda
  por debajo de cero, y eso es un hecho distinto de una cota de banda.
- **El delta es aditivo y el orden no lo cambia.** Cierto para una ley lineal; falso si
  rebasar una rama cambia su propio diff. El planificador ordena *aterrizajes*, no rebases:
  la atribución al tronco **dice** cuándo el acto es rebasar, pero no rebasa.
- **Conflicto textual medido, sin seguir renombrados a mano.** Se mide con
  `git merge-tree --write-tree` sobre el ODB del sujeto montado por `alternates`, que es el
  merge real incluidos los `merge=<driver>`: los objetos que escribe van a un ODB desechable
  en `tmp`, no al del repositorio auditado. La detección de renombrados es la de `ort` con
  su umbral por defecto, no un `-M` explícito sobre historial completo.
- **Colisión simbólica: Python y métodos de test.** Se detectan `def test_NN…` con ordinal
  y también los `def test_*` sin ordinal (mismo nombre en la misma clase: el segundo pisa al
  primero). El filtro por la base de la pareja evita que un test heredado cuente como
  colisión. Un **duplicado idéntico** —mismo nombre y mismo cuerpo a los dos lados— no es
  colisión: el merge deja el método repetido y las dos copias son la misma función. Se
  publica aparte, en `identicos` por pareja y en el bloque `duplicados`, porque un cero ahí
  significa *mirado y no hay*. No cubre `pytest` parametrizado, `setattr` dinámico ni otros
  lenguajes.
- **El predicado comparaba nombres, y eso no mide pérdida.** Medido el 26-Nov-2026 sobre 15
  PRs reales (105 parejas): 2 parejas marcadas `COLISION_SIMBOLICA_AST` con 75 hallazgos por
  nombre compartido, y los **75 con el cuerpo idéntico** ⇒ 0 tests perdidos. Falsos
  positivos: 75 de 75. Con la huella del cuerpo (`ast.dump` sin números de línea) el número
  real de pérdidas es **0**, y ahora se sabe porque se mide, no porque no se miró.
- **El plan no propone una pareja que choca.** Una colisión simbólica no la arregla el
  orden: si dos ramas declaran el mismo test, sólo una puede aterrizar. El planificador
  recibe el grafo de parejas incompatibles y elige un conjunto independiente, así que la
  excluida **aparece por su nombre** en `excluidas` y el proceso sale con RC 1 (`PARADA`).
  El instrumento no elige por ti cuál de las dos sobrevive: eso es una decisión tuya.
- **Compone parejas y audita una rama sola, pero no las confunde.** Un archivo con dos
  `def test_07_*` en la misma clase es una colisión interna de esa rama: `--sin-plan --ref R`
  la busca contra el merge-base de `R`, con el mismo predicado y el mismo testigo. La unidad
  del *plan* sigue siendo el par; la de la *auditoría* es la rama.
- **Un archivo ilegible no es un archivo sin tests.** `SyntaxError` y `ValueError` (byte
  nulo) se publican como `NO_MEDIDO` con su motivo, y la corrida sale RC 2. Medido el
  25-Nov-2026: dos ramas tocando el mismo archivo, una con un error de sintaxis lejos del
  otro cambio, dan `merge-tree` RC 0 y la matriz decía `CONMUTA_LIMPIO`; el merge real deja
  un archivo que `ast.parse` rechaza. El instrumento no puede ver lo que no puede leer, pero
  sí puede dejar de llamarlo limpio. La matriz sólo lee los archivos que **las dos** ramas
  tocan; el archivo roto de una sola rama lo publica `--sin-plan --ref R`, que audita la rama
  entera contra su base. Los dos modos son complementarios y así se declara.
- **Maximiza el número de ramas integradas por defecto, no la holgura que queda.** Entre un
  plan de 7 ramas que cierra en +125,62 y otro de 6 que cierra en +46,62, elige el de 7. El
  criterio se declara con `--prioridad RAMA=PESO`: con `--ref a --ref b --prioridad a=3
  --prioridad b=0` el mismo motor resuelve el plan estratégico, y el desempate final sigue
  siendo la holgura. Lo que *no* hace es adivinar prioridades: sin `--prioridad`, todas
  pesan 1 y se dice en `CRITERIO`.
- **Exacto hasta `--max-n` (18).** Por encima, el plan pasa a voraz y lo **dice**
  (`exacto: false`): un plan voraz sigue respetando la solvencia de cada prefijo, pero ya
  no garantiza el máximo número de ramas integradas.
- **Mide líneas, no intención.** Un `docstring` que documenta producto sigue siendo arnés
  si vive en `tools/`. La clasificación es por ruta, declarada, no adivinada.

## Salida `--json`

Un solo sobre para los cuatro modos (plan, matriz sola, rama sola, lotes). El consumidor no
necesita saber en cuál está para leerlo. `--resumen RUTA` escribe en el mismo acto el texto
legible que si no hubiera `--json`: una corrida, dos lecturas del mismo sujeto —dos corridas
serían dos mediciones que pueden discrepar, y el texto no se re-renderiza fuera del CLI—.

| Clave | Tipo | Nota |
|---|---|---|
| `schema` | `"merge-lattice-governor/1"` | forma del sobre, no del contenido |
| `criterio` | string | qué se maximizó; sin `--prioridad` se dice que todas pesan 1 |
| `holgura_inicial` | número o `null` | `null` = `NO_MEDIDO`, nunca `0` |
| `ramas[]` | objetos | `arnes`/`vivo`/`sim`/`delta_holgura` valen `null` sin masa; `friccion_con_tronco` es `[]` (medido y limpio) o `null` (no medido, con `--sin-friccion`) |
| `parejas[]` | objetos | `clase` + testigos (`simbolica`, `textual`, `identicos`) + `driver` (rutas con `merge=`), `decision` (`TEOREMA`/`MEDIDO`), `atribucion` (`TRONCO`/`PAR`/`null`), `prefijo[]` (pares `directorio · ruta` que impidieron el atajo por choque archivo/directorio, vacío en el caso normal) e `idempotentes[]` (rutas comunes con la misma firma `(modo, blob)`: rutas que no hacen falta mergear); `ilegibles[]` son motivos completos |
| `decisiones` | objeto | `{TEOREMA, MEDIDO}`: cuántos pares se decidieron sin mergear (soporte disjunto o firma idéntica) |
| `atribucion` | objeto | `{TRONCO, PAR}`: de los pares en conflicto, cuántos se explican por el tronco (reparación: rebasar) |
| `marco` | string | sólo en `--lotes`: la precondición post-rebase que la relación segura exige, publicada con el número |
| `precondicion` | objeto | sólo en `--lotes`: `cumplida` (booleano), `ramas_rebasadas`/`ramas` y `atrasadas` = `ref → commits del tronco que no tiene`; vacío es medida, no `NO_MEDIDO` |
| `lotes[]` | listas de refs | sólo en `--lotes`: cada lista es una corrida de CI sin choque posible |
| `soportes` | objeto | sólo en `--lotes`: `ref → archivos` del delta, `[]` es medida |
| `cota_inferior` | entero | sólo en `--lotes`: `ω(G) ≥ max_archivo |{ramas}|`, exacta y gratis |
| `minimo_probado` | booleano | sólo en `--lotes`: `true` = la voraz alcanzó la cota, el número de lotes es mínimo |
| `prescripcion` | lista u `null` | el acto por rama `{ref, atras, estado, clases_comunes[], riesgos[], merges, bloqueada, chocan[]}`; `chocan` son las rutas que la fusión de tres vías con el tronco encuentra en conflicto (`[]` medido y limpio, `null` no medido con `--sin-friccion`) y `bloqueada` es `true`/`false`/`null` con la misma regla, nunca `false` por no haber mirado; en `REBASAR_CON_MERGE_INTERNO` las clases comunes son `[]` y `riesgos` publica lo que la rama toca, porque no hay prueba que dar; `null` = no pedido con `--prescribir`, `[]` no ocurre (siempre hay al menos una rama) |
| `particion` | objeto | los conteos de la partición medida —`REBASE_LIMPIO`, `BLOQUEADO_POR_TRONCO`, `NO_MEDIDO`, `AL_DIA`, `SIN_TRABAJO`— tal como los publica el texto: una cifra que el consumidor no tiene que recalcular sumando la lista |
| `duplicados` | objeto | `duplicados_identicos` (pares de `def`) y `parejas_con_duplicados_identicos` (pares de ramas): dos unidades, dos claves |
| `idempotentes` | objeto | `rutas_idempotentes` (rutas) y `parejas_idempotentes` (pares de ramas): dos unidades, dos claves |
| `ilegibles` | lista de rutas | agregado por ruta; `[]` es medida, no ausencia |
| `resumen` | objeto o `null` | `null` en rama sola: 0 pares no es un resumen |
| `sola` | objeto o `null` | sólo en `--sin-plan --ref R` |
| `plan` | objeto o `null` | `null` cuando no hay holgura que decidir; `plan.textual_en_plan[]` lista `{rama, posicion, con, rutas}` de los pasos que se detienen |

Las claves están siempre: una clave que aparece condicionalmente convierte «no hay» en «no
sé» — medido el 25-Nov-2026 con un consumidor propio que se rompía en `datos["ilegibles"]`
justo cuando no había nada ilegible. En modo rama sola (`--sin-plan --ref R`) `decisiones` y
`atribucion` viajan como objeto vacío: no hay pares que contar, y un cero ahí se leería como
una matriz medida.

## GitHub Actions

```yaml
- uses: actions/checkout@v4
  with: { fetch-depth: 0 }
- run: pip install git+https://github.com/alexisromtz-lab/merge-lattice-governor@v0.10.9
- run: merge-lattice-governor --base origin/main --holgura-inicial 0
         --ref origin/pr-401 --ref origin/pr-402 --ref origin/pr-403
```

(El wheel viaja como artefacto del release mientras no haya PyPI: se instala por URL, y
`pip install merge-lattice-governor` todavía no resuelve.)

## Medido sobre una cola real: 15 PRs, 105 parejas

Antes de tocar un repositorio ajeno, la cola de 15 PRs abiertos de un tronco propio, todas
las parejas (`15·14/2 = 105`), base = `git merge-base` de cada pareja. Cifras de la 0.3.0
(tronco `34ee1d2c`), predicado exacto y driver declarado:

| clase | parejas |
|---|---|
| `CONMUTA_LIMPIO` | 26 |
| `CONFLICTO_TEXTUAL` | 61 |
| `NO_MEDIDO` (ruta con `merge=<driver>` que tocan los dos lados) | 18 |
| `COLISION_SIMBOLICA_AST` | 0 (75 duplicados idénticos, ver abajo) |
| `HISTORIAS_AJENAS` | 0 |

Desglose que la tabla de arriba esconde y que el instrumento publica en `--json`:
`DECISIÓN` **TEOREMA 25 · MEDIDO 80**; `ATRIBUCIÓN` **TRONCO 57 · PAR 4**; 27 parejas tocan
alguna ruta con driver (13 sólo driver, 9 mixtas, 5 sin conflicto genérico).

Tres hechos que sólo aparecen al medir la cola entera y que cambian la conclusión:

1. **Ningún orden de merge era solvente al empezar.** Con holgura inicial −22, el plan
   integraba 0/15. Con una sola rama de pago por delante (+440,62) el mismo motor integra
   7/15 y cada prefijo sigue siendo positivo hasta +125,62. El cuello de botella no era
   encontrar trozos pequeños: era restaurar la cubeta.
2. **74 de los 105 pares chocan de verdad, y 57 de ellos se explican por el tronco.** La 0.2.x
   publicaba 61 porque 13 conflictos ocurrían en rutas gobernadas por `merge=platino-derivado`,
   que no dejan marcas. La cifra vieja no era un error de conteo: era un predicado mirando
   donde el driver no escribe.
3. **Las «2 colisiones simbólicas» no eran colisiones.** 75 parejas de `def` con el mismo
   nombre y 75 cuerpos idénticos: 0 tests perdidos. La cifra publicada el 25-Nov era un
   falso positivo del predicado, y este README lo dice en lugar de borrarla.

## Medido sobre repositorios ajenos

La matriz no se validó sólo con ramas propias. Dos repositorios públicos, diez PRs
abiertos cada uno, todas las parejas (`N·(N−1)/2 = 45` por repo), base **el merge-base de
cada pareja** —verificado igual a `git merge-base A B` en los 90 pares—:

| repositorio | tronco | refs | pares | con archivo común | limpio | textual | simbólico | `NO_MEDIDO` |
|---|---|---|---|---|---|---|---|---|
| `psf/requests` | `origin/main` `3c7baaa0` | 10 | 45 | 44 | 41 | 4 | 0 | 0 |
| `encode/httpx` | `master` `7cff5f79` | 10 | 45 | 25 | 45 | 0 | 0 | 0 |

Los 4 conflictos textuales son todos contra el mismo PR y el mismo archivo
(`src/requests/models.py`): un solo PR mal ubicado ya bloquea cuatro aterrizajes.

Cuánto decide el teorema depende de lo frescas que estén las ramas, y eso se mide: en
`requests` el teorema resuelve **1 de 45** parejas y el merge **44** (10/10 ramas atrasadas);
en `httpx`, **42 y 3** (2/10 atrasadas). La atribución de `requests` deja los 4 conflictos
enteros en el tronco (**`TRONCO 4 · PAR 0`**), que es exactamente lo que predice la sección
siguiente. Medido el 26-Nov-2026 con la 0.3.0.

La columna que importa para el predicado simbólico es la de **oportunidades**: parejas donde
los dos lados añaden algún `def test…` en la misma `(archivo, clase)` —el único escenario
donde puede haber shadowing—. Son **6/45** en `requests` y **3/45** en `httpx`; en las 9 se
examinaron los símbolos y **0 chocaron** (0 ordinales compartidos, 0 nombres compartidos).
Eso no es un defecto del predicado: es que ahí no había nada que encontrar, y por eso el
marcador dice «examinado y limpio» en vez de «no mirado». Los testigos de fuego real están
donde sí los hubo: 20 coincidencias ingenuas → **1** colisión intra-clase en un corpus
propio, y 3 → 1 por pareja.

Métodos de test nuevos en el periodo: 14 en 6/10 ramas (`requests`) y 54 en 6/10 (`httpx`).

```bash
git clone https://github.com/psf/requests && cd requests
git fetch origin 'refs/pull/*/head:refs/heads/pr-*'
merge-lattice-governor --base origin/main --sin-plan --json \
    --ref pr-7184 --ref pr-7194 --ref pr-7201 --ref pr-7213 --ref pr-7217 \
    --ref pr-7388 --ref pr-7415 --ref pr-7471 --ref pr-7513 --ref pr-7520
```

Nada de esto escribe en el repositorio auditado: `merge-tree --write-tree` escribe sus
objetos en un ODB desechable en `tmp` que ve el ODB del sujeto por `alternates`, así que ni
el ODB ni el índice del sujeto se tocan. Requiere git ≥ 2.38 (probado con 2.39.5); el
predicado exacto necesita `merge-tree --write-tree`, que es de 2.38 en adelante.

## La cola entera de un repositorio ajeno

Medir una rama es un comando; medir una cola entera es una receta, y la receta se escribe
una vez. `scripts/recibo_cola.py` enumera la cola viva con `gh`, materializa cada punta
como un ref en un clon efímero —un solo `git fetch` para todas las refs—, corre el
gobernador en `--lotes --prescribir --json` y deja un recibo con el crudo, su `md5` y los
segundos de reloj, de modo que el resultado se recalcula sin volver a clonar:

```bash
python scripts/recibo_cola.py --slug python-poetry/poetry --limite 200
```

El clon vive en `TemporaryDirectory` y se purga al salir: el árbol de quien lo invoca no
gana una ruta y el repositorio auditado no recibe una escritura. Medido el 28-Nov-2026
sobre cinco colas —744 abiertas, 700 medidas—:

| cola | lenguaje | abiertos | medidos | bloqueados | tasa | `atras` mediano |
|---|---|---:|---:|---:|---:|---:|
| `vitejs/vite` | TypeScript | 300 | 290 | 138 | 47,6 % | 288,5 |
| `runatlantis/atlantis` | Go | 209 | 207 | 95 | 45,9 % | 194,0 |
| `tiangolo/typer` | Python | 46 | 46 | 21 | 45,7 % | no medido |
| `encode/starlette` | Python | 30 | 30 | 13 | 43,3 % | no medido |
| `python-poetry/poetry` | Python | 159 | 127 | 31 | 24,4 % | 41,0 |

La tasa se calcula sobre lo medido, `REBASE_LIMPIO + BLOQUEADO_POR_TRONCO`, nunca sobre la
cola: un PR al día no es un PR limpio. Y no es una constante del ecosistema: `atras` —los
commits que el tronco ha avanzado desde el merge-base de cada rama— la ordena y la satura
en 46–48 %. El mecanismo, la predicción registrada antes del cuarto punto y su falsador
están en [`evidencia/2026-11-28/colas/`](evidencia/2026-11-28/colas/README.md).

## Cómo se entrega un recibo a un humano que no te conoce

Un recibo mal despachado es peor que no medir: gasta el único turno de atención que un
mantenedor te va a dar. Medido el 28-Nov-2026 en `runatlantis/atlantis#260`: un comentario
de 400 palabras con el recibo completo —procedencia, `uvx`, cotas, reproducción— recibió de
un *Contributor* del proyecto, en **una hora**, la respuesta entera:

> *I can't make sense of anything on that comment*

La medición era correcta y el acto falló. La regla que sale de ahí tiene **tres capas**, y no
se sube de capa sin que la pidan:

1. **Su problema, en su idioma.** Tres líneas, cero vocabulario propio, una o dos cifras **de
   su repositorio** y el límite declarado. Nada más. Si en tres líneas no cabe, el recibo no
   está listo: está sin traducir. Y **se abre por el hecho, nunca por la disculpa**: un
   «perdón, me expliqué mal» gasta el turno en quien escribe, no en lo que le pasa al otro.
   Si hay que desdecir algo, se desdecide **al final**, después de haber dado algo.
2. **El comando**, sólo si preguntan cómo se calculó. Un comando, reproducible en frío.
3. **El crudo** —`recibo.json`, su `md5`, el reloj— sólo si insisten en verificar.

**Vocabulario que no viaja hacia afuera**, porque nombra nuestra aritmética y no su dolor:
`cota superior` · `cota inferior` · `falsador` · `partición` · `conmutación` · `retículo` ·
`anticadena` · `RC` · `ΔA` · `ODB` · `recibo` —y peor: los nombres de nuestros repositorios,
`uvx`, `md5`, `sha256`, cifras de nuestros propios bancos—. Si una frase necesita uno de
estos para tener sentido, la frase no es para afuera.

**La prueba de la capa 1:** que un ingeniero de ese proyecto pueda repetir la frase a un
compañero sin traducirla. Si tiene que preguntar «¿qué es una cota?», se falló en la capa 1,
no en la 2.

### La regla no basta: tiene lector

Una regla de estilo que nadie mide es una intención. `scripts/gate_salida_externa.py` la mide
sobre el borrador **antes** de que llegue a un hilo ajeno, y devuelve un veredicto con siete
clases y un solo RC:

| clase | qué bloquea |
|---|---|
| `FUERA_FORMATO` | tablas que llegan concatenadas, `\n` sin materializar, líneas de más de 400 caracteres, una cifra pegada a la siguiente (`(%)76.4`) |
| `FUERA_VOCABULARIO` | la lista de arriba, que vive **en el script**: aquí se apunta, no se copia |
| `FUERA_SUJETO` | una apertura que no trae ninguna cifra ni ningún `código` del destinatario |
| `FUERA_ANALOGIA` | hablar de Terraform en un repositorio sin `.tf`: la analogía se validó contra el árbol real del destinatario, y una analogía **negada** no cuenta |
| `FUERA_LONGITUD` | primer párrafo de más de 70 palabras, o más de 200 en total |
| `FUERA_PROCEDENCIA` | una cifra que no sale del recibo que se pasa con `--recibo`; con cifras y sin recibo no hay verde: `RC 2 NO_MEDIDO` (siguiente apartado) |
| `FUERA_ATRIBUCION` | una cifra que sí sale del recibo pero está pegada al sintagma de **otra** fila: `RC 6` (siguiente apartado) |

```
python scripts/gate_salida_externa.py --archivo borrador.md --repo owner/nombre
```

`RC 0` publica · `RC 1` no publica y nombra la clase · `RC 2` `NO_MEDIDO` (no hubo árbol del
destinatario para validar la analogía, o hay cifras sin recibo que las sostenga; un `NO_MEDIDO`
no degrada a 0) · `RC 5` `FUERA_PROCEDENCIA` · `RC 6` `FUERA_ATRIBUCION`.

El banco guarda una regresión que no es inventada: `tests/test_gate_salida_externa.py` corre
sobre el **byte que se publicó** en `runatlantis/atlantis#260` el 28-Nov-2026, y lo exige en
verde. Si la forma correcta deja de pasar, el banco cae.

### El perfil: lo único que separa un hilo de un informe

El núcleo no sabe de Git. Lo que sabía de Git eran dos convenciones, y ahora viven en un
perfil —`--perfil github` por defecto, `--perfil informe`:

| qué | `github` | `informe` |
|---|---|---|
| identificador | la fecha ISO `2026-11-28` | además el periodo `2026-Q3`, `Q3-2026`, `FY2026` |
| sujeto de la apertura | un token entre acentos graves | una clave raíz del `--recibo` |

```
python scripts/gate_salida_externa.py --archivo informe.md --recibo datos.json --perfil informe
```

Cambiar de perfil **no toca una sola regla de medición**: el mapa cifra → locus, el sintagma
y la marca de unicidad son los mismos, y por eso un informe de ventas con su JSON pasa las
mismas siete clases que un comentario. `publicar_comentario.py` no acepta `--perfil`: su
perfil es `github` por construcción, porque publica en un hilo.

### Un borrador en verde todavía puede publicarse roto

La compuerta mide el borrador. Entre el borrador y el hilo hay un salto que ninguna clase
cubría, y el 28-Nov-2026 se abrió: `gh api -f body=@borrador.md` **no expande el `@`**. El
campo crudo tomó la ruta como valor y al hilo llegó `@/tmp/…md`, diecisiete caracteres, de un
texto que acababa de pasar las cinco clases. La compuerta no falló: midió el archivo correcto.
Lo que no existía era nadie mirando el **byte que quedó publicado**.

`scripts/publicar_comentario.py` pega la doble sonda al acto, para que no dependa de que
alguien se acuerde de repetirla:

1. mide el borrador y no publica si hay defecto;
2. construye el payload **en proceso** —el `body` es el texto, nunca una ruta—;
3. relee el byte del hilo y lo compara con el borrador línea por línea;
4. vuelve a pasar la compuerta sobre el byte vivo.

```
python scripts/publicar_comentario.py --repo owner/nombre --issue 395 --archivo m.md
python scripts/publicar_comentario.py --repo owner/nombre --comentario 7245419970 \
    --archivo m.md --aplicar
```

Sin `--aplicar` sólo hace el pre-vuelo. `RC 0` publicado y verificado · `RC 1` el borrador no
pasa la compuerta · `RC 2` `NO_MEDIDO` · `RC 3` el byte publicado no es el borrador
(`TRANSPORTE_DIVERGENTE`) · `RC 4` el byte vivo rompió una clase · `RC 20` argumentos o
borrador vacío, o un borrador que es una ruta. Un borrador con nombre de archivo muere **antes**
de tocar la red: ese es el defecto de hoy visto del otro lado.

`tests/test_publicar_comentario.py` fija el byte histórico —el `@/tmp/…md` de diecisiete
caracteres contra un borrador de 613— como caso de transporte, y exige que un borrador que
empieza por `@` se publique entero.

### La forma se mide; la procedencia también

Las clases anteriores miran cómo está escrito el borrador. Ninguna mira si la cifra es **de
este hilo**. El 28-Nov-2026 ese hueco se abrió con el mismo texto: el comentario de
`gh-stack#395` citaba `76,4 %` y `75,6 %` —medidas en la cola de *Atlantis*— dentro de un
mensaje sobre otro repositorio. La forma era impecable; el número era de otro sujeto.

`--recibo` acopla el recibo que sostiene el borrador y **recalcula** cada cifra desde los datos
crudos de ese recibo antes de tocar la red:

```
python scripts/publicar_comentario.py --repo owner/nombre --issue 395 --archivo m.md \
    --recibo evidencia/2026-11-28/gh-stack/recibo.json
```

Las reglas del cierre son cerradas y viven en `scripts/gate_salida_externa.py`: los escalares
del recibo; la longitud de una lista o de un diccionario, **nunca de una cadena**; cuántos
registros de una lista traen un campo dado, y cuántos lo traen con un valor exacto; cuántas
listas de un diccionario contienen cada elemento; y una parte sobre su suma, sólo dentro de un
mismo diccionario de enteros.

Con el recibo de `gh-stack` el cierre son **21** cifras y con el de `atlantis` **167**; los dos
textos publicados pasan con cero literales fuera. El comentario roto que motivó todo esto
devuelve `RC 5 FUERA_PROCEDENCIA` y nombra las cifras huérfanas. Sin `--recibo`, un borrador
con cifras no se publica: `RC 2 NO_MEDIDO`. La regla no es «el flag es obligatorio» —un
borrador sin cifras no tiene nada que sostener y pasa—, es que **una cifra sin sostén no está
en verde**.

### Del conjunto al mapa

Un conjunto dice *si* la cifra existe; no dice **de dónde sale**. Y la diferencia no es
cosmética: una cifra correcta pegada a la afirmación equivocada pasaba en verde. El cierre es
ahora un mapa `cifra → locus[]`, y cada locus nombra la regla que la produce:

| locus | qué afirma |
|---|---|
| `valor:particion.BLOQUEADO_POR_TRONCO` | un escalar del recibo, por su ruta |
| `len:prescripcion` | el tamaño de una lista o diccionario — **nunca** de una cadena |
| `cuenta:prescripcion[*].bloqueada=True` | cuántos registros traen ese campo con ese valor |
| `incluye:prescripcion[*].chocan~<archivo>` | cuántos registros incluyen ese elemento en la lista |
| `unico:prescripcion[*].chocan=<archivo>` | cuántos lo traen **como único** elemento |
| `porcentaje:particion.BLOQUEADO_POR_TRONCO` | esa parte sobre la suma de su reparto |
| `dentro:soportes.<ruta>` | cuántas listas de ese diccionario contienen el elemento |

El índice de una lista es anónimo: se publica `prescripcion[*]` con la cuenta de registros
(`×6`), porque doscientos `prescripcion[55].atras` no son doscientos locus, son uno con
doscientos registros. Con `--mapa` la compuerta emite el mapa entero en JSON —la evidencia
citable: cada cifra del texto con la ruta exacta del recibo que la sostiene— y lo ordena por
lo que responde la pregunta: primero la cifra derivada (un porcentaje, un «sólo ese archivo»),
al final el ruido de registro. Sin ese orden el tope de locus recortaba justo el locus bueno y
el mapa contestaba otra pregunta. El tope —ocho por cifra— tampoco se calla: la fila termina en
`…+N loci`, que es un dato, no una omisión.

Los rangos se validan por **sus dos extremos**: `95-100` con `95` en el recibo y `100` fuera
devuelve `RC 5` nombrando el extremo superior. Una fecha ISO (`2026-11-28`) no es un rango —
se consume entera antes de mirar guiones—, y una cifra que **cierra la oración** sí cuenta: el
punto final no es un decimal, y excluirlo dejaba invisible la cifra que más se escribe en un
borrador.

### La cifra y su sintagma

El mapa dice **de dónde sale** cada cifra; no dice **dónde está escrita**. Una cifra válida
pegada a la afirmación de otra fila seguía pasando en verde, y ése es el error que de verdad
llega a un hilo: el recibo tiene 33 y 9, y los dos existen; lo que puede estar mal es cuál va
con cuál. La compuerta mide ahora el enlace mínimo que se puede refutar: un **token que el
recibo usa como valor** —`=x`, `~x`, la clave de un `dentro:`— se pega a la cifra más cercana
de **su misma cláusula**, y si esa cifra no está entre las que el token sostiene, `RC 6
FUERA_ATRIBUCION` nombra la cifra, el token y el valor real. `sintagma` viaja en cada fila de
`--mapa`: la evidencia publica la frase, no sólo el número.

Tres decisiones —las tres por medición, no por gusto— sostienen que esto no sea un falso rojo:

- **la cláusula se corta en puntuación fuerte** (`. ; : — ( ) | \n`), y un punto sólo cierra
  frase cuando le sigue espacio o fin: si cortara en cualquier punto, `cmd/utils.go` se partiría
  en dos y el token quedaría en una cláusula con su cifra en la otra;
- **los campos del recibo no son tokens** (`ramas`, `total`, `seguros`, `chocan`): aceptarlos
  convertiría la compuerta en un diccionario y «3 batches total» sería un falso rojo con
  `total → {15, 50}`;
- **un denominador y un porcentaje no enlazan**: en «33 of 209 touch `archivo`» el 209 no es una
  cifra del archivo, y una razón nunca cuenta archivos.

Sobre el byte publicado el enlace no dispara ni una vez —`gh-stack#395` con 21 cifras y
`atlantis#260` con 167 siguen en `RC 0`—, y sobre el mismo texto con dos cuentas permutadas
entre predicados del mismo recibo devuelve `RC 6` nombrando las dos.

**La marca de unicidad** cierra el caso que el enlace a secas dejaba pasar: el 33 y el 9 de
`atlantis` están los dos respaldados y caen en la misma cláusula, así que intercambiarlos no
movía ninguna cifra fuera del recibo. Cuando la prosa dice «the only blocker» o «the sole
file», la cifra que la marca cuantifica tiene que estar sostenida por un locus `unico:` **del
mismo token**. No basta «esa cifra tiene algún `unico:`»: `unico:prescripcion[*].chocan=<archivo>`
afirma que *ese archivo* es el único elemento del campo, y la cifra que lo acompaña cuenta
cuántos registros lo tienen así; con la condición floja, el intercambio pasaría teniendo cada
cifra su respaldo por separado. La unicidad se lee del mapa **crudo**: un `unico:` recortado
por el tope `MAX_LOCI` sigue sosteniendo, porque el recorte es presentación.

Quedan tres límites, declarados y no silenciosos:

1. **una cifra en palabras es invisible** —«two PRs»—, y por eso la regla es escribir en
   dígitos toda cifra que vaya a publicarse;
2. **el enlace vive en la cláusula y exige dos cosas**: el token tiene que estar **citado**
   entre acentos graves (las constantes, en mayúsculas, se aceptan desnudas) y tiene que caer
   una cifra en esa misma cláusula. Dos consecuencias, dichas enteras: un nombre sin citar deja
   la cláusula neutra —un enlace que no se puede leer no se puede refutar—, y **cuando un mismo
   token sostiene varias cifras** que caen en la misma cláusula, el enlace no puede separarlas.
   Lo que sí se mide es a quién pertenece cada cifra: el tramo entre cifra y token no puede
   enumerar otro ítem —coma, punto y coma, «y»/«e»/«and»/«o»/«or»— y, entre los candidatos que
   quedan, gana el más cercano con desempate a la izquierda. Sin esas dos condiciones, en
   «12 unidades en `CEDIS_NORTE`, 9 en `CEDIS_SUR`» el 9 está a dos caracteres de la etiqueta
   anterior y una frase correcta se bloquea;
3. **la marca de unicidad tiene forma cerrada y se mide hacia atrás**: sólo se lee en su forma
   definida (`the only`, `the sole`, `'s only`), y sólo ata la cifra cuando el token está
   **nombrado antes** de ella en la misma cláusula. Medido, no supuesto: «that file is their
   sole blocker» y «the only blocker is `archivo`» pasan en `RC 0`, y el sustantivo que sigue a
   la marca se ignora si es una cifra en palabras («the only two»). Tres frases quedan fuera;
   el borde se escribe aquí para que la próxima versión no lo herede por accidente.

La compuerta congela lo que puede probar, y lo que no probó lo dice.

## Réplica: otra muestra, mismo veredicto

Elegir la muestra y publicar el resultado deja abierta la objeción de sesgo de selección.
Segunda pasada con un muestreo distinto —los diez PRs abiertos que tocaban `.py` en el momento
de medir—, mismos troncos, todas las parejas:

| repositorio | pares | limpio | textual | simbólico | discrepancias vs `git merge-tree` |
|---|---|---|---|---|---|
| `psf/requests` | 45 | 38 | 7 | 0 | **0/45** |
| `encode/httpx` | 45 | 45 | 0 | 0 | **0/45** |

El eje simbólico se recalculó por fuera del motor, sobre los símbolos que cada rama **añade**
(no los que hereda: `PreparedRequest.__init__` existe en las dos ramas porque existe en el
tronco, y no es una colisión): 0 choques, 0 discrepancias. Con eso el eje textual y el
simbólico tienen auditoría independiente sobre 90 parejas ajenas; el eje simbólico **no tuvo
ocasión de disparar** en ellas, y su testigo de fuego sigue siendo el corpus propio (20 → 1).

### Un conflicto de pareja puede tener al tronco por contraparte

Los 7 conflictos de `requests` tienen todos el mismo lado: `pr-7388`. No es una rama fresca:
su base está **57 commits atrás** (104 en `pr-7194`; **10/10** ramas de `requests` van
atrasadas, frente a **2/10** de `httpx`, con 4). Al fusionar `pr-7520` × `pr-7388` el
merge-base de la pareja es el tronco viejo, así que el lado de `pr-7520` arrastra los cambios
que el **tronco** hizo en `src/requests/models.py` desde entonces. El conflicto es real, pero
su contraparte no es el otro PR: es el tronco.

Medido, no inferido: `git rebase main` sobre `pr-7388` en un worktree desechable conflictúa en
**el mismo archivo**. Consecuencia operativa: **reordenar el plan no repara ese conflicto**
—todo orden pone a `pr-7388` junto al tronco— y el acto de reparación es uno solo: rebasar la
rama atrasada, no reasignar vértices.

Corolario que corrige el criterio ingenuo: «soporte textual disjunto ⇒ conmuta» es **falso**.
En esta muestra, 4 de las 7 parejas conflictivas tienen soporte disjunto *medido contra el
tronco* (`pr-7520` toca `utils.py`, `pr-7388` toca `models.py`) y aun así chocan. El soporte
de una rama no es propiedad de la rama: es propiedad del marco en que se mide, y el único
marco que decide es el merge-base de la pareja. Por eso la columna «con archivo común» de la
tabla anterior se calcula contra la base de cada pareja y no contra el tronco: contra el
tronco habría escondido exactamente estas cuatro.

```bash
# Muestra de la réplica: los diez PRs abiertos que tocaban .py, base = merge-base de la pareja
merge-lattice-governor --base main --sin-plan --json \
    --ref pr-7194 --ref pr-7213 --ref pr-7388 --ref pr-7413 --ref pr-7415 \
    --ref pr-7446 --ref pr-7471 --ref pr-7506 --ref pr-7513 --ref pr-7520
```

## La muestra sembrada (28-Nov-2026): la anterior no era la que decía

La corrida del 27-Nov publicó 2 340 parejas de tres colas ajenas (`tiangolo/typer`,
`encode/httpx`, `psf/black`) declarando sus cifras **cota superior por edad**, porque creía
haber tomado las 40 PRs abiertas más antiguas. No lo eran: era la **primera página** de
`gh pr list --limit 40`, ordenada por actividad, que en `typer` deja fuera las 6 PRs abiertas
de número más bajo. La corrección vive en
[`evidencia/2026-11-27/`](evidencia/2026-11-27/README.md), en la cabecera.

Se rehizo con procedencia reproducible: población completa (`gh pr list --limit 1000` → **46 ·
104 · 74** abiertas) y **muestra aleatoria uniforme** `--muestra 40 --semilla 20261128` sobre
la población ordenada numéricamente, con los 40 números elegidos publicados. 780 parejas por
sujeto, base = merge-base de la pareja:

| cola | `k = 1` (una ruta común) | `k ≥ 2` | salto |
|---|---|---|---|
| `tiangolo/typer` | 0,2934 [0,2460·0,3457] | 0,5353 [0,4822·0,5876] | **+24,2** |
| `encode/httpx` | 0,2905 [0,2368·0,3507] | 0,8235 [0,7654·0,8697] | **+53,0** |
| `psf/black` | 0,0748 [0,0465·0,1180] | 0,7636 [0,7243·0,7989] | **+68,9** |

Lo que sobrevive: la **dirección** en 3/3 colas y el salto ≥ +15 puntos en 3/3, predichos a
las 08:24 CST antes de medir. Lo que se **refuta**: la cota no era cota — la muestra uniforme
rompe *más* que la página de actividad (`httpx` 0,7817 → 0,8235; `black` 0,7126 → 0,7636), y
las magnitudes salieron por encima de las predichas en los tres sujetos. `k = 0` sigue en
**0 roturas sobre 529 parejas** (`black`: de `n = 3` a `n = 71`), pero ese cero es el atajo
por soporte disjunto, no un hallazgo.

Recibos, muestra elegida y agregación sin `git`:
[`evidencia/2026-11-28/`](evidencia/2026-11-28/README.md).

## Conformidad medida

El predicado de colisión de este paquete se mide contra
[`composicion-core`](https://github.com/alexisromtz-lab/composicion-core), que publica el
corpus de conformidad como datos y puntúa a cada herramienta contra él:

```bash
composicion-core --sonda governor --ruta .
```

Marcador del 26-Nov-2026, corpus de 14 casos y cuatro canales: **11 rojo · 9 aviso · 9
no_medido · 9 identico · 0 discrepancias · 1 no comparable**. `composicion-core` no es una dependencia —estos paquetes siguen sin
dependencias de terceros— sino un juez externo: si los dos divergen, el que se equivoca se
ve.

El único caso no comparable es `aviso-global`: este paquete **no tiene canal de avisos**, así
que el juez no puede puntuar un aviso donde no hay dónde emitirlo. Es una frontera de
contrato declarada, no una discrepancia escondida; los otros tres huecos (rama sola,
`NO_MEDIDO`, duplicado interno) se cerraron en 0.1.2 y el juez los puntúa.

La **arquitectura del propio paquete** la certifica su herramienta hermana en CI, en un job
aparte para que un escáner caído no se confunda con un test rojo:

```yaml
- run: uvx --from platino-scan==1.5.3 platino-scan .
```

Medido el 28-Nov-2026: `ARQUITECTURA SANA`, RC 0 — 24 archivos de producto, 16 de pruebas,
cero barriles.

Y una corrección honesta sobre el umbral: **ninguna de las tres puertas declaradas lo supera**.
Medido con `platino-scan-v1.2.0 --puerta` el 28-Nov-2026: `__main__.py` 25,6 % (10 de 40
módulos), `cli.py` 23,1 % (9) y `__init__.py` 0 %. El universo son los 40 `.py` versionados que
el escáner publica en `n_modulos` —paquete, `scripts/`, `evidencia/` y `tests/`—, así que la
fracción es una **cota inferior** del papel de cada puerta, no su papel.

Se puede ver el efecto sin tocar el paquete: un nodo sin aristas mueve el denominador, no el
grafo. Los cinco scripts de `scripts/` llevaron la puerta de `9/17` a `9/22` —de 52,9 % a
40,9 %— sin añadir una sola arista, y los módulos alcanzables siguen siendo 9 y 8. Excluir esos
dos árboles devolvería la cifra alta y borraría trece nodos del grafo, así
que no se excluyen: se publican. El pedido de poder declarar el universo de importación está
abierto en `platino-scan`.

## La guarda de publicación, sobre un portafolio

`scripts/verificar_etiqueta.py` no sólo custodia el tag que este repositorio está publicando: el
mismo clasificador censa etiquetas y releases en cuatro alcances, y se ofrece como acción
reutilizable de tres líneas.

| alcance | qué mide |
|---|---|
| `--censo` | el árbol local: el tipo de objeto de cada ref bajo `refs/tags/` |
| `--slug dueño/repo` | un repositorio por API: tipo **y** paridad release ↔ `tag^{commit}` |
| `--owner dueño` | todos los repositorios públicos propios del dueño, por API |
| `--pypi proyecto` | la rueda publicada en PyPI: la atestación PEP 740 ↔ `<tag>^{commit}` |

El invariante es el de la publicación: una versión exacta (`v1.2.3`) se publica **anotada**,
porque sólo el objeto `tag` guarda la fecha y el autor del corte; un puntero flotante (`v0`,
`v`, `latest`) se publica **ligero**, porque una referencia que se mueve no puede llevar fecha
propia. Y un release publicado tiene que apuntar al commit que su etiqueta resuelve: si
`target_commitish` fija otro sha, instalar por etiqueta y descargar por release dan dos commits.

```console
RC 0  · cada etiqueta cumple su tipo y cada release publicado apunta a su commit
RC 1  · al menos una ref o un release incumple; el defecto viaja con su motivo
RC 2  · algo no se pudo medir (sin árbol git, sin gh, sin token): NO_MEDIDO, jamás verde
RC 20 · se declararon dos alcances a la vez, o el argumento no cuadra
```

### La frontera PyPI, medida sin clonar y sin token

`--pypi` encadena cuatro lectores públicos: `/pypi/<p>/json` da los archivos publicados, el
índice Simple (PEP 691) dice **qué archivos** traen atestación de publicación (PEP 740),
`/integrity/…/provenance` la abre, y `git ls-remote` da el commit de la etiqueta. La pregunta
que contesta es la que ningún verificador del mercado cruza: el commit atestado, ¿es el que
resuelve `<tag>^{commit}`?

La atestación es **por archivo**, así que el cero de un proyecto se mide sobre su conjunto. Una
sonda de una sola rueda habría publicado el cero del proyecto con la evidencia de un archivo
—medido: `vllm` 0 de 2 ruedas, `safetensors` 0 de 16, `uv` 0 de 18— y, al revés, habría
declarado ausencia donde una rueda de plataforma sí trae atestación. El veredicto viaja con su
cobertura.

El sobre trae además el `sha256` del archivo que firma, así que el sexto eslabón se cierra dentro
del mismo payload: si ese digest no es el del archivo que sirve PyPI, la respuesta es
`ATESTACION_DE_OTRO_ARCHIVO` y no `NO_MEDIDO`. Una atestación de otro archivo es un hecho medido y
grave —la cadena se rompe en el eslabón que la sostiene— y confundirla con una ignorancia de red
habría dejado en RC 2 un defecto que el instrumento sí vio.

| clase | qué mide | RC |
|---|---|---|
| `ATESTADO_COINCIDE` | el commit atestado es el que resuelve la etiqueta | 0 |
| `COINCIDE_POR_TAG` | el workflow corrió sobre una rama, pero el commit atestado es el de una etiqueta | 0 |
| `SIN_ATESTACION` | 404 medido: el proyecto no publica atestación | 0 · 1 con `--estricto` |
| `REF_DE_RAMA` | la rueda no se puede fijar a ninguna etiqueta | 0 · 1 con `--estricto` |
| `FUENTE_DISIDENTE` | la atestación se firmó en un repositorio y la ficha de PyPI declara otro | 0 · 1 con `--estricto` |
| `DERIVA_ATESTACION` | el commit atestado no es el de la etiqueta | 1 |
| `ATESTACION_DE_OTRO_ARCHIVO` | el sobre firma un `sha256` que no es el del archivo servido | 1 |
| `REF_NO_RESUELVE` | la etiqueta que la atestación nombra no existe | 1 |
| `NO_MEDIDO` | red, cuota o 5xx: ignorancia declarada, nunca verde | 2 |

Sin atestación no hay certificado que diga cuál es el repositorio, y ahí el lector resuelve por
heurístico de nombres. Por eso se calibra contra la atestación, que es la verdad de referencia:
**31 de 32 (96,9 %)** de acuerdo, medido el 28-Nov-2026 sobre los proyectos del top-50 que atestan.
El parche que llevó de 30 a 31 descarta las rutas **reservadas** de github.com —`Funding` apunta a
`github.com/sponsors/<persona>`, que un lector de URLs lee como `owner/repo`— y da prioridad a la
clave que **nombra la fuente** (`Repository`, `Source`, `Code`, `Homepage`) sobre las demás, porque
una ficha puede llevar `Funding` antes que `GitHub`. La disidencia que queda, `numpy`, no es un
defecto del lector: la rueda se construye en `numpy/numpy-release` y la ficha declara `numpy/numpy`;
son dos sujetos y el quinto se cose en el primero, que es lo que `FUENTE_DISIDENTE` publica.
Refinar el lector no movió ni un veredicto de las demás clases: las sumas del censo siguen siendo
las mismas cincuenta.

`--asset` añade un quinto eslabón: el archivo adjunto al GitHub Release contra el archivo que
sirve PyPI. El **nombre** decide el juicio, no la existencia: dos empaquetados del mismo commit no
comparten el sha256 del contenedor, así que `CONTENEDOR_DIFIERE` —bytes distintos bajo el mismo
nombre— reprueba siempre, porque uno de los dos no es el artefacto construido. Pero la ausencia se
mide sobre la **huella**: un archivo renombrado con el sha256 intacto es el mismo artefacto
(`ASSET_POR_HUELLA`), y leerlo como «no hay nada que cotejar» sería declarar ausente lo que se
miró. Un ∅ genérico tampoco sirve para saber quién paga el hueco: `RELEASE_SIN_BINARIOS` es un
release que existe y no adjunta nada —el paquete se publicó por OIDC directo a PyPI—, `SIN_ASSET`
un release que adjunta archivos que no son los de PyPI, y `SIN_RELEASE` un repositorio que no
publicó el release de esa versión. Medido el 28-Nov-2026 sobre los cincuenta paquetes más
descargados de PyPI: `ASSET_COINCIDE` 10 (338 archivos con el sha256 idéntico), `ASSET_SIN_HUELLA`
1 (`jinja2` no publica digest), `RELEASE_SIN_BINARIOS` 24, `SIN_ASSET` 1 (`pillow`, sólo un
`.json`), `SIN_RELEASE` 13, `SIN_REPO` 1 (`protobuf`) y **cero** `CONTENEDOR_DIFIERE` y cero
`ASSET_POR_HUELLA`: en el ecosistema top, quien adjunta el binario adjunta el mismo, y quien no lo
adjunta lo publica por otra vía. Los diez paquetes de IA/ML, medidos aparte el mismo día, dan tres
atestados y el quinto con sujeto en tres —`vllm` 3 archivos, `langchain` 2, `llama-index` 1, este
último el `sdist`— con los seis sha256 iguales.

Como compuerta de otro repositorio, en tres líneas:

```yaml
jobs:
  etiquetas:
    uses: alexisromtz-lab/merge-lattice-governor/.github/workflows/verificar-etiquetas.yml@v0.10.9
```

Ese `@v0.10.9` es el pin inmutable. El canal flotante es `@v0` —y su alias heredado `@v`—: dos
etiquetas **ligeras** que apuntan al commit de la última versión publicada, sin fecha propia,
porque una referencia que se mueve no puede llevar fecha. Moverlas no publica nada: `publicar.yml`
sólo dispara con una versión exacta (`tags: ["v[0-9]+.[0-9]+.[0-9]+"]`), y con `v*` los alias
morían en la guarda por nombre (medido el 28-Nov-2026: dos rojos por mover un alias).

El acto de moverlas está instrumentado, porque la forma que parece natural lo rompe:
`git tag -f v0 v0.10.9` apunta al **objeto** `tag` de la versión y deja el canal como flotante
anotado —el censo lo reprueba y el `ci` de la etiqueta recién publicada cae: medido el
29-Nov-2026, tres rojos al mover los alias de `v0.10.9`, con la versión ya afuera—. Se usa:

```console
$ bash scripts/mover_alias.sh v0.10.9              # mueve en local y publica lo medido
ALIAS · v0 -> 9cc700f · commit
ALIAS · v -> 9cc700f · commit
SIN EMPUJAR · repetir con --empujar para mover el canal remoto
$ bash scripts/mover_alias.sh v0.10.9 --empujar    # el remoto, en un acto declarado
```

El script mide el tipo antes de escribir: exige que la versión exacta esté **anotada** y que cada
alias quede como `commit`; si no, sale con RC 1 sin tocar el canal.

El default mide **los objetos publicados** del repositorio que lo llama, por API (`alcance: slug`,
y `sujeto` vacío significa `github.repository`), y se hereda una sola vez por corrida. La razón
está medida: un workspace de `actions/checkout` no contiene el objeto publicado —el checkout
repone `refs/tags/<t>` como etiqueta **ligera** sobre el commit resuelto, así que el 28-Nov-2026
la `v0.10.2` anotada del remoto aparecía como `commit` en el runner y la guarda mordía una
reconstrucción del observador—. `with: {alcance: arbol}` sigue disponible para un clon real: pide
`fetch-depth: 0` **y** `fetch-tags: true` —con `fetch-depth: 0` a secas, `actions/checkout` pide
las ramas con `--no-tags` y el censo leería un árbol sin etiquetas: un cero del índice, no del
objeto— y además trae los objetos de etiqueta con `+refs/tags/*:refs/tags/*` antes de medir. Con
`with: {alcance: owner, sujeto: <dueño>}` audita el portafolio público entero en vez de un solo
repositorio. En este árbol, `publicar.yml` trae el objeto de la etiqueta con un `git fetch
--force` antes de juzgarlo y `ci.yml` censa por API con `--slug`: ninguno de los dos mide el
árbol del runner. El prefijo se compara **por segmento**: una
ref en `refs/tags-retirados/` no es una etiqueta viva, aunque el endpoint de GitHub la devuelva
como si lo fuera —así apareció en el censo del 28-Nov-2026—, y un release en borrador no
promete nada mientras no se publique.

Medido el 28-Nov-2026 antes de este corte: 40 repositorios propios, 24 con etiquetas, **70
releases publicados y 0 con deriva** release ↔ tag; 28 refs con el tipo incumplido en 11
repositorios, cinco de ellas en este árbol (`v0.2.2`, `v0.4.1`, `v0.5.0`, `v0.5.1`, `v0.5.2`),
re-anotadas con la fecha del commit original y el `^{commit}` intacto —nadie pineado se mueve—.

## La nota técnica — la ley, medida y con DOI

La ley de este paquete (clases de rename ⇒ cota de conflictos de rebase) está publicada como
nota técnica en inglés, con las dos poblaciones del censo declaradas, el instrumento
(`git rebase --rebase-merges`) que sin el flag fabricaba conflictos, y la ley del diff neto
contra el replay que acota lo que la cota no puede ver:

**[Algebraic Merge Queues: bounding Git rebase conflicts without reading blobs](docs/nota-tecnica-en.md)**
· DOI de todas las versiones [`10.5281/zenodo.24548463`](https://doi.org/10.5281/zenodo.24548463)
(estable entre depósitos)
· DOI de esta versión, `1.3` [`10.5281/zenodo.24571247`](https://doi.org/10.5281/zenodo.24571247)
· `1.2` [`10.5281/zenodo.24570948`](https://doi.org/10.5281/zenodo.24570948)
· `1.1` [`10.5281/zenodo.24564357`](https://doi.org/10.5281/zenodo.24564357)
· `1.0` [`10.5281/zenodo.24548464`](https://doi.org/10.5281/zenodo.24548464)
· CC-BY-4.0, depositada con la evidencia en JSON que cita.

## Licencia

MIT. Ver [LICENSE](LICENSE).

## La familia

Tres paquetes con cero dependencias, probados en 3.11, 3.12 y 3.13:

| paquete | qué contesta |
|---|---|
| [composicion-core](https://github.com/alexisromtz-lab/composicion-core) | ¿dos ramas declaran el mismo test? predicado + corpus + juez de paridad |
| [py-test-shadow-guard](https://github.com/alexisromtz-lab/py-test-shadow-guard) | el test que el merge borra en silencio, en tu CI |
| [merge-lattice-governor](https://github.com/alexisromtz-lab/merge-lattice-governor) | en qué orden aterrizar N ramas sin romper el trinquete |
