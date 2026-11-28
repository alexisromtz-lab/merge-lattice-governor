# Cola de `python-poetry/poetry`

Medido con `merge-lattice-governor 0.10.3` el 2026-11-28 sobre el tronco `main@3cc663a7`.

- **159 PRs abiertos** (9 en borrador) · antigüedad mediana 56.2 días · p90 390.0 · máxima 1642.0
- **31 de 127 (24.4%)** chocan contra el tronco **antes** de consumir un segundo de CI
- **96** rebasan limpias · 0 no medibles · 32 al día
- **12 lotes** de CI sin choque posible (cota inferior 12, mínimo probado: True) frente a 159 corridas seriales
- Coste de la medición: **209.45 s** (1.317 s/rama), cero runners

## Archivos cuello de botella

| ruta | ramas que chocan ahí |
|---|---:|
| `poetry.lock` | 4 |
| `src/poetry/config/config.py` | 3 |
| `src/poetry/utils/helpers.py` | 3 |
| `pyproject.toml` | 2 |
| `src/poetry/plugins/plugin_manager.py` | 2 |
| `src/poetry/repositories/http_repository.py` | 2 |
| `src/poetry/utils/authenticator.py` | 2 |
| `tests/console/commands/test_init.py` | 2 |
| `CHANGELOG.md` | 1 |
| `docs/cli.md` | 1 |

## Qué no afirma

- La disyunción de archivos es **cota superior** de paralelismo: dos ramas en archivos distintos pueden chocar igual por semántica (rename de export, cambio de firma).
- `BLOQUEADO_POR_TRONCO` tiene **0 falsos bloqueos** sobre 340 rebases reales; la dirección permisiva conserva ~13 % de falsas limpias en ramas con merges internos.
- No es un parche ni un cambio en el repositorio auditado: es lectura sobre un clon efímero ya purgado.

Procedencia: `md5 69e2cb8ae98be0f044298bbd2ac56699` · 70146 B de crudo en `recibo.json`.
