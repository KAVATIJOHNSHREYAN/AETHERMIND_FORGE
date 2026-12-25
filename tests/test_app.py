import uuid
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_public_pages_render():
    for path in ["/", "/login", "/register"]:
        response = client.get(path)
        assert response.status_code == 200, f"Failed on {path}"
        assert "Aethermind Forge" in response.text


def test_protected_routes_redirect_when_unauthenticated():
    for path in ["/dashboard", "/repositories", "/analytics", "/settings", "/profile"]:
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 303, f"Expected redirect on {path}"
        assert "/login" in response.headers["location"]


def test_hero_stats_partial_and_static_assets():
    assert client.get("/api/v1/partials/hero-stats").status_code == 200
    assert client.get("/static/css/custom.css").status_code == 200
    assert client.get("/static/js/app.js").status_code == 200


def test_full_auth_lifecycle():
    unique = uuid.uuid4().hex[:8]
    email = f"dev_{unique}@example.com"
    username = f"dev_{unique}"
    password = "StrongPassword123!"

    with TestClient(app) as auth_client:
        # 1. Register
        reg = auth_client.post(
            "/register",
            data={
                "email": email,
                "username": username,
                "full_name": "Test Engineer",
                "password": password,
            },
            follow_redirects=False,
        )
        assert reg.status_code == 303
        assert reg.headers["location"] == "/dashboard"

        # 2. Access protected pages while authenticated
        for path in ["/dashboard", "/repositories", "/analytics", "/settings", "/profile"]:
            res = auth_client.get(path)
            assert res.status_code == 200, f"Authenticated access failed on {path}"
            assert username in res.text

        # 3. Update profile
        prof = auth_client.post(
            "/profile",
            data={"username": username, "full_name": "Updated Engineer"},
        )
        assert prof.status_code == 200
        assert "Profile updated successfully." in prof.text

        # 4. Logout
        out = auth_client.post("/logout", follow_redirects=False)
        assert out.status_code == 303
        assert out.headers["location"] == "/login"

        # 5. Protected route blocked after logout
        blocked = auth_client.get("/dashboard", follow_redirects=False)
        assert blocked.status_code == 303

        # 6. Invalid login rejected
        bad_login = auth_client.post(
            "/login",
            data={"email": email, "password": "WrongPassword"},
        )
        assert bad_login.status_code == 400
        assert "Invalid email or password." in bad_login.text

        # 7. Valid login succeeds
        good_login = auth_client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=False,
        )
        assert good_login.status_code == 303
        assert good_login.headers["location"] == "/dashboard"


def test_token_encryption_roundtrip():
    from app.core.security import decrypt_token, encrypt_token

    raw = "gho_super_secret_token_12345"
    encrypted = encrypt_token(raw)
    assert encrypted != raw
    assert decrypt_token(encrypted) == raw
    assert decrypt_token("invalid-token") is None


def test_repository_upsert_and_search():
    from app.db.session import SessionLocal
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.core.security import hash_password

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"gh_{unique}@example.com",
            username=f"gh_{unique}",
            full_name="GH User",
            hashed_password=hash_password("Password123!"),
        )
        repo_store = RepositoryRepository(db)
        sample = {
            "id": 999001,
            "name": f"forge-{unique}",
            "full_name": f"gh_{unique}/forge-{unique}",
            "owner": {"login": f"gh_{unique}"},
            "description": "Engineering intelligence",
            "html_url": f"https://github.com/gh_{unique}/forge-{unique}",
            "default_branch": "main",
            "language": "Python",
            "stargazers_count": 42,
            "forks_count": 5,
            "open_issues_count": 1,
            "private": False,
            "pushed_at": "2026-12-22T12:00:00Z",
        }
        repo1 = repo_store.upsert_from_github(user.id, sample)
        # Upsert again with updated stars -> no duplicate
        sample["stargazers_count"] = 50
        repo2 = repo_store.upsert_from_github(user.id, sample)
        assert repo1.id == repo2.id
        assert repo2.stars_count == 50

        items, total = repo_store.list_for_user(user.id, search="Python")
        assert total == 1
        assert items[0].full_name == sample["full_name"]
    finally:
        db.close()


