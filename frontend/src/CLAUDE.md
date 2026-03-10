# Frontend Zone — CLAUDE.md

> **362 files · ~1,021K tokens** — Next.js 15 App Router, React 18, TypeScript, Tailwind.

## Structure

```
frontend/src/
├── app/             # 48 page.tsx files (App Router), layouts, loading states
├── components/      # ~30+ components + subdirs: ui/, charts/, analysis/, dashboard/, landing/, admin/
├── contexts/        # React contexts (auth, theme, etc.)
├── hooks/           # 12 custom hooks (useAuth, useWebSocket, useStreaming, useFocusTrap, etc.)
├── lib/             # api.ts (37 namespace objects), i18n.ts, utils.ts, validation.ts, sentry.ts
├── test-utils/      # Test helpers
└── types/           # api.ts (190+ typed exports, zero `any` in production)
```

## Critical Files

| File | Purpose | Size |
|------|---------|------|
| `types/api.ts` | **190+ typed exports** — mirrors backend Pydantic schemas | 2,712 lines |
| `lib/api.ts` | **37 API namespace objects** — all HTTP calls go through here | Large |
| `components/AuthenticatedLayout.tsx` | Main app shell — sidebar, topbar, page transitions | Core |
| `components/DashboardSidebar.tsx` | Navigation sidebar | Core |

## Design System — "The Mercury Shift" v2.0

- **Colors**: HSL CSS vars — `--primary: 293 91% 28%` (Royal Aubergine `#720886`)
- **Fonts**: Inter (body), Montserrat (headings), JetBrains Mono (code)
- **Tokens**: `bg-background`, `text-foreground`, `bg-card`, `border-border`, `text-muted-foreground`
- **Dark mode**: `darkMode: "class"` toggled via `ThemeToggle`
- **Animations**: framer-motion via `PageTransition`, `StaggerContainer`, `AnimatedCard`

## Import Pattern

```typescript
// Always use @ alias (tsconfig paths)
import { portfolioApi, tradingApi } from '@/lib/api';
import type { PortfolioResponse } from '@/types/api';
import { useAuth } from '@/hooks/useAuth';
import { toast } from 'sonner';
```

## API Client

All HTTP calls go through `lib/api.ts` using 37 namespace objects. **Never use raw `fetch` or `axios`.**

```typescript
// ✅ Correct
const data = await portfolioApi.getPortfolios();

// ❌ Wrong — never bypass apiClient
const data = await fetch('/api/v1/portfolios');
```

## Animation System

`AuthenticatedLayout` wraps all pages in `<PageTransition>`. Available animation components:
- `PageTransition` — fade+slide on page load
- `StaggerContainer` / `StaggerItem` — sequential list reveals
- `FadeIn` — configurable delay/duration
- `SlideIn` — directional with configurable distance
- `AnimatedCard` — hover lift + tap scale

## Rules

- **Zero `any`** in production code — all types from `types/api.ts`.
- **Use `??` not `||`** for numeric fields (nullish coalescing).
- **Guard `.toFixed()`/`.toLocaleString()`**: `Number(v) || 0` before calling.
- **Use semantic tokens** (`bg-background`, not `bg-white`/`bg-gray-*`).
- **Output mode is `export`** — no SSR, no API routes in Next.js.
- **`trailingSlash: true`** — required for static hosting.
- **Test with Jest** (2,382 tests, 73 suites). Run: `npm test`.

## Known Gotcha

Session expiry serves raw RSC flight data when URL mismatch `/login` vs `/login/`. Fixed with 3 layers: API client trailing slash + Nginx 301 redirect + inline 401 catch.
