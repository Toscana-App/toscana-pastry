# Frontend

SPA de Vite con TanStack Router, React 19 y Chakra UI v3. Reglas en [`react.md`](../../.claude/rules/react.md) y
[`chakra-ui.md`](../../.claude/rules/chakra-ui.md); marca y tokens en [`DESIGN.md`](../../DESIGN.md).

Es solo cliente: no hay Server Components, server actions ni `next/*`. Lo que mencione Next.js es anterior a la migración.

## Dónde va cada cosa

| Pieza | Ruta |
|---|---|
| Ruta y layout | `frontend/src/routes/` (`routeTree.gen.ts` es generado) |
| Funcionalidad | `frontend/src/modules/<feature>/`: `types.ts`, `schema.ts`, `service.ts`, `hooks/`, `components/` |
| Cliente HTTP | `frontend/src/lib/api.ts` |
| Navegación tipada | `frontend/src/router/navigation.tsx` |
| Sesión | `frontend/src/contexts/AuthContext.tsx` |
| Tema | `frontend/src/components/ui/theme.ts`, único archivo de tema |
| Formato es-AR | `frontend/src/lib/format.ts` |

El portal, la calculadora y las pantallas de sesión tienen una estructura anterior: componentes en
`src/components/<area>/` y servicios en `src/services/`. Lo nuevo va en `modules/`; lo viejo no se mueve de paso.

## Lineamientos

- **Datos**: componente → hook → `service.ts` → `apiFetch`. Nunca `fetch` directo. Los ids de una ruta pasan por `apiPath`.
- **Estado del servidor**: hooks propios, con cancelación de respuestas viejas y `useDebounce` en búsquedas. Sumar
  TanStack Query o SWR es una decisión aparte.
- **Estado propio**: primero el componente; en la URL si debe sobrevivir a recargar o compartir (`validateSearch`);
  contexto solo para lo global, como la sesión.
- **Precios**: se muestran, no se calculan. Para previsualizar se llama a `/pricing/preview`.
- **Formularios**: `react-hook-form` con el esquema zod del módulo y los mismos límites que el backend. Se escribe en
  pesos y se envía en centavos con los helpers de `format.ts`.
- **Escrituras**: no se reintentan solas. Una respuesta perdida se ve igual que un fallo, y repetirla puede duplicar la
  operación. Solo se repite lo que lleva `Idempotency-Key`, con la misma clave.
- **Tres estados siempre**: cargando, error y vacío. Un error de red nunca se muestra como lista vacía.
- **Navegación**: `Link` y `useRouter` de `@/router/navigation`. Un `<a href="/…">` recarga la página y ESLint lo rechaza.
- **Rutas con hijas**: el archivo padre es un layout y necesita `<Outlet />`; la página va en `index.tsx`.
- **Protección**: una vez, en el layout de la sección.

## Interfaz

- Chakra v3 con tokens semánticos; consultar el MCP `chakra-ui` antes de usar un componente. Tailwind está instalado,
  pero no se usa en código nuevo.
- Portal pensado para el teléfono, con controles de 44 px como mínimo. Admin pensado para escritorio.
- Español rioplatense con voseo. Los segmentos de URL conviven en español e inglés: seguir los de la sección.
- WCAG 2.1 AA: `jest-axe` en tests y reglas de accesibilidad en ESLint.
- Si el archivo figura en `odd/elyx/design/sync.json`, actualizar su diseño (skill `elyx-design-sync`).
