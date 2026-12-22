from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.phase19_21 import BackgroundJob


class JobQueueService:
    """Manages asynchronous background jobs, retries, and status tracking."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def enqueue(self, user_id: int, task_name: str) -> BackgroundJob:
        job = BackgroundJob(user_id=user_id, task_name=task_name, status="queued")
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def mark_completed(self, job: BackgroundJob, summary: str) -> BackgroundJob:
        job.status = "completed"
        job.result_summary = summary
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def list_jobs(self, user_id: int) -> list[BackgroundJob]:
        stmt = (
            select(BackgroundJob)
            .where(BackgroundJob.user_id == user_id)
            .order_by(BackgroundJob.created_at.desc())
            .limit(30)
        )
        return list(self.db.scalars(stmt).all())
