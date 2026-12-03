"""Validate Azure Pipelines YAML against Microsoft's published schema (vendored in check-jsonschema).

The schema types two fields as strings that Microsoft's own docs write as YAML booleans:
`schedules[].always` and boolean `parameters[].default`. Azure DevOps accepts both forms,
so this script turns just those booleans into 'true'/'false' and then runs check-jsonschema.
Everything else is validated as written.

Usage: python scripts/validate_pipeline.py azure-pipelines.yml pipelines/templates/*.yml
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml


def as_ado_strings(doc: dict) -> dict:
    for item in doc.get("schedules") or []:
        if isinstance(item.get("always"), bool):
            item["always"] = str(item["always"]).lower()
    for param in doc.get("parameters") or []:
        if isinstance(param, dict) and isinstance(param.get("default"), bool):
            param["default"] = str(param["default"]).lower()
    return doc


def main(paths: list[str]) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        converted = []
        for path in paths:
            doc = as_ado_strings(yaml.safe_load(Path(path).read_text()))
            out = Path(tmp) / Path(path).name.replace(".yml", ".json")
            out.write_text(json.dumps(doc))
            converted.append(str(out))
        cmd = [sys.executable, "-m", "check_jsonschema", "--builtin-schema", "vendor.azure-pipelines",
               "--data-transform", "azure-pipelines", *converted]
        return subprocess.run(cmd).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["azure-pipelines.yml"]))
