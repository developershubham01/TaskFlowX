# TaskFlowX Custom DAG Engine

The TaskFlowX DAG engine (`backend/app/scheduler/dag.py`) is a pure-Python $O(V + E)$ execution graph evaluator.

## Capabilities
- **Adjacency & Reverse Adjacency Lists**: $O(V + E)$ construction from `WorkflowDagDefinition` (`children`, `parents`, `in_degree`).
- **Kahn's Topological Sort**: Validates acyclicity and computes deterministic `topo_order` in $O(V + E)$.
- **Root & Layer Discovery**: `root_nodes()` identifies zero-in-degree tasks; `execution_layers()` groups parallel-eligible tasks into topological waves.
- **Disconnected Components**: `disconnected_components()` identifies independent subgraphs so failure in one component never blocks unrelated components.
- **All-Success Join & Failure Skip**: `eligible_tasks()` releases a `PENDING` node only when all upstream parents are `SUCCEEDED`; `unresolvable_tasks()` marks downstream `PENDING` nodes `SKIPPED` when any upstream parent is `FAILED`, `SKIPPED`, or `CANCELLED`.

## Diamond DAG Execution

```mermaid
flowchart TD
  A["generate_data (HIGH)"] --> B["validate_records (NORMAL)"]
  A --> C["transform_records (NORMAL)"]
  B --> D["aggregate_store (NORMAL)"]
  C --> D
  D --> E["generate_report (LOW)"]
```
