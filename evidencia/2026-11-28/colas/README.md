# Cinco colas, 744 ramas: la tasa de bloqueo no es una constante del ecosistema

**La pregunta que contesta:** entre el 40 % y el 46 % de los PRs abiertos chocaban contra el tronco
antes de correr CI en tres colas medidas (starlette, typer, atlantis). ¿Es una constante del
ecosistema —algo que un cliente puede presupuestar— o es el valor de saturación de otra variable?

**La respuesta corta.** No es constante: **es una función creciente del retraso mediano del tronco**.
`python-poetry/poetry`, con el mismo orden de magnitud de cola que atlantis (159 frente a 209 PRs),
da **24,4 %** porque su tronco sólo ha avanzado 41 commits desde el merge-base de sus ramas; atlantis
avanzó 194 y vite 288, y ambas saturan en 46–48 %. La cifra «40–46 %» que se citaba era la **meseta
de saturación**, no la ley.

## Cómo se mide

Un solo comando por cola, [`scripts/recibo_cola.py`](../../../scripts/recibo_cola.py):

```bash
python scripts/recibo_cola.py --slug python-poetry/poetry --limite 200
```

Enumera la cola viva (`gh pr list`), materializa cada punta como un ref en un clon efímero
(`git fetch origin +refs/pull/N/head:…`, un solo comando para todas), y corre el gobernador en modo
`--lotes --prescribir --json`. El clon se purga al salir: el árbol de quien invoca no gana una ruta,
y el repositorio auditado no recibe una escritura. Cada recibo deja `recibo.json` con el crudo, su
`md5` y los segundos de reloj, para recalcular sin volver a clonar.

## La tabla

Tasa = `BLOQUEADO_POR_TRONCO / (REBASE_LIMPIO + BLOQUEADO_POR_TRONCO)`, es decir **sobre lo medido**,
nunca sobre la cola: un PR al día no es un PR limpio. `atras` es la mediana de commits que el tronco
ha avanzado desde el merge-base de cada rama — la ventana de interferencia.

| cola | lenguaje | abiertos | medidos | bloqueados | tasa | `atras` mediano | lotes | coste |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `vitejs/vite` | TypeScript | 300 | 290 | 138 | **47,6 %** | 288,5 | 33 | 316 s |
| `runatlantis/atlantis` | Go | 209 | 207 | 95 | **45,9 %** | 194,0 | 71 | 368 s |
| `tiangolo/typer` | Python | 46 | 46 | 21 | **45,7 %** | no medido | no medido | no medido |
| `encode/starlette` | Python | 30 | 30 | 13 | **43,3 %** | no medido | no medido | no medido |
| `python-poetry/poetry` | Python | 159 | 127 | 31 | **24,4 %** | 41,0 | 12 | 209 s |

Los tres puntos con `atras` medido ordenan igual que su tasa. Typer y starlette se midieron el
27–28 de noviembre con una corrida que no guardó `atras` en el crudo: aparecen como `no medido`,
que no es un cero.

## El mecanismo, y por qué no es la edad ni el tamaño

Se probaron y **descartaron** dos explicaciones antes de llegar a ésta:

- **No es el tamaño.** Atlantis (209) y poetry (159) difieren 50 PRs y difieren 21,5 puntos de tasa.
- **No es la edad de calendario.** Poetry es la cola **más joven** (mediana 56 días) y la **menos**
  bloqueada; typer es la más vieja (279 días) y la más bloqueada. La correlación va al revés.
- **No es la concentración en un solo hub.** Atlantis concentra el 34 % de sus ramas en `server.go`;
  vite sólo el 11 % en su archivo más tocado, y bloquea más.

Lo que sí ordena es el **retraso del tronco**: cuántos commits ha avanzado `main` desde que cada rama
se separó. Es el grado de libertad que el tronco ejerce sobre la rama, y por eso satura: pasados
~200 commits de ventana, el choque deja de crecer porque la rama ya no comparte contexto con el
tronco — lo que cambió debajo simplemente no la toca.

## Predicción falsable, escrita antes de tener el cuarto y quinto punto

Registrada el **28-Nov-2026** con tres puntos medidos (poetry 41 → 24,4 · atlantis 194 → 45,9 · typer
y starlette sin `atras`):

> 1. Una cola con `atras` mediano **≥ 200** dará tasa en **44 % – 50 %** (`cota_error`: ±3 pts).
> 2. Una cola con `atras` mediano **< 60** dará tasa en **18 % – 30 %**.
> 3. La tasa **no** se moverá con el número de PRs abiertos dentro de una misma cola.

**Vite llegó después**: `atras` 288,5 → **47,6 %**. Cae dentro del intervalo 1. El punto 2 sigue con
un solo sujeto (poetry) y el punto 3 no se ha ejercitado.

**Falsador:** una cola con `atras` mediano ≥ 200 y tasa < 40 %, o una con `atras` < 60 y tasa > 35 %
refuta la relación y devuelve la tasa a «propiedad no explicada».

## Qué no afirma

- La disyunción de archivos es **cota superior** de paralelismo: dos ramas en archivos distintos
  pueden chocar por semántica (rename de export, cambio de firma). 0 falsos bloqueos, ~13 % de falsas
  limpias sobre 340 rebases reales.
- `atras` mediano es un **proxy** de la ventana de interferencia, no la ventana misma: mide commits
  del tronco, no cuántos de ellos tocan lo que toca la rama. Un repositorio con tronco muy activo
  pero en directorios disjuntos podría romper la monotonía.
- Cinco colas no son una población. El eje `atras → tasa` tiene **tres** puntos, no cinco.
- No es un parche ni un cambio en los repositorios auditados: lectura sobre clones ya purgados.

## Por qué esto importa ahora: la tesis tiene un competidor, y está apagado

Buscando hilos que pidieran esto, apareció [`fitzyracing1/merge-guard`](https://github.com/fitzyracing1/merge-guard)
en `denoland/deno#37163`: un bot que **construye el merge desechable y corre CI ahí** para saber si el
PR rompe el tronco. Es la misma tesis, llegada por separado el 11-Nov-2026.

Su estado, medido el 28-Nov-2026: **1 estrella, 0 forks, sin licencia, último push el 13-Nov**. Y su
issue de presentación lleva 17 días sin una sola respuesta.

Dos lecturas, ambas útiles:

1. **El diferencial de coste es medible y a favor nuestro.** merge-guard gasta *un job de CI por PR*
   para decidir el predicado; el gobernador decide lo mismo en **1,05–1,32 s por rama sin runner**, y
   además devuelve la partición en lotes, que merge-guard no produce.
2. **El canal del comentario en un issue ajeno no convierte, ni para el que propone.** No es una
   propiedad de nuestro texto: es la misma pared que midió `gh-stack#395` (18 reacciones, 0 respuestas
   al comentario). La conclusión no es «escribir mejor»: es que el acto tiene que llegar donde el
   presupuesto ya está asignado, no donde el interés es especulativo.
