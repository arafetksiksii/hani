# Hani web

Next.js app for Hani: chat with streamed replies, and the memory page where a learner reads, corrects and undoes what Hani remembers.

```bash
cp .env.example .env.local   # leave AUTH0_* empty for the development sign-in
pnpm install
pnpm dev                     # http://localhost:5000, with the API running on NEXT_PUBLIC_API_URL
pnpm lint && pnpm exec tsc --noEmit && pnpm test && pnpm build
```

The browser calls the API through `/api` on this app (a rewrite in `next.config.ts`), so the API needs no CORS entry for it.
