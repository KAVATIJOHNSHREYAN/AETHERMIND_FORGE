import ast
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from sqlalchemy.orm import Session

from app.models.analysis import CodeAnalysisReport, FileAnalysis
from app.models.indexed_file import IndexedFile
from app.models.workspace import Workspace
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.file_index_repository import FileIndexRepository

SUPPORTED_LANGUAGES = {"Python", "JavaScript", "TypeScript", "HTML", "CSS", "SQL"}
SNAKE_CASE_RE = re.compile(r"^_?[a-z][a-z0-9_]*$")
PASCAL_CASE_RE = re.compile(r"^_?[A-Z][a-zA-Z0-9]*$")
JS_FUNC_RE = re.compile(r"\b(?:function\s+[a-zA-Z0-9_]+|const\s+[a-zA-Z0-9_]+\s*=\s*(?:async\s*)?\()")
JS_CLASS_RE = re.compile(r"\bclass\s+[A-Z][a-zA-Z0-9_]*")
JS_BRANCH_RE = re.compile(r"\b(?:if|else if|for|while|case|catch)\b|&&|\|\|")


def _calc_maintainability(loc: int, complexity: int) -> float:
    """Compute a 0-100 Maintainability Index."""
    safe_loc = max(loc, 1)
    raw = 171.0 - 5.2 * math.log(safe_loc) - 0.23 * complexity - 16.2 * math.log(safe_loc)
    normalized = max(0.0, min(100.0, (raw * 100.0) / 171.0))
    return round(normalized, 1)


def _analyze_python(source: str) -> dict:
    """Parse Python source with ast (no execution) and extract metrics & issues."""
    tree = ast.parse(source)
    issues: list[dict] = []

    functions = 0
    classes = 0
    methods = 0
    complexity = 1
    doc_targets = 0
    doc_present = 0
    inheritance: list[str] = []

    # Check module docstring
    doc_targets += 1
    if ast.get_docstring(tree):
        doc_present += 1

    imported_names: set[str] = set()
    used_names: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.With, ast.AsyncWith, ast.IfExp)):
            complexity += 1
        elif isinstance(node, ast.BoolOp):
            complexity += max(1, len(node.values) - 1)
        elif isinstance(node, ast.comprehension):
            complexity += 1 + len(node.ifs)

        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    imported_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Name):
            used_names.add(node.id)

        if isinstance(node, ast.ClassDef):
            classes += 1
            doc_targets += 1
            if ast.get_docstring(node):
                doc_present += 1
            if not PASCAL_CASE_RE.match(node.name):
                issues.append({"type": "naming", "severity": "low", "message": f"Class '{node.name}' should use PascalCase."})
            for base in node.bases:
                if isinstance(base, ast.Name):
                    inheritance.append(f"{node.name} -> {base.id}")
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    methods += 1

        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions += 1
            doc_targets += 1
            if ast.get_docstring(node):
                doc_present += 1
            if not SNAKE_CASE_RE.match(node.name) and not (node.name.startswith("__") and node.name.endswith("__")):
                issues.append({"type": "naming", "severity": "low", "message": f"Function '{node.name}' should use snake_case."})

            # Dead code check: statements after return/raise
            for idx, stmt in enumerate(node.body[:-1]):
                if isinstance(stmt, (ast.Return, ast.Raise)):
                    issues.append({"type": "dead_code", "severity": "medium", "message": f"Unreachable code after return/raise in '{node.name}'."})
                    break

    unused = sorted(imported_names - used_names)
    for name in unused:
        issues.append({"type": "unused_import", "severity": "medium", "message": f"Unused import '{name}'."})

    # Duplicate non-trivial lines
    lines = [ln.strip() for ln in source.splitlines() if len(ln.strip()) > 20]
    seen: set[str] = set()
    dup_count = 0
    for ln in lines:
        if ln in seen:
            dup_count += 1
        seen.add(ln)
    if dup_count >= 3:
        issues.append({"type": "duplication", "severity": "low", "message": f"Detected {dup_count} repeated code lines."})

    doc_pct = round((doc_present / doc_targets) * 100.0, 1) if doc_targets else 100.0
    loc = len(source.splitlines())
    mi = _calc_maintainability(loc, complexity)

    return {
        "function_count": functions,
        "class_count": classes,
        "method_count": methods,
        "cyclomatic_complexity": complexity,
        "maintainability_index": mi,
        "doc_coverage_pct": doc_pct,
        "issues": issues,
        "metrics": {"inheritance": inheritance[:20], "unused_imports": unused[:20]},
    }