def test_workspace_clone_branch_switch_and_cleanup(tmp_path):
    import subprocess
    from app.db.session import SessionLocal
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.workspace_service import WorkspaceService
    from app.core.security import hash_password

    # Create a local git repo to clone deterministically
    origin_dir = tmp_path / "origin_repo"
    origin_dir.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=origin_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=origin_dir, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=origin_dir, check=True)
    (origin_dir / "README.md").write_text("# Aethermind Test\n")
    subprocess.run(["git", "add", "."], cwd=origin_dir, check=True)
    subprocess.run(["git", "commit", "-m", "initial commit"], cwd=origin_dir, check=True, capture_output=True)
    subprocess.run(["git", "checkout", "-b", "feature"], cwd=origin_dir, check=True, capture_output=True)
    (origin_dir / "feature.txt").write_text("feature\n")
    subprocess.run(["git", "add", "."], cwd=origin_dir, check=True)
    subprocess.run(["git", "commit", "-m", "feature commit"], cwd=origin_dir, check=True, capture_output=True)
    subprocess.run(["git", "checkout", "main"], cwd=origin_dir, check=True, capture_output=True)

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"ws_{unique}@example.com",
            username=f"ws_{unique}",
            full_name="WS User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 888001,
                "name": f"ws-repo-{unique}",
                "full_name": f"ws_{unique}/ws-repo-{unique}",
                "owner": {"login": f"ws_{unique}"},
                "html_url": str(origin_dir),
                "default_branch": "main",
                "private": False,
            },
        )

        svc = WorkspaceService(db)
        ws = svc.clone_or_sync(user, repo, branch="main")
        assert ws.status == "ready"
        assert ws.active_branch == "main"
        assert ws.latest_commit_message == "initial commit"
        assert ws.size_bytes > 0

        # Duplicate clone should reuse the same workspace and switch branch
        ws2 = svc.clone_or_sync(user, repo, branch="feature")
        assert ws2.id == ws.id
        assert ws2.active_branch == "feature"
        assert ws2.latest_commit_message == "feature commit"

        # Cleanup
        from pathlib import Path
        ws_path = Path(ws2.local_path)
        assert ws_path.exists()
        svc.delete_workspace(ws2)
        assert not ws_path.exists()
    finally:
        db.close()


