# Dataset de evaluación (ficticio)

Facturas **inventadas** para medir y proteger el extractor por reglas. Ninguna
corresponde a una persona o empresa real:

- Nombres compuestos con palabras como «Ejemplo», «Ficticia», «Prueba» o «Modelo».
- Direcciones inexistentes («C/ Inventada», «Plaza Ficticia»).
- NIF, CIF e IBAN generados al azar con el carácter de control correcto (para que
  el extractor los acepte), sin relación con ningún titular real.
- Los PDF llevan en sus metadatos el título «Factura ficticia (dataset de evaluación de Finesba)».

## Contenido

| Carpeta | Qué hay |
|---|---|
| `invoices/` | 34 documentos: 24 PDF con 6 maquetaciones (4 de cada), 6 escaneos simulados (PNG/JPG con inclinación, desenfoque y ruido) y 4 PDF de **control** |
| `expected/` | Un JSON por documento con lo que **está impreso** en él. Lo que no aparece (p. ej. vencimiento en un ticket) es `null` |
| `generate.py` | Generador determinista (semilla fija): siempre produce los mismos archivos |

Maquetaciones: clásica con IBAN, autónomo con retención de IRPF y fecha en letra,
tabla de impuestos con dos tipos de IVA, factura simplificada (ticket), recargo de
equivalencia y una en inglés con fechas ISO.

Las 2 maquetaciones de **control** (`*-control-*`) no se usaron para ajustar las
reglas: miden cómo responde el extractor ante un formato que no ha visto.

## Uso

```bash
cd apps/api
python ../../datasets/generate.py                                     # regenera los archivos
python -m app.extraction.evaluation                                   # muestra el informe
python -m app.extraction.evaluation --report ../../docs/evaluacion-extraccion.md
pytest tests/test_evaluation.py                                       # umbrales de regresión
```

## Límites

Es un dataset pequeño y sintético, creado por el mismo proyecto que escribe las
reglas. Sirve para detectar regresiones, no para afirmar una precisión con
facturas reales. Para eso haría falta un conjunto de facturas reales, variadas y
anonimizadas, que este repositorio no incluye.
