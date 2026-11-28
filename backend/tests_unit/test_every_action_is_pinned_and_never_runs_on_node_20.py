"""Every action of the workflows is pinned to a version, and none runs on Node 20.

The owner, 28 Nov 2026 (second "oui pour les trois"). The same day every action of
the twelve Le Comptoir repositories was moved to Node 24 at a precise version: the
runs warned « Node.js 20 is deprecated » (checkout@v4, setup-node@v4,
setup-python@v5, paths-filter@v3, docker/*), and GitHub stops running Node 20
actions. Nothing kept the next edit from bringing one back, nor a step from
following a branch, which changes under the workflow without a commit here.

This test reads `.github/workflows/*.yml` and refuses:
  - a reference that is not a precise version (vX.Y.Z) or a full commit SHA:
    `@main`, `@master`, any branch, or a bare major (`@v7`, a tag that moves);
  - a major older than the first one on Node 24, from `MINIMUM_MAJOR`;
  - an action this list does not know: read its action.yml (`runs.using`) and
    add it.
A reusable workflow of the repository (`./...`) is not an action: not concerned.
"""

from __future__ import annotations

import re
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"

#: The first major whose action.yml runs on Node 24 (`runs.using: node24`), read
#: on GitHub at every major tag of each action on 28 Nov 2026. 0 = not run by
#: Node (docker or composite).
MINIMUM_MAJOR: dict[str, int] = {
    "actions/checkout": 5,  # v4 node20
    "actions/setup-node": 5,  # v4 node20
    "actions/setup-python": 6,  # v5 node20
    "actions/upload-artifact": 6,  # v4 and v5 node20
    "actions/download-artifact": 7,  # v4 to v6 node20
    "actions/cache": 5,  # v4 node20, restore/ and save/ alike
    "docker/setup-buildx-action": 4,  # v3 node20
    "docker/login-action": 4,  # v3 node20
    "docker/build-push-action": 7,  # v5 and v6 node20
    "docker/setup-qemu-action": 4,  # v3 node20
    "docker/metadata-action": 6,  # v5 node20
    "dorny/paths-filter": 4,  # v3 node20
    "appleboy/scp-action": 0,  # v0.1.7 docker
    "appleboy/ssh-action": 0,  # v1 composite (a shell script, no Node)
}
CHECKED_ON = "2026-11-28"

USES = re.compile(r"""^\s*(?:-\s+)?uses:\s*['"]?([^'"\s#]+)""", re.MULTILINE)
PINNED = re.compile(r"v\d+\.\d+\.\d+|[0-9a-f]{40}")
MAJOR = re.compile(r"v(\d+)(?:\.|$)")


def problems(workflows: Path = WORKFLOWS) -> list[str]:
    found = []
    files = sorted([*workflows.glob("*.yml"), *workflows.glob("*.yaml")])
    assert files, f"no workflow read in {workflows}"
    for path in files:
        for ref in USES.findall(path.read_text(encoding="utf-8")):
            if ref.startswith(("./", "docker://")):
                continue
            action, _, version = ref.partition("@")
            key = "/".join(action.split("/")[:2])
            where = f"{path.name}: {ref}"
            major = MAJOR.match(version)
            if not PINNED.fullmatch(version):
                found.append(
                    f"{where} is not pinned to a version (vX.Y.Z or a commit SHA)",
                )
            if key not in MINIMUM_MAJOR:
                found.append(
                    f"{where}: unknown action, read its action.yml (runs.using) "
                    "and add its first Node 24 major to MINIMUM_MAJOR",
                )
            elif major and int(major.group(1)) < MINIMUM_MAJOR[key]:
                found.append(
                    f"{where} runs on Node 20 or older: {key} is on Node 24 "
                    f"from v{MINIMUM_MAJOR[key]} (read on {CHECKED_ON})",
                )
    return found


def test_every_action_is_pinned_and_never_runs_on_node_20():
    found = problems()
    assert not found, "\n".join(found)


def test_the_guard_refuses_a_branch_a_bare_major_and_a_node_20_major(tmp_path):
    steps = [
        "actions/checkout@main",
        "actions/setup-node@v7",
        "actions/setup-python@v5.6.0",
        "docker/login-action@v3",
        "some/unknown-action@v1.0.0",
        "actions/cache/restore@v6.1.0",
        "appleboy/ssh-action@v1.2.0",
        "./.github/workflows/quality.yml",
    ]
    lines = "".join(f"      - uses: {step}\n" for step in steps)
    workflow = f"jobs:\n  a:\n    steps:\n{lines}"
    (tmp_path / "x.yml").write_text(workflow, encoding="utf-8")
    found = problems(tmp_path)
    assert len(found) == 6, found
    assert "actions/checkout@main is not pinned" in found[0]
    assert "actions/setup-node@v7 is not pinned" in found[1]
    assert "setup-python@v5.6.0 runs on Node 20" in found[2]
    assert "from v6" in found[2]
    assert "login-action@v3 is not pinned" in found[3]
    assert "login-action@v3 runs on Node 20" in found[4]
    assert "unknown action" in found[5]
