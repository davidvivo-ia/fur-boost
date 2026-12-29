# Lecciones

## Validación

- **Agrupar por rescatistas enlazados (foto o descripción copiada), no solo RescuerID.** Si no, se filtra señal entre train/test. Origen: audit interno del proyecto. No usar cuando no hay embeddings de foto.
- **Un seed fijo y un lock de rescuers antes de los números finales.** Publicar sin seed mueve scores hasta 0.14 en un listing.

## Producto vs AUC

- **Quitar el conteo de listings del rescuer cuesta ~0.01 AUC CV y no mueve el reach within-shelter.** Sí empeora el nivel de predicción por tamaño de shelter. Preferir fairness si el producto rankea *dentro* de un shelter.
- **Reach within-shelter ≠ top-20% global.** Comparar con rivales solo con la misma métrica.

## Concurso

- AI Fur Good puntúa producto + notebook + writeup + vídeo + coste (rúbrica ~100 pts, 30 DS). Un tour de 2 min para jueces es tan valioso como 0.01 de AUC.
