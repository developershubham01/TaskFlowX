# TaskFlowX Accessibility

- **Semantic Landmarks & Roles**: `<main>`, `<aside>`, `<nav aria-label="...">`, `role="dialog"`, `role="alert"`, `role="log"`, and `aria-live="polite"` status regions.
- **Not Color-Only**: `StatusBadge` pairs status colors with explicit text labels, distinct icons, and `aria-label="Status: ..."`.
- **Keyboard Navigation**: Focusable controls with `:focus-visible` `2px solid #6366F1` outlines, keyboard-accessible `+` add buttons on Task Library items (in addition to drag-and-drop), and labeled form inputs.
- **Reduced Motion**: `@media (prefers-reduced-motion: reduce)` disables non-essential animations.
- **XSS Prevention**: Log lines and JSON payloads are rendered strictly as plain text.
