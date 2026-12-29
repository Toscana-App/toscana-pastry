# Docstrings estilo Google, solo donde agregan algo

- Estado: Aceptada
- Decidida: 2026-12-28
- Decisor: Gaspar Spalla (product owner); Hermes (propuesta)
- Fuente: [Documenting Python Code](https://realpython.com/documenting-python-code/), [Project Documentation With MkDocs](https://realpython.com/python-project-documentation-with-mkdocs/)

## Contexto

Las dos fuentes recomiendan documentar cada módulo, clase y función con sus
argumentos, retornos y excepciones, y elegir un único formato. La regla del
proyecto es la contraria: comentarios y docstrings solo con valor. Exigir
docstrings en todo daría 1677 avisos en `src` (Ruff `D1`), que se llenarían con
texto que repite la firma y envejece sin que nadie lo note.

## Decisión

Se toma el formato de las fuentes, no la cobertura total.

**Lleva docstring** una función, clase o módulo público cuando el nombre y los
tipos no alcanzan para usarlo bien: una excepción que el llamador debe manejar,
un efecto secundario, una unidad o redondeo, una precondición, un contrato
externo (ARCA, Mercado Pago).

**No lleva** lo que la firma ya dice: routers, schemas, getters, `__init__`,
implementaciones de un puerto ya documentado y tests.

Formato:

- Estilo Google (`Args:`, `Returns:`, `Raises:`), en inglés, primera línea en
  imperativo y terminada en punto.
- Sin tipos en el texto: ya están en la firma.
- Solo las secciones que aportan. `Raises:` es la que más importa, porque los
  tipos de Python no la expresan.
- El contrato de un puerto se documenta en la interfaz de `domain`, no en cada
  implementación.

```python
def to_base_units(qty: Decimal, unit: str) -> Decimal:
    """Convert a quantity to its base unit (g, ml or unidad).

    Raises:
        UnitConversionError: If the unit is unknown.
    """
```

Comentarios: explican el porqué, pegados al código que explican. Nada de
`TODO` sueltos: una tarea pendiente va a `kanvas.json` o al ODD.

Los ejemplos de uso van en tests de pytest. No se usa `doctest`: la mayoría del
código es async o necesita base, y sería una segunda suite para mantener.

## Consecuencias

- + Un docstring presente significa que hay algo para saber.
- + Si algún día se genera documentación (ADR 0007), el formato ya sirve.
- − "Agrega algo" es criterio, no lo mide el CI: lo cuida el review.
- − No se hace un barrido para agregar docstrings; se escriben al tocar el código.
