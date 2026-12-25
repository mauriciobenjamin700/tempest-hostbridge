"""The suite cannot turn off the machine that runs it."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from tests.hostbridge.conftest import POWER_BINARIES


@pytest.mark.parametrize("binary", POWER_BINARIES)
def test_the_power_binaries_are_stand_ins(
    binary: str, fake_power_binaries: Path
) -> None:
    """The lookup a real spawn does finds the stand-in, not Windows."""
    assert shutil.which(binary) == str(fake_power_binaries / binary)
