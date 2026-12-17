# Evaluación de la extracción por reglas

> Generado automáticamente por `python -m app.extraction.evaluation` (2026-12-17).
> No editar a mano.

**Cómo leer estas cifras.** El dataset son facturas **ficticias generadas por el
propio proyecto** (`datasets/generate.py`). Las reglas se ajustaron viendo 6 de sus
maquetaciones, así que esos resultados son optimistas: sirven como prueba de
regresión, no como medida de la precisión con facturas reales, que tienen muchas
más variantes. Las *maquetaciones de control* no se usaron para ajustar las reglas
y dan una idea más honesta de cómo se comporta ante un formato nuevo.

- **Precisión**: de los valores devueltos, % correctos (lo erróneo es lo peor).
- **Cobertura**: de los valores impresos en la factura, % extraídos correctamente.
- **Exactitud**: documentos en los que el campo coincide (incluye «no aparece» = `null`).

## PDF digitales

Documentos: 24 · sin ningún fallo: 24 (100 %)

| Campo | Precisión | Cobertura | Exactitud | Valores erróneos |
|---|---:|---:|---:|---:|
| Número de factura | 100 % | 100 % | 100 % | 0 |
| Fecha de emisión | 100 % | 100 % | 100 % | 0 |
| Vencimiento | 100 % | 100 % | 100 % | 0 |
| Proveedor | 100 % | 100 % | 100 % | 0 |
| NIF/CIF proveedor | 100 % | 100 % | 100 % | 0 |
| IBAN | 100 % | 100 % | 100 % | 0 |
| Cliente | 100 % | 100 % | 100 % | 0 |
| NIF/CIF cliente | 100 % | 100 % | 100 % | 0 |
| Moneda | 100 % | 100 % | 100 % | 0 |
| Base imponible | 100 % | 100 % | 100 % | 0 |
| Total impuestos | 100 % | 100 % | 100 % | 0 |
| Retención | 100 % | 100 % | 100 % | 0 |
| Total | 100 % | 100 % | 100 % | 0 |
| Líneas de impuestos | 100 % | 100 % | 100 % | 0 |

## Escaneos (OCR)

Documentos: 6 · sin ningún fallo: 4 (67 %)

| Campo | Precisión | Cobertura | Exactitud | Valores erróneos |
|---|---:|---:|---:|---:|
| Número de factura | 67 % | 67 % | 67 % | 2 |
| Fecha de emisión | 100 % | 100 % | 100 % | 0 |
| Vencimiento | 100 % | 100 % | 100 % | 0 |
| Proveedor | 100 % | 100 % | 100 % | 0 |
| NIF/CIF proveedor | 100 % | 100 % | 100 % | 0 |
| IBAN | 100 % | 100 % | 100 % | 0 |
| Cliente | 100 % | 100 % | 100 % | 0 |
| NIF/CIF cliente | 100 % | 100 % | 100 % | 0 |
| Moneda | 100 % | 100 % | 100 % | 0 |
| Base imponible | 100 % | 100 % | 100 % | 0 |
| Total impuestos | 100 % | 100 % | 100 % | 0 |
| Retención | 100 % | 100 % | 100 % | 0 |
| Total | 100 % | 100 % | 100 % | 0 |
| Líneas de impuestos | 100 % | 100 % | 100 % | 0 |

<details><summary>Diferencias por documento</summary>

- `009-tabla-escaneo.png`: Número de factura: esperado `A00063`, obtenido `ADOD63`
- `013-simplificada-escaneo.jpg`: Número de factura: esperado `T000091`, obtenido `TO00091`

</details>

## Maquetaciones de control (no usadas para ajustar las reglas)

Documentos: 4 · sin ningún fallo: 0 (0 %)

| Campo | Precisión | Cobertura | Exactitud | Valores erróneos |
|---|---:|---:|---:|---:|
| Número de factura | — | 0 % | 0 % | 0 |
| Fecha de emisión | 100 % | 50 % | 50 % | 0 |
| Vencimiento | — | 0 % | 50 % | 0 |
| Proveedor | 0 % | 0 % | 0 % | 4 |
| NIF/CIF proveedor | 100 % | 100 % | 100 % | 0 |
| IBAN | — | — | 100 % | 0 |
| Cliente | 50 % | 50 % | 50 % | 2 |
| NIF/CIF cliente | 100 % | 100 % | 100 % | 0 |
| Moneda | 100 % | 100 % | 100 % | 0 |
| Base imponible | 100 % | 100 % | 100 % | 0 |
| Total impuestos | 100 % | 100 % | 100 % | 0 |
| Retención | — | — | 100 % | 0 |
| Total | 100 % | 100 % | 100 % | 0 |
| Líneas de impuestos | 100 % | 50 % | 50 % | 0 |

<details><summary>Diferencias por documento</summary>

- `025-control-moderna.pdf`: Número de factura: esperado `FAC-20260175`, obtenido `None`; Proveedor: esperado `Limpiezas Modelo Atlántico S.L.U.`, obtenido `Emitida por Limpiezas Modelo Atlántico S.L.U.`
- `026-control-moderna.pdf`: Número de factura: esperado `FAC-20260182`, obtenido `None`; Proveedor: esperado `Papelería Ejemplo Mediterráneo S.L.`, obtenido `Emitida por Papelería Ejemplo Mediterráneo S.L.`
- `027-control-servicios.pdf`: Número de factura: esperado `S26/189`, obtenido `None`; Fecha de emisión: esperado `2026-08-03`, obtenido `None`; Vencimiento: esperado `2026-10-02`, obtenido `None`; Proveedor: esperado `Reformas Ficticia Centro S.L.U.`, obtenido `Razón social: Reformas Ficticia Centro S.L.U.`; Cliente: esperado `Distribuciones Modelo Levante S.A.`, obtenido `/ Customer`; Líneas de impuestos: esperado `[{'kind': 'iva', 'rate': '21.00', 'base': None, 'amount': '564.98'}]`, obtenido `[]`
- `028-control-servicios.pdf`: Número de factura: esperado `S26/196`, obtenido `None`; Fecha de emisión: esperado `2026-03-27`, obtenido `None`; Vencimiento: esperado `2026-04-26`, obtenido `None`; Proveedor: esperado `Informática Ficticia Centro S.A.`, obtenido `Razón social: Informática Ficticia Centro S.A.`; Cliente: esperado `Distribuciones Ficticia Norte S.A.`, obtenido `/ Customer`; Líneas de impuestos: esperado `[{'kind': 'iva', 'rate': '4.00', 'base': None, 'amount': '1.98'}]`, obtenido `[]`

</details>

