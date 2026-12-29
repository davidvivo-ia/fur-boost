# MEJORAS — Fur Boost

**Objetivo:** ganar AI Fur Good (28 feb 2027) con un producto de recaudación que un refugio use de verdad: ranking honesto de long-stayers, demo usable en 2 minutos y coste cero.

**Rama de trabajo:** `mejora/autonoma` (no tocar `main` ni publicar desde aquí sin decisión).

## Siguiente paso

1. Probar tour + About + i18n + tarjeta day-30 en local (`python -m http.server 8765 -d docs`).
2. Decidir si se publica la rama o se fusiona a main (requiere tu OK; el repo sigue público hasta que lo pongas privado).
3. Entrenar v3 solo con datos Kaggle y CV numbers (no ship sin ellos).

## Mi criterio

- Prioridad: maximizar valor para el concurso (producto + demo 2 min + honestidad + i18n + insight day-30).
- No tocar main ni publicar sin decisión explícita.

## Marcador (1–10) — 2026-12-29 post-day30

| Eje | Nota | Evidencia / qué falta para 10 |
|-----|------|-------------------------------|
| Utilidad | 8 | Producto completo + insight day-30 visible. Falta prueba con refugio real. |
| Facilidad de uso | 8 | Tour (ahora incluye day-30) + About + i18n. Falta verificación en browser. |
| Fiabilidad | 8 | Tests CI, linked-group CV. Calibración débil en locked fifth. |
| Rendimiento | 9 | Browser-only, RM 0 hasta ~33k users. |
| Seguridad/privacidad | 9 | Todo en dispositivo, CSP estricta. |
| Diseño | 7 | Sobrio. Toggle i18n. |
| Código | 8 | about.js + skeleton + i18n + day-30 card. |
| Originalidad | 8 | Fairness sin rescuer count + linked groups + photo + tour + day-30 timing. |

## Pendientes (valor × esfuerzo)

1. Verificar en browser tour + About + i18n + day-30 — alto, bajo — *siguiente*
2. Decisión humana: publicar / hacer privado el repo
3. Entrenar v3 solo con datos Kaggle

## Descartadas

- Reintroducir rescuer listing count: fairness y cold-start; reach within-shelter no cae sin él.
- Publicar v3 a main sin CV numbers: riesgo de regresión.

## Pasadas

| Fecha | Enfoque | Predicción | Resultado |
|-------|---------|------------|-----------|
| 2026-12-29 | Arranque autónomo + memoria + rama | Baseline y plan claros | Hecho |
| 2026-12-29 | Tour judges + restore index | Facilidad +1 | Hecho |
| 2026-12-29 | WRITEUP tabla vs AutMatch | Diferenciación | Hecho |
| 2026-12-29 | About skeleton + restore about.js | Tablas visibles | Hecho |
| 2026-12-29 | i18n EN/MS | Valor Malaysia | Hecho |
| 2026-12-29 | Day-30 insight en Impact + tour | Diferenciador medido | Hecho: +11 pts reach, tarjeta + paso tour |
