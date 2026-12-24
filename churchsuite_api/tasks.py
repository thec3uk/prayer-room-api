# Celery's autodiscover_tasks() only imports tasks.py modules; importing the
# task here registers it with workers.
from .moderators import sync_all_moderators  # noqa: F401
