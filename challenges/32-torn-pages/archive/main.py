"""Creates the evidence once, then waits. Nobody can reach this service."""
import json
import os
import shutil
import tempfile
from pathlib import Path

from build import prepare

PLAN, EVIDENCE = Path("/plan"), Path("/evidence")
RESULT = PLAN / "result.json"


def publish(source, number):
    """Moves finished folders into place. The result comes last and marks the evidence as complete."""
    new = EVIDENCE / ".new"
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(source, new)
    for folder in new.iterdir():
        shutil.rmtree(EVIDENCE / folder.name, ignore_errors=True)
        folder.rename(EVIDENCE / folder.name)
    new.rmdir()
    base = next((EVIDENCE / "base").iterdir()).name
    temporary = PLAN / ".result.json"
    temporary.write_text(json.dumps({"file": f"base/{base}/{number}"}))
    temporary.replace(RESULT)


def main():
    plan = json.loads((PLAN / "plan.json").read_text())
    for attempt in range(1, 6):
        if RESULT.exists():
            break
        try:
            with tempfile.TemporaryDirectory(prefix="archive-") as folder:
                publish(*prepare(plan, folder))
        except (AssertionError, RuntimeError, OSError) as error:
            print(f"attempt {attempt} failed: {error}")
    if not RESULT.exists():
        raise SystemExit("the evidence could not be created")
    Path("/tmp/ready").touch()
    os.execvp("sleep", ["sleep", "infinity"])


if __name__ == "__main__":
    main()
