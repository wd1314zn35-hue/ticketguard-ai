"""Private process-local work areas with inherited project ACLs."""
from contextlib import contextmanager
from pathlib import Path
import shutil
from uuid import uuid4


@contextmanager
def staging():
    base = Path(__file__).resolve().parents[1] / "tests"
    if base.resolve() != base or not base.is_dir():
        raise RuntimeError("Unexpected staging parent")
    name = ".tg-work-" + uuid4().hex
    temp = base / name
    temp.mkdir(exist_ok=False)
    try:
        yield temp
    finally:
        if (temp.parent != base or temp.name != name or temp.is_symlink()
                or temp.resolve() != base / name or getattr(temp, "is_junction", lambda: False)()):
            raise RuntimeError("Changed staging path")
        shutil.rmtree(temp)
        if temp.exists():
            raise RuntimeError("Staging cleanup failed")