def test_scanner_exclusions_and_deduplication(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.file_index_repository import FileIndexRepository
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.scanner_service import ScannerService
    from app.core.security import hash_password

    ws_dir = tmp_path / "scan_ws"
    (ws_dir / "src").mkdir(parents=True)
    (ws_dir / "node_modules" / "pkg").mkdir(parents=True)
    (ws_dir / "__pycache__").mkdir(parents=True)
    (ws_dir / ".git").mkdir(parents=True)

    (ws_dir / "src" / "main.py").write_text("import os\ndef run():\n    return 1\n")
    (ws_dir / "node_modules" / "pkg" / "index.js").write_text("console.log('ignored');\n")
    (ws_dir / "__pycache__" / "main.cpython-312.pyc").write_bytes(b"\x00\x01")
    (ws_dir / ".git" / "HEAD").write_text("ref: refs/heads/main\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"scan_{unique}@example.com",
            username=f"scan_{unique}",
            full_name="Scan User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 777001,
                "name": f"scan-repo-{unique}",
                "full_name": f"scan_{unique}/scan-repo-{unique}",
                "owner": {"login": f"scan_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        scanner = ScannerService(db)
        count1 = scanner.scan_workspace(ws)
        count2 = scanner.scan_workspace(ws)  # Re-scan must not duplicate
        assert count1 == 1
        assert count2 == 1

        files = FileIndexRepository(db).list_for_workspace(ws.id)
        assert len(files) == 1
        assert files[0].relative_path == "src/main.py"
        assert files[0].language == "Python"
        assert files[0].line_count == 4
    finally:
        db.close()


def test_static_analysis_engine_and_deduplication(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.analysis_repository import AnalysisRepository
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.scanner_service import ScannerService
    from app.services.static_analysis_service import StaticAnalysisService
    from app.core.security import hash_password

    ws_dir = tmp_path / "analysis_ws"
    ws_dir.mkdir()
    (ws_dir / "app.py").write_text(
        '"""Sample module."""\n'
        "import sys\n"
        "def BadName(x):\n"
        "    if x > 0:\n"
        "        return x\n"
        "        x = 2\n"
        "    return 0\n"
    )
    (ws_dir / "broken.py").write_text("def broken(:\n    pass\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"ana_{unique}@example.com",
            username=f"ana_{unique}",
            full_name="Analyzer",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 666001,
                "name": f"ana-repo-{unique}",
                "full_name": f"ana_{unique}/ana-repo-{unique}",
                "owner": {"login": f"ana_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        svc = StaticAnalysisService(db)
        report1 = svc.analyze_workspace(ws)
        report2 = svc.analyze_workspace(ws)  # Re-run must not duplicate

        assert report1.id == report2.id
        assert report2.status == "completed"
        assert report2.files_analyzed == 2
        assert report2.total_issues >= 3  # unused import, naming, dead_code, parse_error

        file_items = AnalysisRepository(db).list_file_analyses(report2.id)
        assert len(file_items) == 2
    finally:
        db.close()


def test_architecture_discovery_and_circular_deps(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.architecture_service import ArchitectureService
    from app.services.scanner_service import ScannerService
    from app.core.security import hash_password

    ws_dir = tmp_path / "arch_ws"
    for d in ["routes", "services", "repositories", "models"]:
        (ws_dir / d).mkdir(parents=True)

    (ws_dir / "routes" / "api.py").write_text("from services import svc\n")
    (ws_dir / "services" / "svc.py").write_text("from repositories import repo\n")
    (ws_dir / "repositories" / "repo.py").write_text("from services import svc\nfrom models import item\n")
    (ws_dir / "models" / "item.py").write_text("class Item:\n    pass\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"arch_{unique}@example.com",
            username=f"arch_{unique}",
            full_name="Architect",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 555001,
                "name": f"arch-repo-{unique}",
                "full_name": f"arch_{unique}/arch-repo-{unique}",
                "owner": {"login": f"arch_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        report = ArchitectureService(db).discover(ws)
        assert report.detected_pattern == "Clean / Layered Architecture"
        assert report.confidence_score >= 90.0
        assert "flowchart LR" in report.mermaid_diagram
        assert "services" in report.circular_deps_json
    finally:
        db.close()


def test_security_intel_scan_and_history(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.scanner_service import ScannerService
    from app.services.security_intel_service import SecurityIntelService
    from app.core.security import hash_password

    ws_dir = tmp_path / "sec_ws"
    ws_dir.mkdir()
    (ws_dir / "requirements.txt").write_text("fastapi>=0.115.0\npyyaml>=6.0\n")
    (ws_dir / "config.py").write_text('API_KEY = "super_secret_prod_key_12345"\n')
    (ws_dir / "runner.py").write_text("def run(x):\n    return eval(x)\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"sec_{unique}@example.com",
            username=f"sec_{unique}",
            full_name="Sec Engineer",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 444001,
                "name": f"sec-repo-{unique}",
                "full_name": f"sec_{unique}/sec-repo-{unique}",
                "owner": {"login": f"sec_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        sec_svc = SecurityIntelService(db)
        r1 = sec_svc.scan_workspace(ws)
        r2 = sec_svc.scan_workspace(ws)

        assert r1.id != r2.id  # History preserved
        assert len(sec_svc.list_history(ws.id)) == 2
        assert r2.high_count >= 2  # Hardcoded secret + eval
        assert r2.medium_count >= 1  # pyyaml advisory
        assert r2.security_score < 100.0
        findings = sec_svc.list_findings(r2.id)
        assert len(findings) >= 3
    finally:
        db.close()


def test_ai_engineering_assistant_grounded_answers(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.ai_engineering_service import AIEngineeringService
    from app.services.architecture_service import ArchitectureService
    from app.services.scanner_service import ScannerService
    from app.services.security_intel_service import SecurityIntelService
    from app.services.static_analysis_service import StaticAnalysisService
    from app.core.security import hash_password

    ws_dir = tmp_path / "ai_ws"
    (ws_dir / "routes").mkdir(parents=True)
    (ws_dir / "services").mkdir(parents=True)
    (ws_dir / "routes" / "api.py").write_text("def handle(x):\n    if x:\n        return eval(x)\n    return 0\n")
    (ws_dir / "services" / "core.py").write_text("def process():\n    return True\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"ai_{unique}@example.com",
            username=f"ai_{unique}",
            full_name="AI User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 333001,
                "name": f"ai-repo-{unique}",
                "full_name": f"ai_{unique}/ai-repo-{unique}",
                "owner": {"login": f"ai_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        StaticAnalysisService(db).analyze_workspace(ws)
        ArchitectureService(db).discover(ws)
        SecurityIntelService(db).scan_workspace(ws)

        ai = AIEngineeringService(db)
        msg1 = ai.ask(user.id, ws, "How does the architecture work and where are security risks?")
        assert "Modular Monolith" in msg1.content or "Architecture Pattern" in msg1.content
        assert "Security Score" in msg1.content
        assert "routes/api.py" in msg1.references_json

        conv = ai.get_or_create_conversation(user.id, ws.id)
        msgs = ai.list_messages(conv.id)
        assert len(msgs) == 2
    finally:
        db.close()


def test_documentation_generation_versioning_and_export(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.documentation_service import DocumentationService
    from app.services.scanner_service import ScannerService
    from app.core.security import hash_password

    ws_dir = tmp_path / "doc_ws"
    (ws_dir / "app").mkdir(parents=True)
    (ws_dir / "app" / "main.py").write_text("def hello():\n    return 'hi'\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"doc_{unique}@example.com",
            username=f"doc_{unique}",
            full_name="Doc User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 222001,
                "name": f"doc-repo-{unique}",
                "full_name": f"doc_{unique}/doc-repo-{unique}",
                "owner": {"login": f"doc_{unique}"},
                "description": "Test documentation repo",
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        doc_svc = DocumentationService(db)
        v1 = doc_svc.generate(ws)
        v2 = doc_svc.generate(ws)

        assert v1.version_number == 1
        assert v2.version_number == 2
        assert len(doc_svc.list_versions(ws.id)) == 2
        assert f"doc_{unique}/doc-repo-{unique}" in v2.content_markdown

        doc_svc.save_edit(v2, "# Custom Title\nUpdated content")
        assert v2.content_markdown.startswith("# Custom Title")
        exported_html = doc_svc.export_html(v2)
        assert "<!DOCTYPE html>" in exported_html
        assert "Custom Title" in exported_html
    finally:
        db.close()


def test_engineering_health_score_determinism_and_comparison(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.architecture_service import ArchitectureService
    from app.services.health_score_service import HealthScoreService
    from app.services.scanner_service import ScannerService
    from app.services.static_analysis_service import StaticAnalysisService
    from app.core.security import hash_password

    ws_dir = tmp_path / "health_ws"
    (ws_dir / "app").mkdir(parents=True)
    (ws_dir / "tests").mkdir(parents=True)
    (ws_dir / "README.md").write_text("# Health Repo\n")
    (ws_dir / "app" / "main.py").write_text('"""Main."""\ndef ok():\n    return 1\n')
    (ws_dir / "tests" / "test_main.py").write_text("def test_ok():\n    assert True\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"hl_{unique}@example.com",
            username=f"hl_{unique}",
            full_name="Health User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 111001,
                "name": f"hl-repo-{unique}",
                "full_name": f"hl_{unique}/hl-repo-{unique}",
                "owner": {"login": f"hl_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        StaticAnalysisService(db).analyze_workspace(ws)
        ArchitectureService(db).discover(ws)

        health_svc = HealthScoreService(db)
        s1 = health_svc.compute_snapshot(ws)
        s2 = health_svc.compute_snapshot(ws)

        assert s1.overall_score == s2.overall_score  # Deterministic
        assert len(health_svc.list_history(ws.id)) == 2

        comps = health_svc.compare_user_workspaces(user.id)
        assert len(comps) == 1
        assert comps[0]["snapshot"].overall_score == s2.overall_score
    finally:
        db.close()


def test_refactoring_planner_priorities_and_history(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.refactoring_planner_service import RefactoringPlannerService
    from app.services.scanner_service import ScannerService
    from app.services.security_intel_service import SecurityIntelService
    from app.services.static_analysis_service import StaticAnalysisService
    from app.core.security import hash_password

    ws_dir = tmp_path / "ref_ws"
    ws_dir.mkdir()
    (ws_dir / "danger.py").write_text("def run(x):\n    return eval(x)\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"ref_{unique}@example.com",
            username=f"ref_{unique}",
            full_name="Ref User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 999002,
                "name": f"ref-repo-{unique}",
                "full_name": f"ref_{unique}/ref-repo-{unique}",
                "owner": {"login": f"ref_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        StaticAnalysisService(db).analyze_workspace(ws)
        SecurityIntelService(db).scan_workspace(ws)

        planner = RefactoringPlannerService(db)
        p1 = planner.generate_plan(ws)
        p2 = planner.generate_plan(ws)

        assert p1.version_number == 1
        assert p2.version_number == 2
        assert len(planner.list_plans(ws.id)) == 2

        items = planner.list_items(p2.id)
        assert len(items) >= 2
        assert items[0].priority == "P0"  # Security eval() comes first
        assert items[0].implementation_order == 1
    finally:
        db.close()


def test_api_discovery_and_safe_testing(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.api_discovery_service import APIDiscoveryService
    from app.services.scanner_service import ScannerService
    from app.core.security import hash_password

    ws_dir = tmp_path / "api_ws"
    ws_dir.mkdir()
    (ws_dir / "routes.py").write_text(
        "@router.get('/items/{item_id}', response_model=ItemOut)\n"
        "def get_item(item_id: int, current_user=None):\n"
        "    '''Fetch item.'''\n"
        "    return {}\n"
        "@router.websocket('/ws/live')\n"
        "async def ws_live():\n"
        "    pass\n"
    )
    (ws_dir / "server.js").write_text("app.post('/api/orders', (req, res) => {});\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"api_{unique}@example.com",
            username=f"api_{unique}",
            full_name="API User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 123001,
                "name": f"api-repo-{unique}",
                "full_name": f"api_{unique}/api-repo-{unique}",
                "owner": {"login": f"api_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        api_svc = APIDiscoveryService(db)
        report = api_svc.discover(ws)

        assert report.total_endpoints == 3
        assert report.rest_count == 2
        assert report.ws_count == 1

        get_eps = api_svc.list_endpoints(report.id, method="GET")
        assert len(get_eps) == 1
        assert get_eps[0].auth_required is True
        assert get_eps[0].response_schema == "ItemOut"

        # Unsafe scheme rejected
        blocked = api_svc.test_endpoint_safely("ftp://evil.com", "GET", "/test")
        assert blocked["status_code"] == 400
    finally:
        db.close()


def test_database_intel_and_ai_architect(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.ai_architect_service import AIArchitectService
    from app.services.db_intel_service import DatabaseIntelService
    from app.services.scanner_service import ScannerService
    from app.core.security import hash_password

    ws_dir = tmp_path / "db_arch_ws"
    (ws_dir / "models").mkdir(parents=True)
    (ws_dir / "models" / "schema.py").write_text(
        "class User:\n"
        "    __tablename__ = 'users'\n"
        "    id: int\n"
        "class Order:\n"
        "    __tablename__ = 'orders'\n"
        "    id: int\n"
        "    user_id: int = ForeignKey('users.id')\n"
    )

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"db_{unique}@example.com",
            username=f"db_{unique}",
            full_name="DB User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 246001,
                "name": f"db-repo-{unique}",
                "full_name": f"db_{unique}/db-repo-{unique}",
                "owner": {"login": f"db_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)
        db_report = DatabaseIntelService(db).discover(ws)
        assert db_report.orm_detected == "SQLAlchemy"
        assert db_report.total_tables == 2
        assert db_report.total_relationships == 1
        assert "erDiagram" in db_report.mermaid_erd

        arch_svc = AIArchitectService(db)
        p1 = arch_svc.create_evolution_plan(user.id, ws, "Add multi-tenant billing")
        p2 = arch_svc.create_evolution_plan(user.id, ws, "Split into microservices")
        assert p1.version_number == 1
        assert p2.version_number == 2
        assert len(arch_svc.list_plans(ws.id)) == 2
        assert "2 tables" in p2.strategy_markdown
    finally:
        db.close()


def test_phases_16_to_18_search_pr_and_reports(tmp_path):
    import subprocess
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.enterprise_report_service import EnterpriseReportService
    from app.services.pr_review_service import PRReviewService
    from app.services.scanner_service import ScannerService
    from app.services.semantic_search_service import SemanticSearchService
    from app.core.security import hash_password

    ws_dir = tmp_path / "p16_18_ws"
    ws_dir.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=ws_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=ws_dir, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=ws_dir, check=True)
    (ws_dir / "auth.py").write_text("def verify_jwt_token(token):\n    return True\n")
    subprocess.run(["git", "add", "."], cwd=ws_dir, check=True)
    subprocess.run(["git", "commit", "-m", "c1"], cwd=ws_dir, check=True, capture_output=True)
    (ws_dir / "pay.py").write_text("def charge(x):\n    return eval(x)\n")
    subprocess.run(["git", "add", "."], cwd=ws_dir, check=True)
    subprocess.run(["git", "commit", "-m", "c2"], cwd=ws_dir, check=True, capture_output=True)

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"p16_{unique}@example.com",
            username=f"p16_{unique}",
            full_name="P16 User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 369001,
                "name": f"p16-repo-{unique}",
                "full_name": f"p16_{unique}/p16-repo-{unique}",
                "owner": {"login": f"p16_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)

        # Phase 16: Semantic Search
        sem = SemanticSearchService(db)
        assert sem.build_index(ws) == 2
        hits = sem.search(ws.id, "Where is jwt token verified?")
        assert len(hits) >= 1
        assert hits[0]["relative_path"] == "auth.py"

        # Phase 17: PR Review
        pr = PRReviewService(db).review_diff(ws, "HEAD~1", "HEAD")
        assert pr.files_changed == 1
        assert pr.merge_readiness_score < 100.0  # eval() flagged

        # Phase 18: Enterprise Reporting
        rep_svc = EnterpriseReportService(db)
        rep = rep_svc.generate(ws)
        assert rep.version_number == 1
        assert "<!DOCTYPE html>" in rep_svc.export_html(rep)
    finally:
        db.close()


def test_phases_19_to_21_collaboration_jobs_and_ops():
    from app.db.session import SessionLocal
    from app.repositories.user_repository import UserRepository
    from app.services.collaboration_service import CollaborationService
    from app.services.job_queue_service import JobQueueService
    from app.services.ops_service import OpsService
    from app.core.security import hash_password

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"ops_{unique}@example.com",
            username=f"ops_{unique}",
            full_name="Ops User",
            hashed_password=hash_password("Password123!"),
        )

        # Phase 19: Collaboration
        collab = CollaborationService(db)
        org = collab.create_organization(user.id, f"Org-{unique}")
        assert len(collab.list_user_organizations(user.id)) == 1
        assert len(collab.list_activity(user.id)) >= 1
        collab.notify(user.id, "Scan completed")
        assert len(collab.list_notifications(user.id)) == 1

        # Phase 20: Background Jobs
        jq = JobQueueService(db)
        job = jq.enqueue(user.id, "static_analysis")
        assert job.status == "queued"
        jq.mark_completed(job, "Analyzed 10 files")
        assert jq.list_jobs(user.id)[0].status == "completed"

        # Phase 21: Ops Metrics
        metrics = OpsService(db).get_system_metrics()
        assert metrics["database_status"] == "healthy"
        assert metrics["total_users"] >= 1
    finally:
        db.close()


def test_phases_22_to_24_plugins_ai_and_compliance():
    from app.db.session import SessionLocal
    from app.repositories.user_repository import UserRepository
    from app.services.ai_provider_service import AIProviderService
    from app.services.compliance_service import ComplianceService
    from app.services.plugin_service import PluginService
    from app.core.security import hash_password

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"p22_{unique}@example.com",
            username=f"p22_{unique}",
            full_name="P22 User",
            hashed_password=hash_password("Password123!"),
        )

        # Phase 22: Plugins
        p_svc = PluginService(db)
        plugin = p_svc.install_plugin(f"sonar-bridge-{unique}", "1.2.0", "SonarQube bridge")
        assert plugin.enabled is True
        toggled = p_svc.toggle_plugin(plugin.id)
        assert toggled.enabled is False

        # Phase 23: Multi-AI Provider & Prompt Studio
        ai_svc = AIProviderService(db)
        ai_svc.add_provider("Ollama", "llama3.1")
        assert len(ai_svc.list_providers()) >= 1
        pt1 = ai_svc.save_prompt(f"review-{unique}", "Review code carefully.")
        pt2 = ai_svc.save_prompt(f"review-{unique}", "Review code with security focus.")
        assert pt1.version_number == 1
        assert pt2.version_number == 2

        # Phase 24: Enterprise Security & Compliance
        comp = ComplianceService(db)
        rec, raw = comp.create_api_key(user.id, "CI Runner")
        assert raw.startswith("amf_")
        assert rec.key_hash != raw
        assert len(comp.list_api_keys(user.id)) == 1
        assert len(comp.list_audit_events()) >= 1
    finally:
        db.close()


def test_phases_25_to_27_automation_integrations_and_copilot(tmp_path):
    from app.db.session import SessionLocal
    from app.models.workspace import Workspace
    from app.repositories.repository_repository import RepositoryRepository
    from app.repositories.user_repository import UserRepository
    from app.services.automation_service import AutomationService
    from app.services.copilot_service import CopilotService
    from app.services.integration_hub_service import IntegrationHubService
    from app.services.scanner_service import ScannerService
    from app.core.security import decrypt_token, hash_password

    ws_dir = tmp_path / "p25_27_ws"
    ws_dir.mkdir()
    (ws_dir / "main.py").write_text("def app():\n    return True\n")

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        user = UserRepository(db).create(
            email=f"p25_{unique}@example.com",
            username=f"p25_{unique}",
            full_name="P25 User",
            hashed_password=hash_password("Password123!"),
        )
        repo = RepositoryRepository(db).upsert_from_github(
            user.id,
            {
                "id": 987001,
                "name": f"p25-repo-{unique}",
                "full_name": f"p25_{unique}/p25-repo-{unique}",
                "owner": {"login": f"p25_{unique}"},
                "default_branch": "main",
                "private": False,
            },
        )
        ws = Workspace(
            user_id=user.id,
            repository_id=repo.id,
            local_path=str(ws_dir),
            active_branch="main",
            status="ready",
        )
        db.add(ws)
        db.commit()
        db.refresh(ws)

        ScannerService(db).scan_workspace(ws)

        # Phase 25: Automation
        auto = AutomationService(db)
        wf = auto.create_workflow(user.id, f"Nightly-{unique}", trigger_type="scheduled")
        run = auto.run_workflow(wf)
        assert run.status == "completed"
        assert "[OK]" in run.logs

        # Phase 26: Integration Hub
        hub = IntegrationHubService(db)
        integ = hub.add_integration(user.id, "Slack", "Eng Alerts", "xoxb-secret-12345")
        assert integ.encrypted_credential != "xoxb-secret-12345"
        assert decrypt_token(integ.encrypted_credential) == "xoxb-secret-12345"

        # Phase 27: AI Engineering Copilot
        cop = CopilotService(db)
        sess = cop.ask_copilot(user.id, ws, "Summarize this repository")
        assert "1 indexed files" in sess.answer_markdown
        assert len(cop.list_sessions(user.id, ws.id)) == 1
    finally:
        db.close()


def test_phases_28_to_30_admin_governance_and_v1_release():
    from app.db.session import SessionLocal
    from app.services.admin_governance_service import AdminGovernanceService

    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["version"] == "1.0.0"

    unique = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        gov = AdminGovernanceService(db)
        flag = gov.set_feature_flag(f"flag_{unique}", True, "Enable v1 feature")
        assert flag.enabled is True
        gov.set_feature_flag(f"flag_{unique}", False)
        flags = [f for f in gov.list_feature_flags() if f.key == f"flag_{unique}"]
        assert len(flags) == 1
        assert flags[0].enabled is False
        overview = gov.get_overview()
        assert "users" in overview
    finally:
        db.close()


def test_e2e_all_authenticated_pages_render():
    unique = uuid.uuid4().hex[:8]
    with TestClient(app) as auth_client:
        reg = auth_client.post(
            "/register",
            data={
                "email": f"e2e_{unique}@example.com",
                "username": f"e2e_{unique}",
                "full_name": "E2E User",
                "password": "StrongPassword123!",
            },
            follow_redirects=False,
        )
        assert reg.status_code == 303

        pages = [
            "/",
            "/dashboard",
            "/repositories",
            "/workspaces",
            "/analytics",
            "/settings",
            "/profile",
            "/teams",
            "/jobs",
            "/ops",
            "/plugins",
            "/ai-studio",
            "/security-center",
            "/automation",
            "/integrations",
            "/admin",
            "/performance",
        ]
        for path in pages:
            res = auth_client.get(path)
            assert res.status_code == 200, f"Page {path} failed with {res.status_code}"
            assert "Aethermind Forge" in res.text


def test_github_oauth_state_token_and_callback_validation():
    from app.core.security import create_oauth_state_token, decode_oauth_state_token

    token = create_oauth_state_token(42)
    assert decode_oauth_state_token(token) == 42
    assert decode_oauth_state_token("tampered-state") is None

    # Callback with invalid state redirects cleanly without 500
    resp = client.get(
        "/auth/github/callback?code=fake&state=invalid",
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert "/repositories?error=" in resp.headers["location"]


def test_pdf_export_and_command_palette():
    from app.utils.pdf_export import build_simple_pdf

    pdf = build_simple_pdf("Aethermind Report", "Line 1\nLine 2")
    assert pdf.startswith(b"%PDF-1.4")
    assert b"Aethermind Report" in pdf

    res = client.get("/")
    assert res.status_code == 200
    assert "Jump to any page or module" in res.text


def test_demo_mode_webhook_badge_and_security_headers():
    with TestClient(app) as c:
        # 1. Security headers present
        h = c.get("/api/v1/health")
        assert h.status_code == 200
        assert h.headers.get("x-content-type-options") == "nosniff"
        assert h.headers.get("x-frame-options") == "SAMEORIGIN"

        # 2. One-click Live Demo redirects to analyzed health dashboard
        demo = c.get("/demo", follow_redirects=False)
        assert demo.status_code == 303
        loc = demo.headers.get("location", "")
        assert "/workspaces/" in loc and "/health" in loc

        # Extract workspace_id and verify live SVG badge
        ws_id = loc.split("/workspaces/")[1].split("/")[0]
        badge = c.get(f"/api/v1/badge/{ws_id}.svg")
        assert badge.status_code == 200
        assert "image/svg+xml" in badge.headers.get("content-type", "")
        assert "Aethermind Score" in badge.text

        # 3. GitHub Webhook ping event
        wh = c.post(
            "/api/v1/webhooks/github",
            json={"repository": {"full_name": "aethermind/demo-fastapi-service"}},
            headers={"X-GitHub-Event": "ping"},
        )
        assert wh.status_code == 200
        assert wh.json()["status"] == "pong"


def test_faq_page_and_offline_aether_bot():
    with TestClient(app) as c:
        faq_res = c.get("/faq")
        assert faq_res.status_code == 200
        assert "AETHER-BOT" in faq_res.text

        bot_res = c.post("/api/v1/guide/ask", json={"question": "is this fake or real how do I verify?"})
        assert bot_res.status_code == 200
        data = bot_res.json()
        assert data["category"] == "Setup & Verification"
        assert "pytest" in data["answer"]
