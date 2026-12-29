---
paths:
  - "frontend/src/**/*.ts"
  - "frontend/src/**/*.tsx"
---

# React and TanStack Router rules

Sources: [Introducing React Best Practices](https://vercel.com/blog/introducing-react-best-practices) and [vercel-labs/agent-skills `react-best-practices`](https://github.com/vercel-labs/agent-skills/tree/main/skills/react-best-practices). The full guide (70 rules with code) is installed as the `vercel-react-best-practices` skill in `.claude/skills/`; load it for performance work and reviews. This file lists the rules that apply to this codebase and how they map to it. `AGENTS.md` wins where they differ.

The app is a client-rendered Vite SPA. Routes live in `frontend/src/routes/` (`createFileRoute`); shared navigation helpers in `src/router/navigation.tsx` accept only paths of the generated route tree (`AppHref`).

## How data reaches a component

Data is fetched on the client: a component or a `modules/<feature>/hooks/use*.ts` hook calls `modules/<feature>/service.ts`, which calls `apiFetch`/`authorizedFetch` in `lib/api.ts` (cookies and session refresh live there).

| Don't | Do instead | Why |
|---|---|---|
| Call `fetch()` from a component or hook | Add a function to the feature's `service.ts` and call it | One place for URLs, auth and error mapping (`ApiError`) |
| Add a new service or type file under `src/services/` or `src/types/` | `modules/<feature>/service.ts` and `modules/<feature>/types.ts`. The files in `src/services/` and `src/types/` are older; do not move them in passing | One place per feature; PR #114 had to patch services in both trees |
| Interpolate a value into an API path with a plain template literal (`` `/products/${id}` ``) | The `apiPath` tag from `lib/api.ts`: `` apiPath`/orders/${orderId}/payment` ``. Build query strings with `URLSearchParams` and append them after. `lib/apiPathUsage.test.ts` fails on an untagged `/${...}` or `=${...}` in a service (PR #114) | An id with `/`, `?` or `..` would change the request's path |
| Branch on `error.message` to tell backend errors apart | Branch on `ApiError.status`, or on a `code` field in `ApiError.payload` when the backend sends one; show `error.message` to the user. `StepReview.tsx` still compares the message with `order_window_closed` and `out_of_stock`, which the backend sends as bare codes; keep both sides in step if you touch them | The message is a Spanish sentence meant for people (`.claude/rules/fastapi.md`, "Errors") |
| Add SWR, React Query, server actions or server-side data fetching on your own | Ask the user first | Auth depends on the client-side session refresh in `lib/api.ts` |
| Compute or adjust prices in the browser | Call `POST /api/v1/pricing/preview` (or `/dual`) and show the server's values | `AGENTS.md` prohibition |
| Let a slow response overwrite a newer one | Use a `cancelled` flag in the effect cleanup, as in `modules/orders/hooks/useOrders.ts` | Typing in a search box fires several requests |
| Fire a request on every keystroke | `useDebounce` from `modules/shared/useDebounce` (250 ms in `useOrders`) | Fewer requests, no flicker |

## URLs, redirects and headers

| Don't | Do instead | Why |
|---|---|---|
| Navigate to a path read from the query string, storage or an API response (`?from=`) | `safeRedirectTarget` from `lib/portalRoutes.ts`: same origin only, with a fixed fallback (PR #114) | `?from=/\evil.com` and `/..//evil.com` sent users to another site |
| Render an external link from an API response (a payment `checkout_url`) after a suffix check (`host.endsWith(".mercadopago.com")`) or rebuild it from its parts | Parse it with `new URL`, require `https`, an exact host from a named allow-list, no user, password or port, and render `parsed.href` (`toTrustedCheckoutUrl` in `components/checkout/PaymentCard.tsx`, PR #114) | Suffix checks trust any subdomain, and the old list missed the real Argentine host, so the pay button never showed |
| Set security headers in the frontend code | OpenShip's edge sets them from `frontend/openship.json` (`docs/specs/security.md` §18). No CSP until its own story (P17, PR #113) | A static SPA cannot send response headers |

## Waterfalls (critical)

| Don't | Do instead | Why |
|---|---|---|
| `await a(); await b();` when `b` does not need `a` | `const [x, y] = await Promise.all([a(), b()])` | Total time becomes the slowest call, not the sum |
| Await data before a branch that may not use it | Check cheap conditions first and await inside the branch that needs the value | Skips requests that are thrown away |
| A child that starts its own request only after the parent's finished, for data known up front | Start both requests in the parent (or the same hook) and pass results down | Nested loading spinners hide a waterfall |

## Bundle size (critical)

| Don't | Do instead | Why |
|---|---|---|
| Add new barrel files (`index.ts` that re-exports a folder) | Import from the file that defines it (`@/modules/budgets/service`) | Barrels pull whole folders into the bundle. `modules/onboarding/index.ts` predates this rule |
| Import heavy, rarely shown components statically (charts in `components/calc/DashboardCharts.tsx`, CSV import in `modules/imports/ImportDialogV2.tsx`, PDF preview) into a page's first render | `React.lazy` (or `import()` on demand) for new heavy components | The customer portal is opened on phones from a WhatsApp link; the first load must stay small (Lighthouse performance 0.8 in CI) |
| Load analytics or other third-party scripts during hydration | Load them after hydration | They compete with the page's own code |

## Client boundaries

| Don't | Do instead | Why |
|---|---|---|
| Put `"use client"` on a page or layout just because one child is interactive | Keep the page a server component when it needs no state; mark only the interactive component | Less JavaScript sent to the phone |
| Pass large objects across the server/client boundary | Pass only the fields the client component uses | Everything passed is serialized into the HTML |

## Re-renders

| Don't | Do instead | Why |
|---|---|---|
| `useEffect` + `setState` to compute a value from props or state | Derive it during render (`const loading = loadedKey !== requestKey` in `useOrders`) | One render instead of two, no stale frame |
| Parse `localStorage` or run expensive setup in `useState(expensive())` | `useState(() => expensive())` | Runs once, not on every render |
| `setCount(count + 1)` in callbacks | `setCount((c) => c + 1)` | Avoids stale closures and lets callbacks be stable |
| Define a component inside another component | Define it at module level | An inner component remounts on every render and loses its state |
| Wrap every value in `useMemo`/`useCallback` | Memoize only expensive computations or values passed to memoized children | Memoization has its own cost |
| Store in state what a ref or the URL can hold (scroll position, a timer id) | `useRef`, or search params for shareable filters | State changes re-render |

## Forms and types

- Forms use `react-hook-form` with `zodResolver` and the zod schema in `modules/<feature>/schema.ts`. Do not validate by hand in `onSubmit`.
- Keep the zod limits equal to the backend schema's (`max_length`, item counts, closed values), so the user sees the error before the request; the backend stays the authority (PR #119).
- A honeypot field is positioned off screen inside an `aria-hidden="true"` wrapper, with `tabIndex={-1}` and `autoComplete="off"`, never `display: none` (bots skip hidden fields). Test that it is not reachable by role or by Tab (`components/contact/LeadForm.tsx`, PR #117).
- Types for API payloads live in `modules/<feature>/types.ts`. No `any`; map raw responses with typed helpers as `modules/budgets/service.ts` does.
- UI copy is Spanish (es-AR); identifiers are English.

## Tests

- `vitest` + React Testing Library, test file next to the source (`Foo.tsx` → `Foo.test.tsx`). Query by role and label, not by class or test id when a role exists.
- Accessibility: `jest-axe` in component tests; the role-leak e2e is in `frontend/e2e/`.
- Security helpers (`apiPath`, `safeRedirectTarget`, `toTrustedCheckoutUrl`) are tested with a table of hostile inputs (`//x`, `/\x`, control characters, `javascript:`, `data:`, dot segments). Add the new case to the table when you find one.
- CI runs `npm audit --audit-level=high --omit=dev` (PR #113). Check it before adding a production dependency.

## Not adopted from the source

| Source rule | Repository choice | Reason |
|---|---|---|
| `client-swr-dedup` (SWR for client fetching) | Hooks with `useEffect` and the service layer | SWR is not a dependency; adding it is a separate decision |
| `server-cache-react`, `server-cache-lru`, `server-auth-actions`, `server-parallel-fetching` | Not applicable today | The app does not fetch data or run server actions on the server; it would change the auth design |
