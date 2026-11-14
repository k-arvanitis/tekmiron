"""The Celery app: the API sends ingestion jobs to it, the worker runs them."""

from celery import Celery

from ai_learning_project.config import INGEST_VISIBILITY_TIMEOUT_S, REDIS_URL

app = Celery("ingest", broker=REDIS_URL)
app.conf.update(
    task_acks_late=True,  # a job leaves the queue only when it finishes
    task_reject_on_worker_lost=True,  # so a job whose worker died runs again
    worker_prefetch_multiplier=1,  # take one job at a time
    # Redis hands a job to another worker if it is not finished after this long.
    broker_transport_options={"visibility_timeout": INGEST_VISIBILITY_TIMEOUT_S},
)
