# gen-ui

A canvas for building graphs with an AI agent. It is a Next.js + shadcn/ui monorepo with the same layout as sing-k-bird.

## Getting started

Run `pnpm install && pnpm dev`, then open http://localhost:3000.

## Layout

- `apps/web`: the Next.js app. The board lives in `apps/web/app`.
- `packages/ui`: the design system: tokens in `src/styles/globals.css` and shadcn components.
- `packages/shared`: shared types and mock data.
- `packages/eslint-config`, `packages/typescript-config`: shared tooling config.
- `design-system`: reference cards for the UI primitives.

The agent backend is a mock: `apps/web/app/actions.ts` returns a canned reply.

## Using components

```tsx
import { Button } from "@workspace/ui/components/button"
```

To add a shadcn component, run this from the repo root:

```bash
pnpm dlx shadcn@latest add tooltip -c apps/web
```
