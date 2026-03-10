# ADR-003: Static Export for Frontend Hosting

**Date:** August 2025
**Status:** Accepted

## Context

The frontend is built with Next.js 15, which supports multiple rendering strategies:
- **SSR** (Server-Side Rendering) — requires a Node.js server in production
- **SSG/ISR** (Static Site Generation / Incremental Static Regeneration) — requires Node.js for ISR
- **Static Export** (`output: "export"`) — generates pure HTML/CSS/JS, deployable anywhere

Our hosting constraint: **Hostinger VPS** running the Python API, with Nginx serving static files. We do not have a separate Node.js runtime in production.

## Decision

Use `output: "export"` in `next.config.js` to generate a fully static frontend.

## Consequences

### Positive
- Zero Node.js runtime needed in production — Nginx serves static files directly
- Simple deploy: `npm run build` → copy `out/` to `/var/www/html`
- Extremely fast page loads (all pages pre-rendered, served from CDN/Nginx)
- No Node.js server to maintain, monitor, or scale

### Negative
- **No SSR at runtime** — all pages are client-rendered after initial HTML shell
- **No API routes** in Next.js — all API calls go to the FastAPI backend
- **No ISR** — content changes require a full rebuild and redeploy
- Server components only run at build time, not on request

### Mitigations
- Code splitting via `next/dynamic` reduces initial bundle size
- Error boundaries (`error.tsx`, `global-error.tsx`) handle client-side failures
- Loading states (`loading.tsx`) provide instant UI feedback
- The FastAPI API handles all dynamic data — the frontend is purely a presentation layer
- Could migrate to Vercel or a Node.js host later if SSR becomes critical
