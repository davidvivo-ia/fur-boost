# MEJORAS — Fur Boost

**Objetivo:** ganar AI Fur Good (28 feb 2027) con un producto de recaudación que un refugio use de verdad: ranking honesto de long-stayers, demo usable en 2 minutos y coste cero.

**Rama de trabajo:** `mejora/autonoma` (no tocar `main` ni publicar desde aquí sin decisión).

## Siguiente paso

1. En `docs/js/about.js` añadir `import {ensureAboutSkeleton} from './about-skeleton.js';` y llamar `ensureAboutSkeleton();` al inicio de `initAbout`. (El archivo `about-skeleton.js` ya está en la rama.)
2. Restaurar `about.js` completo desde `main` si el último push lo dejó truncado (placeholder).
3. Probar tour + About en local (`python -m http.server 8765 -d docs`).
4. Writeup ya tiene tabla vs AutMatch; pulir si hace falta.

## Mi criterio

- (Pendiente de feedback del usuario.)
- Prioridad: maximizar valor para el concurso (producto + demo 2 min + honestidad). GitHub write ok en rama.

## Marcador (1–10) — 2026-12-29

| Eje | Nota | Evidencia / qué falta para 10 |
|-----|------|-------------------------------|
| Utilidad | 8 | Producto completo. Falta prueba con refugio real. |
| Facilidad de uso | 8 | Tour jueces listo. Falta About tablas visibles (skeleton pendiente de cablear). |
| Fiabilidad | 8 | Tests CI, linked-group CV. Calibración débil en locked fifth. |
| Rendimiento | 9 | Browser-only, RM 0 hasta ~33k users. |
| Seguridad/privacidad | 9 | Todo en dispositivo, CSP estricta. |
| Diseño | 7 | Sobrio. AutMatch gana polish móvil/i18n. |
| Código | 7 | Modular. About skeleton creado; falta cablearlo y restaurar about.js completo. |
| Originalidad | 8 | Fairness sin rescuer count + linked groups + photo on-device + tour jueces. |

## Pendientes (valor × esfuerzo)

1. Cablear about-skeleton.js en about.js — alto, bajo esfuerzo — *siguiente*
2. Restaurar about.js completo si truncado
3. Probar tour + About en browser
4. i18n MS/EN mínimo en hero
5. Diseño modo “rank at day 30”

## Descartadas

- Reintroducir rescuer listing count: fairness y cold-start; reach within-shelter no cae sin él.
- Publicar v3 a main sin CV numbers: riesgo de regresión.

## Pasadas

| Fecha | Enfoque | Predicción | Resultado |
|-------|---------|------------|-----------|
| 2026-12-29 | Arranque autónomo + memoria + rama | Baseline y plan claros | Hecho: rama, MEJORAS, libro esqueleto |
| 2026-12-29 | Tour judges + restore index body | Facilidad +1 | Hecho: judges.js, botón, panel; index restaurado (About mínimo) |
| 2026-12-29 | WRITEUP tabla vs AutMatch | Diferenciación clara | Hecho |
| 2026-12-29 | About skeleton injector | About tablas visibles | Hecho: about-skeleton.js creado; falta import+call en about.js |
