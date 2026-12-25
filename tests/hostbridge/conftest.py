"""Fixtures shared by the host bridge suite."""

from __future__ import annotations

from pathlib import Path

import pytest

from tempest_hostbridge import HostBridge, HostBridgeConfig


@pytest.fixture
def config(tmp_path: Path) -> HostBridgeConfig:
    """A config allowing exactly one writable directory.

    Args:
        tmp_path (Path): pytest's per-test temporary directory.

    Returns:
        HostBridgeConfig: Config whose only allowed base is ``tmp_path``.
    """
    return HostBridgeConfig(allowed_base_paths=(str(tmp_path),))


@pytest.fixture
def bridge(config: HostBridgeConfig) -> HostBridge:
    """A bridge over the temp-directory config.

    Args:
        config (HostBridgeConfig): The confined config.

    Returns:
        HostBridge: The bridge under test.
    """
    return HostBridge(config)
