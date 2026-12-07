# Identificadores VARCHAR en business_applications (patrón users.id)

- Estado: Aceptada
- Decidida: 2026-12-06
- Decisor: Gaspar Spalla (product owner); Hermes (implementación)

## Contexto

La mayoría de las tablas del esquema usa PK `UUID`, pero `users.id` es
`VARCHAR`. `business_applications` necesita FK `user_id REFERENCES users(id)`,
y Postgres no permite FK `uuid` → `varchar`. El precedente 0010
(`refresh_tokens.user_id`) ya resuelve exactamente esto con `VARCHAR`, igual
que `cart`, `customer_addresses` y el resto de tablas con FK a `users`.

## Decisión

`business_applications.id` y `business_applications.user_id` son `VARCHAR`
(sin longitud, suficiente para el hex de 36 chars de un uuid4). El id lo
genera el dominio (`uuid4` serializado a string); la tabla no usa
`gen_random_uuid()`.

## Consecuencias

- + Consistente con `users.id` y con el patrón 0010; la FK funciona sin casts.
- − Parece inconsistente con las tablas de PK `UUID` puros (ingredients,
  products). No "corregir" a `UUID`: rompería la FK y exigiría migrar `users`
  (out of scope para este feature).
