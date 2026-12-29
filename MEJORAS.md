# MEJORAS — Fur Boost

**Objetivo:** ganar AI Fur Good (28 feb 2027) con un producto de recaudación que un refugio use de verdad: ranking honesto de long-stayers, demo usable en 2 minutos y coste cero.

**Rama de trabajo:** `mejora/autonoma` (no tocar `main` ni publicar desde aquí sin decisión).

## Siguiente paso

1. Probar tour + About en local (`python -m http.server 8765 -d docs`) y confirmar que las tablas de About se rellenan.
2. i18n mínimo EN/MS en hero y tour (bajo esfuerzo, alto valor concurso en Malaysia).
3. Pulir writeup si hace falta con la tabla vs AutMatch ya añadida.

## Mi criterio

- (Pendiente de feedback del usuario.)
- Prioridad: maximizar valor para el concurso (producto + demo 2 min + honestidad). GitHub write ok en rama.

## Marcador (1–10) — 2026-12-29 post-fix

| Eje | Nota | Evidencia / qué falta para 10 |
|-----|------|-------------------------------|
| Utilidad | 8 | Producto completo. Falta prueba con refugio real. |
| Facilidad de uso | 8 | Tour jueces listo + About skeleton cableado. Falta verificación en browser. |
| Fiabilidad | 8 | Tests CI, linked-group CV. Calibración débil en locked fifth. |
| Rendimiento | 9 | Browser-only, RM 0 hasta ~33k users. |
| Seguridad/privacidad | 9 | Todo en dispositivo, CSP estricta. |
| Diseño | 7 | Sobrio. AutMatch gana polish móvil/i18n. |
| Código | 8 | about.js restaurado + skeleton inyectado. |
| Originalidad | 8 | Fairness sin rescuer count + linked groups + photo on-device + tour jueces. |

## Pendientes (valor × esfuerzo)

1. Verificar tour + About en browser — alto, bajo — *siguiente*
2. i18n EN/MS mínimo en hero y tour — alto valor concurso, medio
3. Diseño modo “rank at day 30” — idea fuerte
4. Entrenar v3 solo con datos Kaggle y CV numbers

## Descartadas

- Reintroducir rescuer listing count: fairness y cold-start; reach within-shelter no cae sin él.
- Publicar v3 a main sin CV numbers: riesgo de regresión.

## Pasadas

| Fecha | Enfoque | Predicción | Resultado |
|-------|---------|------------|-----------|
| 2026-12-29 | Arranque autónomo + memoria + rama | Baseline y plan claros | Hecho: rama, MEJORAS, libro esqueleto |
| 2026-12-29 | Tour judges + restore index body | Facilidad +1 | Hecho: judges.js, botón, panel; index restaurado (About mínimo) |
| 2026-12-29 | WRITEUP tabla vs AutMatch | Diferenciación clara | Hecho |
| 2026-12-29 | About skeleton + restore about.js | About tablas visibles | Hecho: about.js restaurado de main + ensureAboutSkeleton() cableado |
