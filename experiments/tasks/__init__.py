from experiments.tasks.base import Task
from experiments.tasks.task_health_endpoint import TASK as HEALTH_ENDPOINT
from experiments.tasks.task_shared_file_conflict import TASK as SHARED_FILE_CONFLICT
from experiments.tasks.task_two_endpoints import TASK as TWO_ENDPOINTS

ALL_TASKS: tuple[Task, ...] = (HEALTH_ENDPOINT, TWO_ENDPOINTS, SHARED_FILE_CONFLICT)

__all__ = ["Task", "ALL_TASKS", "HEALTH_ENDPOINT", "TWO_ENDPOINTS", "SHARED_FILE_CONFLICT"]
