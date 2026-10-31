from pathlib import Path

import pytest

from insect_frass_vision.factory import load_config, resolve_project_path


def test_factory_config_resolves_paths_from_project(tmp_path: Path):
    config_dir = tmp_path / "configs"
    config_dir.mkdir()
    config = config_dir / "factory.yaml"
    config.write_text("model: models/best.pt\n", encoding="utf-8")

    root, values = load_config(config)

    assert root == tmp_path
    assert resolve_project_path(root, values["model"]) == tmp_path / "models/best.pt"


def test_missing_factory_config_is_clear(tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="Config file not found"):
        load_config(tmp_path / "configs" / "factory.yaml")
