from pathlib import Path

from insect_frass_vision.data.validate_dataset import validate_label


def test_valid_polygon(tmp_path: Path):
    label = tmp_path / "sample.txt"
    label.write_text("0 0.1 0.1 0.8 0.1 0.5 0.9\n", encoding="utf-8")
    assert validate_label(label) == []


def test_invalid_coordinate(tmp_path: Path):
    label = tmp_path / "sample.txt"
    label.write_text("1 0.1 0.1 1.2 0.1 0.5 0.9\n", encoding="utf-8")
    assert "coordinates" in validate_label(label)[0]

