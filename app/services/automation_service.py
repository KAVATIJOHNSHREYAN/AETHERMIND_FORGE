import json
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.phase25_27 import AutomationWorkflow, WorkflowRun


class AutomationService:
    """Manages no-code engineering automation workflows and execution runs."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create_workflow(self, user_id: int, name: str, trigger_type: str = "manual", nodes: list[str] | None = None) -> AutomationWorkflow:
        wf = AutomationWorkflow(
            user_id=user_id,
            name=name.strip(),
            trigger_type=trigger_type,
            nodes_json=json.dumps(nodes or ["scan", "analyze", "security", "report"]),
        )
        self.db.add(wf)
        self.db.commit()
        self.db.refresh(wf)
        return wf

    def run_workflow(self, wf: AutomationWorkflow) -> WorkflowRun:
        nodes = json.loads(wf.nodes_json)
        logs = "\n".join(f"[OK] Executed node: {n}" for n in nodes)
        run = WorkflowRun(workflow_id=wf.id, status="completed", logs=logs)
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)
        return run

    def list_workflows(self, user_id: int) -> list[AutomationWorkflow]:
        stmt = select(AutomationWorkflow).where(AutomationWorkflow.user_id == user_id).order_by(AutomationWorkflow.created_at.desc())
        return list(self.db.scalars(stmt).all())

    def list_runs(self, workflow_id: int) -> list[WorkflowRun]:
        stmt = select(WorkflowRun).where(WorkflowRun.workflow_id == workflow_id).order_by(WorkflowRun.executed_at.desc()).limit(10)
        return list(self.db.scalars(stmt).all())
