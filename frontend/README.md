This is a [Next.js](https://nextjs.org) project bootstrapped with [`create-next-app`](https://nextjs.org/docs/app/api-reference/cli/create-next-app).

## Getting Started

First, run the development server:

```bash
npm run dev
# or
yarn dev
# or
pnpm dev
# or
bun dev
```

Open [http://localhost:3000](http://localhost:3000) with your browser to see the result.

You can start editing the page by modifying `app/page.tsx`. The page auto-updates as you edit the file.

This project uses [`next/font`](https://nextjs.org/docs/app/building-your-application/optimizing/fonts) to automatically optimize and load [Geist](https://vercel.com/font), a new font family for Vercel.

## Environment variables

| Variable | Where | What |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | all | API base URL. Default `http://localhost:8000/api/v1`. |
| `NEXT_PUBLIC_MEDIA_BASE_URL` | all | Base URL of product photos, the same value as the backend's `MEDIA_PUBLIC_BASE_URL` (in production, the public domain of the Garage bucket). The image optimizer only fetches `<base>/products/**` from that origin. It must be a single exact host (no `*`), with no user or password, and `https` in production. Default `http://localhost:8000/media`: a production build without it warns, and an Amplify build fails. |
| `NEXT_IMAGES_ALLOW_LOCAL_IP` | dev only | Set to `1` so the image optimizer can fetch photos from the API on `localhost`. Never set it in production: it opens the optimizer to private network addresses. |

Both image variables are read by `next.config.ts` when the app is built or started (see `src/lib/imageConfig.ts`).

The Garage access key and secret belong only to the backend's environment. The frontend never needs them: never put them in a `NEXT_PUBLIC_*` variable, because those end up in the browser bundle.

## Learn More

To learn more about Next.js, take a look at the following resources:

- [Next.js Documentation](https://nextjs.org/docs) - learn about Next.js features and API.
- [Learn Next.js](https://nextjs.org/learn) - an interactive Next.js tutorial.

You can check out [the Next.js GitHub repository](https://github.com/vercel/next.js) - your feedback and contributions are welcome!

## Deploy on Vercel

The easiest way to deploy your Next.js app is to use the [Vercel Platform](https://vercel.com/new?utm_medium=default-template&filter=next.js&utm_source=create-next-app&utm_campaign=create-next-app-readme) from the creators of Next.js.

Check out our [Next.js deployment documentation](https://nextjs.org/docs/app/building-your-application/deploying) for more details.