def _analyze_generic(source: str, language: str) -> dict:
    """Heuristic static analysis for JS/TS and other supported languages."""
    loc = len(source.splitlines())
    functions = len(JS_FUNC_RE.findall(source)) if language in {"JavaScript", "TypeScript"} else 0
    classes = len(JS_CLASS_RE.findall(source)) if language in {"JavaScript", "TypeScript"} else 0
    complexity = 1 + (len(JS_BRANCH_RE.findall(source)) if language in {"JavaScript", "TypeScript"} else 0)
    mi = _calc_maintainability(loc, complexity)
    return {
        "function_count": functions,
        "class_count": classes,
        "method_count": 0,
        "cyclomatic_complexity": complexity,
        "maintainability_index": mi,
        "doc_coverage_pct": 0.0,
        "issues": [],
        "metrics": {},
    }


class StaticAnalysisService:
    """Executes non-destructive static code analysis across indexed workspace files."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.analysis_repo = AnalysisRepository(db)
        self.index_repo = FileIndexRepository(db)

    def analyze_workspace(self, workspace: Workspace) -> CodeAnalysisReport:
        report = self.analysis_repo.get_report_by_workspace(workspace.id)
        if not report:
            report = CodeAnalysisReport(workspace_id=workspace.id, status="running")
        else:
            report.status = "running"
        report = self.analysis_repo.save_report(report)

        indexed_files: list[IndexedFile] = self.index_repo.list_for_workspace(workspace.id, limit=2000)
        root = Path(workspace.local_path)

        file_analyses: list[FileAnalysis] = []
        total_funcs = 0
        total_classes = 0
        total_complexity = 0
        total_mi = 0.0
        total_doc = 0.0
        total_issues = 0
        issue_breakdown = {"unused_import": 0, "naming": 0, "dead_code": 0, "duplication": 0, "parse_error": 0}

        for idx_file in indexed_files:
            if idx_file.language not in SUPPORTED_LANGUAGES:
                continue

            full_path = root / idx_file.relative_path
            if not full_path.exists():
                continue

            try:
                source = full_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            try:
                if idx_file.language == "Python":
                    res = _analyze_python(source)
                else:
                    res = _analyze_generic(source, idx_file.language)
            except SyntaxError as exc:
                res = {
                    "function_count": 0,
                    "class_count": 0,
                    "method_count": 0,
                    "cyclomatic_complexity": 1,
                    "maintainability_index": 50.0,
                    "doc_coverage_pct": 0.0,
                    "issues": [{"type": "parse_error", "severity": "high", "message": f"SyntaxError: {exc.msg}"}],
                    "metrics": {},
                }

            for iss in res["issues"]:
                t = iss.get("type", "other")
                if t in issue_breakdown:
                    issue_breakdown[t] += 1

            total_funcs += res["function_count"]
            total_classes += res["class_count"]
            total_complexity += res["cyclomatic_complexity"]
            total_mi += res["maintainability_index"]
            total_doc += res["doc_coverage_pct"]
            total_issues += len(res["issues"])

            file_analyses.append(
                FileAnalysis(
                    report_id=report.id,
                    indexed_file_id=idx_file.id,
                    relative_path=idx_file.relative_path,
                    language=idx_file.language,
                    function_count=res["function_count"],
                    class_count=res["class_count"],
                    method_count=res["method_count"],
                    cyclomatic_complexity=res["cyclomatic_complexity"],
                    maintainability_index=res["maintainability_index"],
                    doc_coverage_pct=res["doc_coverage_pct"],
                    issues_json=json.dumps(res["issues"]),
                    metrics_json=json.dumps(res["metrics"]),
                )
            )

        count = len(file_analyses)
        avg_complexity = round(total_complexity / count, 2) if count else 1.0
        avg_mi = round(total_mi / count, 1) if count else 100.0
        avg_doc = round(total_doc / count, 1) if count else 0.0
        penalty = min(40.0, total_issues * 1.5)
        quality_score = round(max(0.0, min(100.0, avg_mi - penalty * 0.5 + avg_doc * 0.1)), 1)

        report.status = "completed"
        report.files_analyzed = count
        report.total_functions = total_funcs
        report.total_classes = total_classes
        report.avg_complexity = avg_complexity
        report.maintainability_index = avg_mi
        report.doc_coverage_pct = avg_doc
        report.quality_score = quality_score
        report.total_issues = total_issues
        report.summary_json = json.dumps(issue_breakdown)
        report.analyzed_at = datetime.now(timezone.utc)

        self.analysis_repo.save_report(report)
        self.analysis_repo.replace_file_analyses(report.id, file_analyses)
        return report
