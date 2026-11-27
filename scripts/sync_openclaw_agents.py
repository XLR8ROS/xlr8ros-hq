#!/usr/bin/env python3
"""Generate the registered AGENTS.md mirror for configured local OpenClaw workspaces."""
import json
import os
from pathlib import Path
import tempfile
import yaml
from sync_canon_mirrors import load_registry, rendered_content

def sync_workspaces(hq, source_reader=None):
    registry = hq / "canon/synchronization.yaml"
    manifest = yaml.safe_load(registry.read_text())
    selected = {k for k, v in manifest["artifacts"].items() if v.get("openclaw_workspaces") is True}
    if selected != {"common-agent-operations"}:
        raise RuntimeError("Unexpected OpenClaw canon registration")
    entry = next(e for e in load_registry(registry) if e[0] in selected)
    _, (repo, src, dest, style), _ = entry
    if dest != "AGENTS.md":
        raise RuntimeError("Unexpected workspace mirror path")
    if repo == "XLR8ROS/xlr8ros-hq":
        source_text = (hq / src).read_text()
    elif source_reader is not None:
        blob, _ = source_reader(repo, src)
        if blob is None:
            raise RuntimeError("Private authoritative agent YAML unavailable")
        source_text = blob.decode("utf-8")
    else:
        import subprocess, base64
        raw = subprocess.check_output(["gh", "api", "/repos/" + repo + "/contents/" + src])
        source_text = base64.b64decode(json.loads(raw)["content"]).decode("utf-8")
    data = rendered_content(repo, src, source_text, dest, style)
    home = Path.home()
    root = home / ".openclaw"
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError("OpenClaw root unavailable or unsafe")
    config = json.loads((root / "openclaw.json").read_text())
    agents = config["agents"].get("list", config["agents"].get("entries"))
    if isinstance(agents, dict):
        agents = [dict(v, id=k) for k, v in agents.items()]
    if not isinstance(agents, list) or not agents:
        raise RuntimeError("No configured OpenClaw agent list")
    paths = []
    for agent in agents:
        w = Path(agent["workspace"]).expanduser()
        if not w.is_absolute() or w.is_symlink() or not w.is_dir() or not w.resolve().is_relative_to(root.resolve()):
            raise RuntimeError("Unapproved or missing workspace: " + str(w))
        paths.append(w / dest)
    # The former local Markdown master is now a generated convenience mirror.
    local = home / ".xos" / "agent-standard"
    if not local.is_dir() or local.is_symlink():
        raise RuntimeError("Local operating standard directory unavailable")
    paths.append(local / dest)
    if any(p.is_symlink() for p in paths):
        raise RuntimeError("Refusing symlinked mirror")
    changed = 0
    for target in dict.fromkeys(paths):
        if target.exists() and target.read_bytes() == data:
            continue
        fd, tmp = tempfile.mkstemp(prefix=".canon-", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(data)
            os.chmod(tmp, target.stat().st_mode & 0o777 if target.exists() else 0o600)
            os.replace(tmp, target)
            changed += 1
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    print("OPENCLAW_CANON_SYNC", "workspaces=" + str(len(agents)), "changed=" + str(changed), flush=True)

if __name__ == "__main__":
    sync_workspaces(Path(__file__).resolve().parents[1])
