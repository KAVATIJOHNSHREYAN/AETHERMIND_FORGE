from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.analysis import CodeAnalysisReport, FileAnalysis


class AnalysisRepository:
    """Data access layer for static code analysis reports and file findings."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_report_by_workspace(self, workspace_id: int) -> CodeAnalysisReport | None:
        stmt = select(CodeAnalysisReport).where(
            CodeAnalysisReport.workspace_id == workspace_id
        )
        return self.db.scalar(stmt)

    def save_report(self, report: CodeAnalysisReport) -> CodeAnalysisReport:
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def replace_file_analyses(self, report_id: int, items: list[FileAnalysis]) -> None:
        self.db.execute(delete(FileAnalysis).where(FileAnalysis.report_id == report_id))
        if items:
            self.db.add_all(items)
        self.db.commit()

    def list_file_analyses(
        self,
        report_id: int,
        *,
        sort_by: str = "complexity",
    ) -> list[FileAnalysis]:
        order_col = (
            FileAnalysis.cyclomatic_complexity.desc()
            if sort_by == "complexity"
            else FileAnalysis.maintainability_index.asc()
        )
        stmt = select(FileAnalysis).where(FileAnalysis.report_id == report_id).order_by(order_col)
        return list(self.db.scalars(stmt).all())

    def get_file_analysis(self, file_analysis_id: int, report_id: int) -> FileAnalysis | None:
        stmt = select(FileAnalysis).where(
            FileAnalysis.id == file_analysis_id,
            FileAnalysis.report_id == report_id,
        )
        return self.db.scalar(stmt)
