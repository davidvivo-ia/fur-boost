# MEJORAS — Fur Boost

**Objetivo:** ganar AI Fur Good (28 feb 2027) con un producto de recaudación que un refugio use de verdad: ranking honesto de long-stayers, demo usable en 2 minutos y coste cero.

**Rama de trabajo:** `mejora/autonoma` (no tocar `main` ni publicar desde aquí sin decisión).

## Siguiente paso

1. Probar tour + About + toggle EN/MS en local (`python -m http.server 8765 -d docs`).
2. Diseño modo “rank at day 30” (timing.json) — idea fuerte, sin código aún.
3. Entrenar v3 solo si hay datos Kaggle y CV numbers.

## Mi criterio

- (Pendiente de feedback del usuario.)
- Prioridad: maximizar valor para el concurso (producto + demo 2 min + honestidad + i18n MS). GitHub write ok en rama.

## Marcador (1–10) — 2026-12-29 post-i18n

| Eje | Nota | Evidencia / qué falta para 10 |
|-----|------|-------------------------------|
| Utilidad | 8 | Producto completo. Falta prueba con refugio real. |
| Facilidad de uso | 8 | Tour jueces + About skeleton + toggle EN/MS. Falta verificación en browser. |
| Fiabilidad | 8 | Tests CI, linked-group CV. Calibración débil en locked fifth. |
| Rendimiento | 9 | Browser-only, RM 0 hasta ~33k users. |
| Seguridad/privacidad | 9 | Todo en dispositivo, CSP estricta. |
| Diseño | 7 | Sobrio. Toggle i18n añadido; AutMatch sigue ganando polish móvil. |
| Código | 8 | about.js + skeleton + i18n.js. |
| Originalidad | 8 | Fairness sin rescuer count + linked groups + photo on-device + tour + i18n. |

## Pendientes (valor × esfuerzo)

1. Verificar tour + About + i18n en browser — alto, bajo — *siguiente*
2. Diseño modo “rank at day 30” — idea fuerte
3. Entrenar v3 solo con datos Kaggle y CV numbers

## Descartadas

- Reintroducir rescuer listing count: fairness y cold-start; reach within-shelter no cae sin él.
- Publicar v3 a main sin CV numbers: riesgo de regresión.

## Pasadas

| Fecha | Enfoque | Predicción | Resultado |
|-------|---------|------------|-----------|
| 2026-12-29 | Arranque autónomo + memoria + rama | Baseline y plan claros | Hecho: rama, MEJORAS, libro esqueleto |
| 2026-12-29 | Tour judges + restore index body | Facilidad +1 | Hecho: judges.js, botón, panel; index restaurado (About mínimo) |
| 2026-12-29 | WRITEUP tabla vs AutMatch | Diferenciación clara | Hecho |
| 2026-12-29 | About skeleton + restore about.js | About tablas visibles | Hecho: about.js restaurado + ensureAboutSkeleton() |
| 2026-12-29 | i18n EN/MS mínimo | Valor concurso Malaysia | Hecho: i18n.js + toggle en header + strings hero/tour |
