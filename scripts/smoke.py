"""Smoke test of an installed wheel, run by ``make smoke`` in a clean venv.

Run it with ``python -I`` from the venv the wheel went into, so the checkout
is not on ``sys.path`` and every import resolves from the installed copy.

Checks, in order: FastAPI, Starlette, SQLAlchemy and Alembic are refused at
import and none of them is installed; ``import tempest_hostbridge`` loads no
submodule; every module of the wheel imports; every lazy name resolves; a
default bridge denies every path, a configured one refuses to leave its base,
and a real process runs.
"""

from __future__ import annotations

import asyncio
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import pkgutil
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

BLOCKED: frozenset[str] = frozenset({"fastapi", "starlette", "sqlalchemy", "alembic"})
"""Top-level packages refused at import and required to be absent."""

MIN_MODULES: int = 8
"""Fewest modules the wheel must carry (the 0.1.0 count, measured)."""


class Refuse(importlib.abc.MetaPathFinder):
    """Meta-path finder that refuses every :data:`BLOCKED` package."""

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        """Refuse a blocked package, let anything else through.

        Args:
            fullname (str): Dotted name being imported.
            path (Sequence[str] | None): Parent package path.
            target (ModuleType | None): Module being reloaded.

        Returns:
            importlib.machinery.ModuleSpec | None: Always ``None`` for
            packages that are not blocked.

        Raises:
            ImportError: When ``fullname`` is under a blocked package.
        """
        if fullname.split(".", 1)[0] in BLOCKED:
            raise ImportError(f"blocked framework import: {fullname}")
        return None


def main() -> None:
    """Run every check and print the version.

    Raises:
        AssertionError: When a check fails.
    """
    assert all(importlib.util.find_spec(name) is None for name in BLOCKED), (
        "a framework is installed with the base wheel"
    )
    sys.meta_path.insert(0, Refuse())

    import tempest_hostbridge

    loaded = [name for name in sys.modules if name.startswith("tempest_hostbridge.")]
    assert loaded == [], f"the root import loaded {loaded}"

    modules = [
        info.name
        for info in pkgutil.walk_packages(
            tempest_hostbridge.__path__, prefix="tempest_hostbridge."
        )
    ]
    for name in modules:
        importlib.import_module(name)
    assert len(modules) >= MIN_MODULES, modules
    missing = [
        name
        for name in tempest_hostbridge.__all__
        if not hasattr(tempest_hostbridge, name)
    ]
    assert missing == [], missing

    from tempest_hostbridge import (
        HostBridge,
        HostBridgeConfig,
        InvalidHostPathError,
        run_subprocess,
    )

    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "a.txt"
        target.write_text("ok", encoding="utf-8")
        confined = HostBridge(HostBridgeConfig(allowed_base_paths=(tmp,)))
        assert asyncio.run(confined.read_text(str(target))).content == "ok"
        for bridge, path in ((HostBridge(), str(target)), (confined, "/etc/hosts")):
            try:
                asyncio.run(bridge.read_text(path))
            except InvalidHostPathError:
                continue
            raise AssertionError(f"{path} was not refused")
    assert asyncio.run(run_subprocess(["echo", "ok"])).stdout == "ok\n"
    leaked = sorted(BLOCKED & {name.split(".", 1)[0] for name in sys.modules})
    assert leaked == [], f"framework imported: {leaked}"
    print("Smoke OK (base) · version =", tempest_hostbridge.__version__)


if __name__ == "__main__":
    main()
