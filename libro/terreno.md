# Terreno — AI Fur Good / long-stay ranking

Actualizado: 2026-12-29.

## Rival principal público

**AutMatch** (autismobrasil/autmatch)
- Demo: https://autismobrasil.github.io/autmatch/
- LightGBM 16 inputs **con** RescuerPetCount; AUC test 0.768; top 20% global 2.15×
- Sin foto/texto en modelo shipped; tour jueces; tests npm; i18n EN/PT/MS
- Rechazó texto por caídas en subgrupos

**Fur Boost (nosotros)**
- AUC 0.769 CV / 0.748 lock; reach **within-shelter** 1.88×; sin rescuer count; foto DINO + texto; linked groups

## Huecos del sector

1. Casi nadie muestra **tour para jueces** + coste por 1000 users juntos.
2. Pocos admiten en la demo las limitaciones (calibración, puppies under-reached).
3. Ranking at listing vs **day 30** (timing) casi no está productizado.

## Principios a tomar (no copiar UI)

- AutMatch: “Quick tour for judges · 2 min” → principio: el jurado no explorará solo.
- AutMatch: tests de modelo bit-a-bit notebook↔browser → ya lo tenemos en model.test.mjs.
