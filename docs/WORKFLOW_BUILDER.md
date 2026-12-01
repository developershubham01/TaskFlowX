# TaskFlowX Visual Workflow Builder

The Visual Workflow Builder (`frontend/src/pages/WorkflowBuilderPage.tsx`) uses `@xyflow/react` and `dagre` in a three-panel layout.

## Builder Lifecycle

```mermaid
flowchart LR
    LIB["Left Panel: Task Library\n(GET /api/v1/task-types)"] -->|"Drag & Drop / Click +"| CANVAS["Center: React Flow Canvas\n(Nodes, Edges, MiniMap, Auto Layout)"]
    CANVAS -->|"Select Node"| INSP["Right Panel: Inspector\n(Schema Form + JSON + Retries)"]
    CANVAS -->|"Client Kahn Sort"| VAL{"Valid DAG?"}
    VAL -->|No| WARN["Inline Error Banner"]
    VAL -->|Yes| SAVE["Save Draft\n(PATCH /workflows/{id} + lock_version)"]
    SAVE -->|"HTTP 409"| RELOAD["Conflict Banner -> Reload"]
    SAVE --> PUB["Publish Immutable Version\n(POST /workflows/{id}/publish)"]
    PUB --> RUN["Trigger Run\n(POST /workflows/{id}/runs + Idempotency-Key)"]
```

## Capabilities

- **Task Library**: Categorized registered tasks fetched from `GET /api/v1/task-types` with search and drag-and-drop or click-to-add.
- **Canvas**: Directed edges with cycle/self-edge prevention, Undo/Redo stack, node duplication, node/edge deletion, `dagre` auto-layout, zoom/pan/MiniMap, and read-only inspection for published versions (`?version=<id>`).
- **Persistence**: Node `{ x, y }` coordinates are persisted in `draft_definition` and `definition_snapshot` JSONB via `TaskNodeInput.position`.
