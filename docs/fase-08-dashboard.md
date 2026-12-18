# Fase 8 · Dashboard y estadísticas: cómo funciona

## Recorrido

1. `/panel` lee los filtros de la URL (`?periodo=12m|mes|mes-anterior|3m|anio|anio-anterior|personalizado&desde&hasta&proveedor&categoria&estado`) con `parseDashboardState` y traduce el periodo a fechas (`periodRange`).
2. El componente de servidor espera a `io()` antes de leer la fecha de hoy. Con Cache Components, una fecha leída al prerenderizar quedaría congelada en el HTML generado en la compilación.
3. Pide en paralelo los recuentos, el dashboard (`GET /v1/dashboard`), las categorías y los proveedores para los filtros.
4. El API calcula todo en PostgreSQL con unas pocas consultas agregadas (`count(*) FILTER (WHERE …)`, `sum`, `date_trunc('month', …)`) y devuelve importes como texto.
5. La web dibuja:
   - la evolución mensual con Recharts;
   - los rankings y la comparación con barras HTML que llevan el importe escrito al lado;
   - el ahorro de tiempo con su explicación.

## Reglas de los números

| Regla | Por qué |
|---|---|
| Los importes solo cuentan facturas **confirmadas** | Una factura sin revisar puede tener el total mal leído. |
| Solo cuentan facturas en **euros**; las de otras monedas se cuentan aparte | Sumar monedas distintas sin un tipo de cambio fiable daría una cifra falsa. |
| La fecha de una factura es la de **emisión** o, si aún no la tiene, la de **subida** (hora de Madrid) | Así las facturas sin revisar o ilegibles también aparecen en los recuentos del periodo. |
| «Vencida» = confirmada, sin pagar y con vencimiento anterior a hoy en España | Se calcula al consultar, igual que en el listado de facturas. |
| «Próximos vencimientos» no depende del periodo | Mira hacia delante: lo que vence en 30 días o ya venció. |
| Más de 8 categorías o proveedores se agrupan en «Otras» / «Resto» | Un ranking largo no se lee; el detalle está en las tablas de facturas y proveedores. |

## Ahorro de tiempo estimado

Para cada factura confirmada del periodo se toman dos datos:

- su **última extracción**: qué campos leyó el sistema;
- su **última confirmación** en la auditoría (`invoice.validated`), que guarda los nombres de los campos corregidos.

Cuenta como ahorro cada campo leído (no nulo) que la persona no corrigió. El resultado se multiplica por **8 s por dato**, un supuesto que se muestra en pantalla. Sin confirmación auditada no se sabe qué se corrigió, así que esa factura no suma.

No es una medición: la interfaz lo dice y explica el cálculo («¿Cómo se calcula?»). Es una estimación conservadora porque no incluye los impuestos ni otros datos que no son campos simples. Tampoco descuenta el tiempo de revisión, y eso también se dice.

## Gráficas y accesibilidad

- **Forma según la tarea:**
  - evolución temporal: barras por mes;
  - rankings: barras horizontales con la etiqueta y el importe escritos;
  - cifras sueltas: indicadores.
- **No hay gráficos de tarta ni de doble eje.**
- **Un solo color por serie** (el azul de la marca). Las categorías no se pintan con su color en las barras, porque sus colores no forman una paleta validada; el color de la categoría aparece solo en el punto junto al nombre.
- **Mes frente al anterior:** dos pasos del mismo azul (`--chart-previous` y `--chart-1`), validados como rampa ordinal en claro (contraste del paso claro 2,21:1) y en oscuro (2,39:1) con el script de validación. Cada barra lleva su importe, así que el color nunca es la única pista.
- **Lectura sin ratón:**
  - la evolución mensual tiene una tabla («Ver los datos en una tabla») y un tooltip con el importe exacto;
  - los rankings muestran el valor escrito.
- **Valores numéricos:** `Number(total)` solo se usa para la longitud de las barras. Lo que se lee siempre es el importe exacto que envía el API, formateado con `Intl`.

## Criterio 7 del MVP: visor y reprocesado

Al repasar los criterios de aceptación del MVP faltaban dos cosas de la pantalla de revisión, y se han añadido en esta fase:

- **Girar la página** (escaneos o fotos de lado). El API genera la imagen ya girada (`?rotate=90`, con Pillow, `expand=True`) y la reduce si supera el ancho del nivel de zoom. La rotación forma parte de la clave de la caché de páginas. Con CSS habría que recalcular el tamaño del contenedor.
- **«Volver a leer»** desde la revisión, con un aviso de que la lectura nueva sustituye el borrador. El API ya lo impedía en facturas confirmadas (409).

## Archivos principales

| Archivo | Qué hace |
|---|---|
| `apps/api/app/services/dashboard.py` | Todas las cifras: filtros comunes (`_scope`), periodo por defecto, agregados, relleno de meses sin datos, agrupación del resto y ahorro de tiempo (`DISTINCT ON` + operador JSONB `?`). |
| `apps/api/app/schemas/dashboard.py` | Respuesta tipada; incluye el supuesto `SECONDS_PER_FIELD`. |
| `apps/web/src/lib/dashboard/query.ts` | URL ↔ estado ↔ fechas del periodo. |
| `apps/web/src/app/(app)/panel/page.tsx` | Página: indicadores, gráficas, vencimientos y estados vacíos. |
| `apps/web/src/components/dashboard/` | Filtros, gráfica mensual (Recharts), barras de ranking y comparación. |

## Problemas encontrados

- **`new Date()` al prerenderizar.** Next 16 con Cache Components avisa de que la fecha quedaría congelada en el HTML generado en la compilación. Se arregla con `await io()` antes de leer la fecha de hoy.
- **El puerto 8000 estaba ocupado** por otro proyecto local. Las pruebas E2E aceptan `API_INTERNAL_URL` para usar el API en otro puerto.
- **Una prueba se basaba en un dato que no cambiaba:** la factura de ejemplo ya tiene el total 121,00, así que «corregirlo» a 121,00 no era una corrección. Ahora la prueba corrige el número de factura.

## Preguntas típicas de entrevista

- **¿Por qué calcular en la base de datos y no en el frontend?** Porque los datos ya están allí, se evita transferir miles de filas y los totales salen exactos con `NUMERIC`. Además, la misma regla (confirmadas y en euros) vive en un único sitio.
- **¿Cómo evitas una consulta por indicador?** Con agregados condicionales: `count(*) FILTER (WHERE …)` y `sum(total) FILTER (WHERE …)` calculan pendientes, vencidas y pagadas en una sola pasada.
- **¿Por qué rellenas los meses sin datos?** Un mes sin gasto debe aparecer como cero. Si falta en el eje, la evolución engaña.
- **¿Cómo presentas una métrica que no puedes medir, como el ahorro de tiempo?** Diciendo que es una estimación, mostrando el supuesto y la fórmula, y eligiendo un método conservador.
