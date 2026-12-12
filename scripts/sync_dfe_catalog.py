#!/usr/bin/env python3
"""Refresh the fallback catalog and fitted covers from a reviewed DFE commit.

This is an offline maintenance command, not part of the web request or deploy.
It reads two files from an existing Git checkout at an exact commit, uses the
site's catalog validator, and renders the source's own decorative SVG artwork.
"""

import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = "apps/directory/projects.json"
ARTWORK_PATH = "apps/directory/artwork.js"
SAFE_KEY = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SNAPSHOT_BLOCK = re.compile(
    r"<!-- catalog-snapshot:start -->.*?<!-- catalog-snapshot:end -->", re.S
)
NODE_RENDER = r"""
import {readFileSync} from 'node:fs';
const {source, keys} = JSON.parse(readFileSync(0, 'utf8'));
const art = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
const output = {};
for (const key of keys) {
  if (!art.ART_KEYS.includes(key) || !Object.hasOwn(art.ART_PALETTES, key)) {
    throw Error('No canonical artwork for ' + key);
  }
  output[key] = {
    svg: art.renderArtwork({id: key, art: key}),
    background: art.ART_PALETTES[key].background,
  };
}
process.stdout.write(JSON.stringify(output));
"""


def read_source(checkout, revision, path):
    result = subprocess.run(
        ["git", "-C", str(checkout), "show", f"{revision}:{path}"],
        check=True, text=True, capture_output=True,
    )
    return result.stdout


def catalog_validator():
    # Load only the standalone catalog module; Flask setup is unnecessary.
    spec = importlib.util.spec_from_file_location(
        "catalog_snapshot_validation", ROOT / "app" / "project_catalog.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate_projects


def fit_artwork(svg, background):
    """Keep the complete 640x420 cover inside the site's 640x300 frame."""
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", background):
        raise ValueError("Canonical artwork has an invalid background color.")
    document = ET.fromstring(svg)
    if document.tag != "{http://www.w3.org/2000/svg}svg" or document.get("viewBox") != "0 0 640 420":
        raise ValueError("Expected a canonical 640-by-420 SVG cover.")
    for element in document.iter():
        if element.tag.rsplit("}", 1)[-1] in {"script", "foreignObject", "image"}:
            raise ValueError("Covers must be self-contained decorative vectors.")
        for attribute, value in element.attrib.items():
            name = attribute.rsplit("}", 1)[-1].lower()
            if name.startswith("on") or "javascript:" in value.lower():
                raise ValueError("Interactive content is not supported in project covers.")
            if name == "href" and not value.startswith("#"):
                raise ValueError("External artwork references are not supported.")
            if "url(" in value and not re.fullmatch(r"url\(#[A-Za-z0-9_-]+\)", value):
                raise ValueError("External artwork resources are not supported.")
    match = re.fullmatch(r"<svg\b[^>]*>(.*)</svg>\s*", svg, re.S)
    if not match:
        raise ValueError("Unexpected canonical SVG wrapper.")
    return (
        '<svg class="project-art" xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 640 300" width="640" height="300" '
        'preserveAspectRatio="xMidYMid meet" role="presentation" '
        'aria-hidden="true" focusable="false">'
        f'<rect width="640" height="300" fill="{background}"/>'
        '<svg x="0" y="0" width="640" height="300" viewBox="0 0 640 420" '
        'preserveAspectRatio="xMidYMid meet">'
        + match.group(1) + "</svg></svg>\n"
    )


def build_outputs(checkout, revision):
    raw_catalog = read_source(checkout, revision, CATALOG_PATH)
    projects = catalog_validator()(json.loads(raw_catalog))
    keys = sorted({project["art"] for project in projects})
    if any(not SAFE_KEY.fullmatch(key) for key in keys):
        raise ValueError("Unsafe canonical artwork key.")
    result = subprocess.run(
        ["node", "--input-type=module", "-e", NODE_RENDER],
        input=json.dumps({"source": read_source(checkout, revision, ARTWORK_PATH), "keys": keys}),
        check=True, text=True, capture_output=True,
    )
    artwork = json.loads(result.stdout)
    if set(artwork) != set(keys):
        raise ValueError("Canonical artwork coverage is incomplete.")
    outputs = {
        ROOT / "app/static/data/dfe-projects.json": json.dumps(projects, indent=2, ensure_ascii=False) + "\n"
    }
    for key in keys:
        outputs[ROOT / f"app/static/img/projects/{key}.svg"] = fit_artwork(
            artwork[key]["svg"], artwork[key]["background"]
        )
    docs = ROOT / "docs/PROJECT_CATALOG.md"
    snapshot = (
        "<!-- catalog-snapshot:start -->\n"
        f"The bundled fallback contains **{len(projects)} projects**, normalized from\n"
        f"[directory commit `{revision[:7]}`](https://github.com/shnider42/daily_flyer/commit/{revision}).\n"
        f"Its **{len(keys)} distinct covers** are fitted from that same commit's artwork.\n"
        "The snapshot is a recovery copy, not a separate catalog to maintain.\n"
        "<!-- catalog-snapshot:end -->"
    )
    doc_text = docs.read_text(encoding="utf-8")
    if len(SNAPSHOT_BLOCK.findall(doc_text)) != 1:
        raise ValueError("PROJECT_CATALOG.md needs exactly one catalog-snapshot marker block.")
    outputs[docs] = SNAPSHOT_BLOCK.sub(lambda _: snapshot, doc_text)
    return outputs, len(projects), len(keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, required=True, help="Existing daily_flyer Git checkout")
    parser.add_argument("--revision", required=True, help="Exact reviewed 40-character source commit SHA")
    parser.add_argument("--check", action="store_true", help="Compare generated output without changing files")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.revision):
        parser.error("--revision must be an exact lowercase 40-character commit SHA")
    try:
        commit = subprocess.run(
            ["git", "-C", str(args.source_dir), "rev-parse", "--verify", args.revision + "^{commit}"],
            check=True, text=True, capture_output=True,
        ).stdout.strip()
        if commit != args.revision:
            raise ValueError("The revision must identify the reviewed commit directly.")
        if not (ROOT / "app/static/img/projects/project.svg").is_file():
            raise ValueError("The neutral project.svg fallback is missing.")
        outputs, project_count, cover_count = build_outputs(args.source_dir, commit)
        changed = [path for path, content in outputs.items()
                   if not path.is_file() or path.read_text(encoding="utf-8") != content]
        if args.check:
            if changed:
                print("Generated catalog assets differ:", file=sys.stderr)
                for path in changed:
                    print(f"  {path.relative_to(ROOT)}", file=sys.stderr)
                return 1
            print(f"Verified {project_count} projects and {cover_count} covers at {commit[:7]}.")
            return 0
        # Calculate and validate every output before replacing any artifact.
        for path in changed:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(path.suffix + ".tmp")
            temporary.write_text(outputs[path], encoding="utf-8")
            temporary.replace(path)
        print(f"Refreshed {project_count} projects and {cover_count} covers at {commit[:7]} ({len(changed)} files changed).")
        return 0
    except (OSError, ValueError, ET.ParseError, subprocess.CalledProcessError) as exc:
        print(f"Catalog refresh failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
