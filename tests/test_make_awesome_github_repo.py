"""The GitHub repo is found when origin fetches from Codeberg (tw-web, 2026-12-21: Meta stage failed)."""
import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("make_awesome_github_repo", ROOT / "make-awesome.py")
ma = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ma)

CODEBERG = "git@codeberg.org:someone/app.git"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q", "-b", "main"], check=True)
    return tmp_path


def remote(name, url):
    subprocess.run(["git", "remote", "add", name, url], check=True)


def test_origin_on_github(repo):
    remote("origin", "git@github.com:someone/app.git")
    assert ma.detect_project_info().repo == "someone/app"


def test_meta_repo_when_origin_is_codeberg(repo):
    remote("origin", CODEBERG)
    (repo / "app.meta").write_text("name=app\nversion=1.0.0\nrepo=https://github.com/someone/app\n")
    assert ma.detect_project_info().repo == "someone/app"


def test_another_remote_when_origin_is_codeberg(repo):
    remote("origin", CODEBERG)
    remote("github", "https://github.com/someone/app.git")
    assert ma.detect_project_info().repo == "someone/app"


def test_second_push_url_of_origin(repo):
    remote("origin", CODEBERG)
    subprocess.run(["git", "remote", "set-url", "--add", "--push", "origin", CODEBERG], check=True)
    subprocess.run(["git", "remote", "set-url", "--add", "--push", "origin",
                    "git@github.com:someone/app.git"], check=True)
    assert ma.detect_project_info().repo == "someone/app"


def test_no_github_anywhere_leaves_it_to_the_prompt(repo):
    remote("origin", CODEBERG)
    assert ma.detect_project_info().repo == ""
