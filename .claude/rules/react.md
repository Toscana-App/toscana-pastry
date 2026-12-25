---
paths:
  - "frontend/src/**/*.ts"
  - "frontend/src/**/*.tsx"
---

# React and Next.js rules

Sources: [Introducing React Best Practices](https://vercel.com/blog/introducing-react-best-practices) and [vercel-labs/agent-skills `react-best-practices`](https://github.com/vercel-labs/agent-skills/tree/main/skills/react-best-practices). The full guide (70 rules with code) is installed as the `vercel-react-best-practices` skill in `.claude/skills/`; load it for performance work and reviews. This file lists the rules that apply to this codebase and how they map to it. `AGENTS.md` wins where they differ.

Before using a Next.js API, read the matching guide in `frontend/node_modules/next/dist/docs/` (Next 16.4 differs from older versions; see `frontend/AGENTS.md`).

## How data reaches a component

Data is fetched on the client: a component or a `modules/<feature>/hooks/use*.ts` hook calls `modules/<feature>/service.ts`, which calls `apiFetch`/`authorizedFetch` in `lib/api.ts` (cookies and session refresh live there).

| Don't | Do instead | Why |
|---|---|---|
| Call `fetch()` from a component or hook | Add a function to the feature's `service.ts` and call it | One place for URLs, auth and error mapping (`ApiError`) |
| Add SWR, React Query, server actions or server-side data fetching on your own | Ask the user first | Auth depends on the client-side session refresh in `lib/api.ts` |
| Compute or adjust prices in the browser | Call `POST /api/v1/pricing/preview` (or `/dual`) and show the server's values | `AGENTS.md` prohibition |
| Let a slow response overwrite a newer one | Use a `cancelled` flag in the effect cleanup, as in `modules/orders/hooks/useOrders.ts` | Typing in a search box fires several requests |
| Fire a request on every keystroke | `useDebounce` from `modules/shared/useDebounce` (250 ms in `useOrders`) | Fewer requests, no flicker |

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
| Import heavy, rarely shown components statically (charts in `components/calc/DashboardCharts.tsx`, CSV import in `modules/imports/ImportDialogV2.tsx`, PDF preview) into a page's first render | `next/dynamic` (or `import()` on demand) for new heavy components | The customer portal is opened on phones from a WhatsApp link; the first load must stay small (Lighthouse performance 0.8 in CI) |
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
- Types for API payloads live in `modules/<feature>/types.ts`. No `any`; map raw responses with typed helpers as `modules/budgets/service.ts` does.
- UI copy is Spanish (es-AR); identifiers are English.

## Tests

- `vitest` + React Testing Library, test file next to the source (`Foo.tsx` → `Foo.test.tsx`). Query by role and label, not by class or test id when a role exists.
- Accessibility: `jest-axe` in component tests; the role-leak e2e is in `frontend/e2e/`.

## Not adopted from the source

| Source rule | Repository choice | Reason |
|---|---|---|
| `client-swr-dedup` (SWR for client fetching) | Hooks with `useEffect` and the service layer | SWR is not a dependency; adding it is a separate decision |
| `server-cache-react`, `server-cache-lru`, `server-auth-actions`, `server-parallel-fetching` | Not applicable today | The app does not fetch data or run server actions on the server; it would change the auth design |
