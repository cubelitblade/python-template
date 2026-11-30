import shutil
import subprocess
import sys
import textwrap
import tomllib
from pathlib import Path

import pytest


def run_uv(project: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    uv = shutil.which("uv")
    assert uv is not None, "uv must be available on PATH for initializer integration tests"
    return subprocess.run([uv, "--directory", str(project), *arguments], capture_output=True, text=True, check=True)


def run_initializer(project: Path, name: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(project / "scripts/init_project.py"), name],
        capture_output=True,
        text=True,
        check=False,
    )


def project_files(project: Path) -> dict[str, bytes]:
    return {name: (project / name).read_bytes() for name in ("pyproject.toml", "uv.lock", "tests/test_example.py")}


@pytest.fixture
def template_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    project = tmp_path / "new project"
    (project / "scripts").mkdir(parents=True)
    (project / "src/template").mkdir(parents=True)
    (project / "tests").mkdir()
    shutil.copy2(Path(__file__).resolve().parents[1] / "scripts/init_project.py", project / "scripts/init_project.py")
    (project / ".python-version").write_text("3.15\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        textwrap.dedent("""\
            [project]
            name = "template"
            version = "0.1.0"
            description = "Keep template text."
            requires-python = ">=3.15"
            dependencies = []

            [project.scripts]
            template = "template:main"

            [dependency-groups]
            dev = []

            [build-system]
            requires = ["uv_build>=0.13.9,<0.14.0"]
            build-backend = "uv_build"

            [tool.coverage.run]
            source = ["template"]
            """),
        encoding="utf-8",
    )
    (project / "src/template/__init__.py").write_text(
        'import sys\n\n\ndef main() -> None:\n    sys.stdout.write("Hello, world!\\n")\n', encoding="utf-8"
    )
    (project / "tests/test_example.py").write_text(
        'from importlib.metadata import entry_points\nentry_points(group="console_scripts", name="template")\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("UV_OFFLINE", "1")
    run_uv(project, "lock")
    return project


@pytest.mark.parametrize("existing_environment", [False, True])
def test_initialization_updates_project_and_creates_fresh_environment(
    template_project: Path, *, existing_environment: bool
) -> None:
    project = template_project
    environment = project / ".venv"
    if existing_environment:
        run_uv(project, "venv", "--python", "3.15", ".venv")
        (environment / "old-environment-marker").write_text("old", encoding="utf-8")

    result = run_initializer(project, "My_Project")

    assert result.returncode == 0, result.stdout + result.stderr
    metadata = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    assert metadata["project"]["name"] == "my-project"
    assert metadata["project"]["description"] == "Keep template text."
    assert metadata["project"]["scripts"] == {"my-project": "my_project:main"}
    assert metadata["tool"]["coverage"]["run"]["source"] == ["my_project"]
    assert 'name="my-project"' in (project / "tests/test_example.py").read_text(encoding="utf-8")
    assert not (project / "src/template").exists()
    assert (project / "src/my_project/__init__.py").is_file()
    lock = tomllib.loads((project / "uv.lock").read_text(encoding="utf-8"))
    assert {package["name"] for package in lock["package"]} == {"my-project"}
    assert not (environment / "old-environment-marker").exists()
    assert not (project / ".venv.init-backup").exists()
    python = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    cli = python.with_name("my-project.exe" if sys.platform == "win32" else "my-project")
    executed = subprocess.run([str(cli)], cwd=project.parent, capture_output=True, text=True, check=True)
    assert executed.stdout == "Hello, world!\n"
    assert executed.stderr == ""

    before = project_files(project)
    (environment / "keep-marker").write_text("keep", encoding="utf-8")
    repeated = run_initializer(project, "another-project")
    assert repeated.returncode != 0
    assert "already been initialized" in repeated.stderr
    assert project_files(project) == before
    assert (environment / "keep-marker").read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("name", ["../unsafe", "3project", "class", "template"])
def test_invalid_names_leave_the_project_unchanged(template_project: Path, name: str) -> None:
    before = project_files(template_project)

    result = run_initializer(template_project, name)

    assert result.returncode != 0
    assert project_files(template_project) == before
    assert (template_project / "src/template/__init__.py").is_file()
    assert not (template_project / ".venv").exists()


def test_existing_target_package_is_preserved(template_project: Path) -> None:
    target = template_project / "src/my_project"
    target.mkdir()
    (target / "keep.txt").write_text("keep", encoding="utf-8")
    before = project_files(template_project)

    result = run_initializer(template_project, "my-project")

    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert project_files(template_project) == before
    assert (target / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_non_environment_directory_is_preserved(template_project: Path) -> None:
    environment = template_project / ".venv"
    environment.mkdir()
    (environment / "keep.txt").write_text("keep", encoding="utf-8")
    before = project_files(template_project)

    result = run_initializer(template_project, "my-project")

    assert result.returncode != 0
    assert "not a virtual environment" in result.stderr
    assert project_files(template_project) == before
    assert (environment / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_running_from_the_target_environment_is_rejected(template_project: Path) -> None:
    run_uv(template_project, "venv", "--python", "3.15", ".venv")
    environment = template_project / ".venv"
    python = environment / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    before = project_files(template_project)

    result = subprocess.run(
        [str(python), str(template_project / "scripts/init_project.py"), "my-project"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "uv run --no-project" in result.stderr
    assert project_files(template_project) == before
    assert (environment / "pyvenv.cfg").is_file()


@pytest.mark.parametrize("existing_environment", [False, True])
def test_sync_failure_restores_files_and_environment(template_project: Path, *, existing_environment: bool) -> None:
    project = template_project
    environment = project / ".venv"
    if existing_environment:
        run_uv(project, "venv", "--python", "3.15", ".venv")
        (environment / "keep.txt").write_text("keep", encoding="utf-8")
    project_file = project / "pyproject.toml"
    project_file.write_text(
        project_file.read_text(encoding="utf-8")
        .replace('requires = ["uv_build>=0.13.9,<0.14.0"]', "requires = []")
        .replace('build-backend = "uv_build"', 'build-backend = "missing_backend"'),
        encoding="utf-8",
    )
    before = project_files(project)

    result = run_initializer(project, "my-project")

    assert result.returncode != 0
    assert "missing_backend" in result.stderr
    assert project_files(project) == before
    assert (project / "src/template/__init__.py").is_file()
    assert not (project / "src/my_project").exists()
    assert not (project / ".venv.init-backup").exists()
    if existing_environment:
        assert (environment / "keep.txt").read_text(encoding="utf-8") == "keep"
    else:
        assert not environment.exists()
