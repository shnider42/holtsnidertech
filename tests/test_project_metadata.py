"""Metadata compatibility and the server/browser contract for project discovery."""

from copy import deepcopy
import json
from pathlib import Path
import re
import subprocess

import pytest

from app import create_app, routes
from app import project_catalog as catalog


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def sample():
    project = deepcopy(json.loads(catalog.FALLBACK_PATH.read_text())[0])
    for key in ("updatedAt", "updateSummary", "updateSource", "device"):
        project.pop(key, None)
    return project


def test_optional_metadata_survives_normalization_and_caller_edits_are_isolated(sample):
    sample.update(
        updatedAt="2026-12-12", updateSummary="Shared boards and clearer task imports.",
        updateSource="https://github.com/shnider42/daily_flyer/commit/example",
        device={"best": "desktop", "note": "A phone works for quick reviews."},
    )
    normalized = catalog.validate_projects([sample])[0]
    assert normalized == sample
    normalized["device"]["note"] = "Changed by a consumer"
    assert sample["device"]["note"] == "A phone works for quick reviews."


@pytest.mark.parametrize("field,value", [
    ("updatedAt", "2026-02-30"),
    ("updatedAt", "2026-12-12T15:00:00Z"),
    ("updatedAt", {"date": "2026-12-12"}),
    ("updateSummary", "x" * 1001),
    ("updateSummary", ["An update"]),
    ("updateSummary", "Unexpected\x00control"),
    ("updateSource", "javascript:alert(1)"),
    ("updateSource", "https://user:password@example.com/"),
    ("device", {"best": ["desktop"]}),
    ("device", {"best": "unverified"}),
    ("device", "mobile"),
])
def test_invalid_optional_metadata_does_not_discard_valid_projects(sample, field, value):
    sample[field] = value
    second = deepcopy(sample)
    second.update(id="another-project", title="Another project")
    normalized = catalog.validate_projects([sample, second])
    assert len(normalized) == 2
    assert normalized[0]["url"] == sample["url"]
    assert field not in normalized[0]


def test_valid_device_preference_survives_a_malformed_optional_note(sample):
    sample["device"] = {"best": "both", "note": "x" * 601}
    assert catalog.validate_projects([sample])[0]["device"] == {"best": "both"}


@pytest.fixture
def mixed_dates(sample):
    def make(project_id, title, created, updated=None, precision="day"):
        project = deepcopy(sample)
        project.update(id=project_id, title=title, createdAt=created, datePrecision=precision)
        if updated:
            project.update(updatedAt=updated, updateSummary=f"Recorded improvement to {title}.")
        return project
    return [
        make("newly-added", "Newly added", "2026-12-12"),
        make("updated-beta", "Beta", "2026-08-03", "2026-12-11"),
        make("unknown", "No recorded date", None, precision="unknown"),
        make("updated-alpha", "Álpha", "2026-04-03", "2026-12-11"),
        make("earlier-update", "Earlier update", "2026-12-02", "2026-12-10"),
        make("month-only", "Month only", "2026-03-01", precision="month"),
    ]


def test_recorded_updates_sort_first_and_server_browser_agree(sample, mixed_dates, monkeypatch):
    monkeypatch.setattr(routes, "get_projects", lambda: deepcopy(mixed_dates))
    with create_app().test_client() as client:
        html = client.get("/projects").get_data(as_text=True)
    server_ids = re.findall(r'<article class="pr-project" data-project="([^"]+)"', html)
    expected = ["updated-alpha", "updated-beta", "earlier-update", "newly-added", "month-only", "unknown"]
    assert server_ids == expected
    assert "Updated Dec 11, 2026" in html
    assert "Added Dec 12, 2026" in html
    assert "Added ~ Mar 2026" in html
    assert "Date not recorded" in html

    result = subprocess.run([
        "node", "--input-type=module", "-e",
        "import fs from 'node:fs'; "
        "import {selectProjects,formatProjectDate} from './app/static/js/project-catalog.js'; "
        "const projects=JSON.parse(fs.readFileSync(0,'utf8')); "
        "console.log(JSON.stringify({ids:selectProjects(projects).map(p=>p.id),"
        "labels:projects.map(formatProjectDate)}));",
    ], input=json.dumps(mixed_dates), text=True, capture_output=True, cwd=ROOT, check=True)
    browser = json.loads(result.stdout)
    assert browser["ids"] == server_ids
    assert browser["labels"] == [routes._project_date_label(project) for project in mixed_dates]


def test_legacy_sort_links_keep_their_original_meaning(mixed_dates, monkeypatch):
    monkeypatch.setattr(routes, "get_projects", lambda: deepcopy(mixed_dates))
    with create_app().test_client() as client:
        html = client.get("/projects?sort=newest").get_data(as_text=True)
    assert re.findall(r'<article class="pr-project" data-project="([^"]+)"', html)[0] == "newly-added"
    assert '<option value="newest" selected>' in html


def test_search_finds_a_term_present_only_in_update_notes(sample, monkeypatch):
    changed = deepcopy(sample)
    changed.update(id="updated-project", updatedAt="2026-12-12",
                   updateSummary="Zephyrdelta imports now preserve task due dates.")
    projects = [sample, changed]
    monkeypatch.setattr(routes, "get_projects", lambda: deepcopy(projects))
    with create_app().test_client() as client:
        html = client.get("/projects?q=zephyrdelta").get_data(as_text=True)
    server_ids = re.findall(r'<article class="pr-project" data-project="([^"]+)"', html)
    assert server_ids == ["updated-project"]
    result = subprocess.run([
        "node", "--input-type=module", "-e",
        "import fs from 'node:fs'; "
        "import {selectProjects} from './app/static/js/project-catalog.js'; "
        "const projects=JSON.parse(fs.readFileSync(0,'utf8')); "
        "console.log(JSON.stringify(selectProjects(projects,{query:'zephyrdelta'}).map(p=>p.id)));",
    ], input=json.dumps(projects), text=True, capture_output=True, cwd=ROOT, check=True)
    assert json.loads(result.stdout) == server_ids


def test_server_rendered_update_and_device_notes_remain_usable_without_scripts(sample, monkeypatch):
    sample.update(
        updatedAt="2026-12-12", updateSummary="Shared boards with project permissions.",
        updateSource="https://github.com/shnider42/daily_flyer/commit/example",
        device={"best": "desktop", "note": "A phone works for quick reviews."},
    )
    monkeypatch.setattr(routes, "get_projects", lambda: [deepcopy(sample)])
    with create_app().test_client() as client:
        html = client.get("/projects").get_data(as_text=True)
    assert '<details class="pr-project-detail pr-update">' in html
    assert "Shared boards with project permissions." in html
    assert '<details class="pr-project-detail pr-device">' in html
    assert "Best on desktop" in html
    assert "A phone works for quick reviews." in html
    assert 'href="https://github.com/shnider42/daily_flyer/commit/example"' in html
