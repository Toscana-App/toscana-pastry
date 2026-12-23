# Escrituras atómicas con arreglos puntuales, sin Unit of Work

- Estado: Propuesta
- Propuesta: 2026-12-12
- Decisor: Gaspar Spalla (product owner), pendiente de confirmar (P8). Tomada con la recomendación del diseño de la auditoría de seguridad (D6).

## Contexto

La auditoría encontró endpoints que fallaban a mitad de camino y dejaban
escrituras confirmadas: `get_db` hacía `commit` también cuando el endpoint
lanzaba una excepción, el checkout consumía el cupón antes de validar el pedido
y la conversión de un presupuesto confirmaba la orden antes de vincularla, así
que dos conversiones concurrentes dejaban una orden huérfana. Los repositorios
hacen su propio `commit`; no hay una Unit of Work que agrupe varios.

## Decisión

Se arreglan los puntos concretos (US-SEC-05) sin introducir una Unit of Work
general:

- `get_db` hace `rollback` ante cualquier excepción del request, antes del
  reset del contexto RLS, que sigue en su propia transacción.
- El checkout reclama el cupón justo antes de insertar el pedido, en la misma
  transacción.
- Cuando una operación toca más de una tabla, el repositorio expone un método
  combinado detrás de un puerto de `domain` con un único `commit`
  (`OrderRepository.create_full_from_budget`), como `apply_decision` (ADR 0001).

## Consecuencias

- + Cambio chico y localizado; no toca la firma de los demás repositorios.
- + Un request que falla no persiste escrituras sin confirmar.
- − Cada flujo multi-tabla nuevo necesita su propio método combinado.
- − Los repositorios siguen confirmando por su cuenta: una secuencia de dos
  llamadas que confirman no es atómica. Si esos casos crecen, revisar esta
  decisión a favor de una Unit of Work.
