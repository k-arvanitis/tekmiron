"""The Celery app must not lose or hoard jobs: ack after the job, take one at a time."""

from ai_learning_project.celery_app import app


def test_jobs_are_acknowledged_after_they_finish_and_taken_one_at_a_time():
    assert app.conf.task_acks_late is True
    assert app.conf.task_reject_on_worker_lost is True
    assert app.conf.worker_prefetch_multiplier == 1
