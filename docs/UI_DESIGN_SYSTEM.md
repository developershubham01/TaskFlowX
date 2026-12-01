# TaskFlowX UI Design System

TaskFlowX uses CSS custom properties (`frontend/src/styles.css`) paired with Tailwind CSS v4 `@theme` tokens to support dark and light modes with accessible contrast.

## Color Tokens

| Token | Dark Mode (`html.dark`) | Light Mode (`html.light`) | Purpose |
|---|---|---|---|
| `--tfx-bg-base` | `#09090B` | `#F8FAFC` | Application canvas |
| `--tfx-bg-surface` | `#18181B` | `#FFFFFF` | Cards, panels, sidebar |
| `--tfx-bg-elevated` | `#27272A` | `#F1F5F9` | Hover & secondary surfaces |
| `--tfx-text-primary` | `#FAFAFA` | `#18181B` | Primary headings & body |
| `--tfx-text-secondary` | `#A1A1AA` | `#52525B` | Labels & metadata |
| `--color-accent` | `#6366F1` | `#6366F1` | Primary interactive accent |
| `--color-accent-secondary` | `#8B5CF6` | `#8B5CF6` | Secondary DAG edges & highlights |
| `--color-success` | `#22C55E` | `#22C55E` | `SUCCEEDED` / `ONLINE` |
| `--color-warning` | `#F59E0B` | `#F59E0B` | `RUNNING` / `BUSY` |
| `--color-error` | `#EF4444` | `#EF4444` | `FAILED` / `OFFLINE` |

## Accessibility & Motion

- All status indicators (`StatusBadge.tsx`) pair color with explicit text labels, icons, and `aria-label` attributes.
- Focus rings use `:focus-visible` (`2px solid #6366F1`).
- `@media (prefers-reduced-motion: reduce)` disables non-essential animations.
