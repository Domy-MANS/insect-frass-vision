import numpy as np

from insect_frass_vision.infer import (choose_and_orient_block,
                                       exclude_forbidden_area, nearest_path_index,
                                       plan_coverage_path, resample_path)


def test_coverage_path_stays_inside_mask_and_serpentines():
    mask = np.zeros((50, 60), dtype=np.uint8)
    mask[5:45, 10:50] = 1
    path = plan_coverage_path(mask, spacing=10)
    assert path
    assert all(mask[y, x] == 1 for x, y in path)
    first_rows = {}
    for x, y in path:
        first_rows.setdefault(y, []).append(x)
    rows = list(first_rows.values())
    assert rows[0][0] < rows[0][-1]
    assert rows[1][0] > rows[1][-1]


def test_coverage_path_ignores_small_noise():
    mask = np.zeros((30, 30), dtype=np.uint8)
    mask[2:5, 2:5] = 1
    assert plan_coverage_path(mask, min_area=10) == []


def test_forbidden_area_and_clearance_are_excluded():
    target = np.ones((25, 25), dtype=np.uint8)
    forbidden = np.zeros_like(target)
    forbidden[12, 12] = 1
    safe = exclude_forbidden_area(target, forbidden, clearance=2)
    assert not safe[12, 12]
    assert not safe[12, 14]
    assert safe[12, 15]


def test_nearest_path_index_uses_reference_position():
    path = [(0, 0), (20, 20), (100, 100)]
    assert nearest_path_index(path, (18.0, 19.0)) == 1
    assert nearest_path_index(path, None) == 0


def test_choose_block_uses_nearest_region_and_endpoint():
    blocks = [[(0, 0), (10, 0)], [(80, 80), (100, 100)]]
    assert choose_and_orient_block(blocks, (98, 99)) == [(100, 100), (80, 80)]


def test_resample_path_preserves_order_and_endpoints():
    path = [(index, 0) for index in range(20)]
    sampled = resample_path(path, 5)
    assert len(sampled) == 5
    assert sampled[0] == path[0]
    assert sampled[-1] == path[-1]
    assert sampled == sorted(sampled)
