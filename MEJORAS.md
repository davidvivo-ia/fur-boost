# MEJORAS — Fur Boost

**Objetivo:** ganar AI Fur Good (28 feb 2027) con un producto de recaudación que un refugio use de verdad: ranking honesto de long-stayers, demo usable en 2 minutos y coste cero.

**Rama de trabajo:** `mejora/autonoma` (no tocar `main` ni publicar desde aquí sin decisión).

## Siguiente paso

1. Writeup: tabla vs AutMatch criterio a criterio (fairness sin rescuer count, within-shelter reach, tour jueces, coste 0).
2. Verificar que about.js rellena `#about-body` (About en index restaurado simplificado).
3. Evaluar v3 (species-split + char n-grams) solo si hay datos Kaggle y CV numbers; no ship sin ellos.
4. Probar tour en browser (serve docs + click Tour for judges).

## Mi criterio

- (Pendiente de feedback del usuario.)
- Prioridad implícita hasta ahora: maximizar modelo y ganar el concurso; GitHub write ok en rama.

## Marcador (1–10) — 2026-12-29 post-tour

| Eje | Nota | Evidencia / qué falta para 10 |
|-----|------|-------------------------------|
| Utilidad | 8 | Producto completo (Doctor, Sponsor, Quest, Impact). Falta prueba con refugio real. |
| Facilidad de uso | 8 | Guía 3 pasos + **Tour for judges · 2 min** (botón hero, panel, Esc/flechas). Falta flujo “skip to wow” y prueba real de jueces. |
| Fiabilidad | 8 | Tests CI, linked-group CV, lock. Calibración débil en locked fifth. |
| Rendimiento | 9 | Browser-only, RM 0 hosting hasta ~33k users. |
| Seguridad/privacidad | 9 | Todo en dispositivo, CSP estricta. |
| Diseño | 7 | Sobrio y coherente; AutMatch gana en polish móvil/i18n. |
| Código | 8 | Modular, tests amplios. About HTML simplificado (about.js debe rellenar). |
| Originalidad | 8 | Fairness sin rescuer count + linked groups + photo on-device + tour jueces. |

## Pendientes (valor × esfuerzo)

1. Writeup: tabla vs AutMatch criterio a criterio — alto, bajo esfuerzo — *siguiente*
2. Verificar About tab (about.js vs #about-body) y tests smoke
3. Entrenar v3 y comparar cv_metrics — medio (necesita datos Kaggle)
4. i18n MS/EN mínimo en hero — medio
5. Modo “rank at day 30” (timing.json) — idea fuerte, diseño primero

## Descartadas

- Reintroducir rescuer listing count: fairness y cold-start; reach within-shelter no cae sin él.
- Publicar v3 a main sin CV numbers: riesgo de regresión.

## Pasadas

| Fecha | Enfoque | Predicción | Resultado |
|-------|---------|------------|-----------|
| 2026-12-29 | Arranque autónomo + memoria + rama | Baseline y plan claros | Hecho: rama, MEJORAS, libro esqueleto |
| 2026-12-29 | Tour judges + restore index body | Facilidad +1, demo 2 min | Hecho: judges.js, extra-judges.css, botón CTA, panel; index restaurado (About simplificado) |
