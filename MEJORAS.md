# MEJORAS — Fur Boost

**Objetivo:** ganar AI Fur Good (28 feb 2027) con un producto de recaudación que un refugio use de verdad: ranking honesto de long-stayers, demo usable en 2 minutos y coste cero.

**Rama de trabajo:** `mejora/autonoma` (no tocar `main` ni publicar desde aquí sin decisión).

## Siguiente paso

1. Añadir **Tour for judges (2 min)** en Overview (hueco vs AutMatch).
2. Documentar en writeup la ventaja fairness (sin rescuer count) vs AutMatch 2.15×.
3. Tras tour: evaluar si v3 (species-split + char n-grams) se entrena y reporta; no ship sin números.

## Mi criterio

- (Pendiente de feedback del usuario.)
- Prioridad implícita hasta ahora: maximizar modelo y ganar el concurso; GitHub write ok en rama.

## Marcador (1–10) — partida 2026-12-29

| Eje | Nota | Evidencia / qué falta para 10 |
|-----|------|-------------------------------|
| Utilidad | 8 | Producto completo (Doctor, Sponsor, Quest, Impact). Falta prueba con refugio real. |
| Facilidad de uso | 7 | Guía 3 pasos existe; falta tour jueces y flujo “skip to wow”. |
| Fiabilidad | 8 | Tests CI, linked-group CV, lock. Calibración débil en locked fifth. |
| Rendimiento | 9 | Browser-only, RM 0 hosting hasta ~33k users. |
| Seguridad/privacidad | 9 | Todo en dispositivo, CSP estricta. |
| Diseño | 7 | Sobrio y coherente; AutMatch gana en polish móvil/i18n. |
| Código | 8 | Modular, tests amplios. v3 aún no cableada al front. |
| Originalidad | 8 | Fairness sin rescuer count + linked groups + photo on-device. |

## Pendientes (valor × esfuerzo)

1. **Tour for judges 2 min** — alto valor concurso, reversible — *en curso*
2. Writeup: tabla vs AutMatch criterio a criterio — alto, bajo esfuerzo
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
