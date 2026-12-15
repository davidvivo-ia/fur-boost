# Fur Boost – resultados de modelos (15 dic 2026)

Validación: GroupKFold(5) por RescuerID (ningún rescatista en train y validación a la vez). Datos: 14.993 fichas de adopción.

| Modelo | Métrica | Valor |
|---|---|---|
| Velocidad de adopción (LGBM + texto TF-IDF→SVD) | QWK | 0.362 |
| Larga estancia (AdoptionSpeed=4), baseline LGBM+texto | AUC | 0.740 |
| Larga estancia, solo datos de formulario | AUC | 0.749 |
| + nº de fichas del rescatista | AUC / Brier | 0.770 / 0.164 (base 0.202) |
| Versión monótona para la app (ONNX 437 KB) | AUC / Brier | 0.764 / 0.165 |

Calibración por deciles (predicho → observado): 0.03→0.06, 0.20→0.20, 0.41→0.41, 0.69→0.67. Bien calibrado.
ONNX vs LightGBM: diferencia máx 2e-7.

## Hallazgo clave (honestidad causal)
Contrafactuales del modelo sobre el 30% más arriesgado: 5 fotos −6.7 pp, descripción de 80 palabras −6.5 pp, vídeo −2.0 pp; vacunar/esterilizar ≈0 (restricción monótona, el dato está confundido con la edad).
Pero comparando dentro del mismo rescatista, misma especie y franja de edad, el efecto casi desaparece:
fotos≥5: −9.2 pp bruto → +0.1 pp dentro del rescatista; descripción≥80 palabras: −2.7 → −0.7 pp; vídeo: −7.2 → −0.6 pp.
Conclusión: las fotos y textos son sobre todo un indicador de lo bueno que es el rescatista. Por eso:
- "Sponsor a Long-Stayer" usa el modelo solo para predecir y priorizar (uso válido).
- "Profile Doctor" presenta sugerencias como hipótesis y registra un A/B test en vez de prometer efectos.

Archivos: code/baseline.py, code/app_model.py, code/export_app.py, app/longstay.onnx, app/model_meta.json
