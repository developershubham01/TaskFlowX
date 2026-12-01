"""Built-in registered task packages."""

from app.worker.registry import TaskRegistry
from app.worker.tasks.analytics import register_analytics_tasks
from app.worker.tasks.demo import register_demo_tasks
from app.worker.tasks.etl import register_etl_tasks


def register_builtin_tasks(registry: TaskRegistry) -> None:
    register_etl_tasks(registry)
    register_demo_tasks(registry)
    register_analytics_tasks(registry)
