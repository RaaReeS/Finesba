# Fase 11 · Asistente con funciones controladas: cómo funciona

## Idea central

El asistente responde preguntas como «¿Cuánto he gastado este mes?» o «¿Qué facturas vencen esta semana?» sin que ningún modelo de IA calcule cifras ni escriba consultas a la base de datos:

1. **Interpretar** la pregunta: decidir qué **función** la responde y con qué **periodo**.
2. **Ejecutar** esa función: una consulta fija, escrita y probada en el backend, con la sesión de la persona (RLS).
3. **Responder** con el texto, las cifras, el periodo y las **facturas de las que sale** la respuesta, enlazadas.

La IA, si se usa, solo participa en el paso 1, y solo ve la pregunta.

## Recorrido de una pregunta

```
pregunta ─► reglas en español ─ entiende ─────────────────────────► función + periodo
               └─ no entiende ─► ¿la persona eligió un modelo?
                                  ├─ no ─────────────────────────────► «No he entendido» + sugerencias
                                  └─ sí ─► consentimiento, límites ─✗─► «No he entendido» + motivo
                                            └─ modelo (solo la pregunta) ─► función + periodo (validados)
función + periodo ─► consulta fija con RLS ─► texto, cifras y facturas de referencia
```

Se guarda en `assistant_queries`: la función que respondió, con qué se interpretó, el motivo del respaldo, los tokens y el coste. **No se guardan ni la pregunta ni la respuesta** (minimización de datos).

## Las 7 funciones (`app/assistant/tools.py`)

| Función | Pregunta típica | Periodo por defecto |
|---|---|---|
| `spend` | ¿Cuánto he gastado este mes? | este mes |
| `pending_payments` | ¿Qué facturas tengo pendientes de pago? | sin periodo |
| `due_soon` | ¿Qué facturas vencen esta semana? | esta semana (desde hoy) |
| `top_suppliers` | ¿Qué proveedor me ha costado más este año? | este año |
| `vat` | ¿Cuánto IVA soportado tengo este trimestre? | este año |
| `spend_change` | ¿Qué categorías han aumentado respecto al mes pasado? | este mes frente al anterior |
| `needs_review` | ¿Cuántas facturas tengo por revisar? | sin periodo |

Las reglas de los importes son las del dashboard: solo facturas **confirmadas**, en **euros** y por fecha de emisión. Si hay facturas en otras monedas, se avisa sin sumarlas. El IVA es la cuota **registrada**: la respuesta aclara que no es un cálculo de lo que se puede deducir.

## Por qué funciones fijas y no «texto a SQL»

Dejar que un modelo escriba SQL tiene tres problemas: puede inventar columnas o condiciones, puede saltarse las reglas de negocio (confirmadas, euros) y abre la puerta a la *prompt injection* contra la base de datos. Con funciones fijas:
- **Cada cifra se calcula igual siempre**, con `Decimal` y las mismas reglas que el dashboard.
- **Lo que no está previsto no se puede pedir**: el esquema de salida del modelo solo admite los 7 nombres y una lista cerrada de periodos. Cualquier otra cosa («drop_table», un campo `sql`) se rechaza.
- **Seguridad en profundidad**: aunque el modelo eligiera mal, la consulta corre con la sesión de la persona y RLS, que no deja ver datos de otra cuenta.

## Periodos en español (`app/assistant/periods.py`)

«hoy», «esta semana», «la semana que viene», «este mes», «el mes pasado», «este trimestre», «este año», «el año pasado», «los últimos N días», «en octubre» (el último octubre que ya ha empezado, nunca uno futuro), «marzo de 2025», «en 2024».

Una trampa resuelta: en «¿qué ha subido **respecto al mes pasado**?», el mes pasado es la **base** de la comparación, no el periodo preguntado. Se quita antes de buscar el periodo.

## Privacidad y coste con IA

- **Primero las reglas**: si entienden la pregunta, no se llama a ningún modelo. Es gratis y no sale nada.
- **Al modelo solo le llega la pregunta y la fecha de hoy**, nunca datos de las facturas. Una prueba de integración comprueba que el nombre del proveedor y el importe no aparecen en lo que se envía.
- **El mismo consentimiento y presupuesto que la lectura de facturas** (Fase 10): el texto de consentimiento ahora menciona también las preguntas. El límite mensual es único y `ASSISTANT_DAILY_QUESTIONS` limita las preguntas diarias con IA.
- **Si algo falla** (servicio caído, límite, respuesta inválida), se dice que no se ha entendido, con el motivo. Nunca se inventa una respuesta.

## Pruebas

- **Unitarias** (`tests/test_assistant_routing.py`): periodos, preguntas que las reglas entienden y las que no, el modelo simulado solo ve la pregunta, periodos inválidos del modelo, salidas no permitidas rechazadas y esquema cerrado.
- **Integración** (`tests/integration/test_assistant_api.py`):
  - cada función con datos reales y sus referencias;
  - otra cuenta nunca aparece y los lectores pueden preguntar;
  - la pregunta no se guarda;
  - el modelo simulado solo se usa cuando las reglas no entienden, con el coste registrado;
  - respaldos por servicio caído, límite diario y presupuesto.
- **E2E** (`e2e/assistant.spec.ts`): una sugerencia responde con la factura confirmada y la enlaza; una pregunta no entendida propone otras.

## Preguntas típicas de entrevista

- **¿Cómo evitas que el asistente invente cifras?** El modelo no calcula nada: solo elige una función de una lista cerrada. Las cifras salen de consultas fijas y cada respuesta enseña las facturas de las que sale.
- **¿Por qué no dejas que el LLM genere SQL?** Por seguridad (inyección, acceso a otras cuentas), por exactitud (columnas inventadas, reglas de negocio olvidadas) y porque así se puede probar. Funciones fijas, más un esquema cerrado, más RLS.
- **¿Qué datos ve el proveedor de IA?** Solo la pregunta y la fecha, y solo si las reglas no la entienden y la persona lo ha aceptado.
- **¿Cómo pruebas algo que depende de un LLM?** Separando la interpretación (simulada en las pruebas) de la ejecución (real, contra la base de datos), y comprobando qué recibe el modelo.
