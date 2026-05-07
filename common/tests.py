"""
common.tests
────────────
common.grid 유틸 단위 테스트. DB 불필요 → SimpleTestCase.
"""

from types import SimpleNamespace

from django.test import SimpleTestCase

from common.grid import (
    cell_center,
    cells_within_radius,
    format_cell_id,
    is_within_bbox,
    meters_per_deg,
    parse_cells_param,
    to_cell,
)


def fake_store(**overrides):
    """Store 인스턴스 대신 사용할 SimpleNamespace (속성만 사용하면 충분)."""
    defaults = dict(
        grid_origin_lat=37.555,
        grid_origin_lng=126.922,
        grid_cell_size_m=10,
        m_per_deg_lat=111320.0,
        m_per_deg_lng=88370.5,
        bbox_min_lat=37.555,
        bbox_max_lat=37.5575,
        bbox_min_lng=126.922,
        bbox_max_lng=126.925,
    )
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


class MetersPerDegTests(SimpleTestCase):
    def test_korean_latitude_reasonable(self):
        m_lat, m_lng = meters_per_deg(37.555)
        # 위도 1도 = ~111km (위도에 따라 ±200m)
        self.assertAlmostEqual(m_lat, 111000, delta=500)
        # 경도 1도 = 111km × cos(lat) ≈ 88km
        self.assertAlmostEqual(m_lng, 88300, delta=500)


class ToCellTests(SimpleTestCase):
    def test_origin_maps_to_zero_zero(self):
        store = fake_store()
        self.assertEqual(to_cell(store, 37.555, 126.922), (0, 0))

    def test_point_inside_first_cell(self):
        store = fake_store()
        # 5m 안쪽 — 같은 셀
        offset = 5
        lat = store.grid_origin_lat + offset / store.m_per_deg_lat
        lng = store.grid_origin_lng + offset / store.m_per_deg_lng
        self.assertEqual(to_cell(store, lat, lng), (0, 0))

    def test_past_cell_boundary(self):
        store = fake_store()
        offset = 11  # > cell_size
        lng = store.grid_origin_lng + offset / store.m_per_deg_lng
        self.assertEqual(to_cell(store, store.grid_origin_lat, lng), (1, 0))

    def test_negative_cells_use_floor(self):
        store = fake_store()
        # -11m / 10m = -1.1 → floor = -2
        lat = store.grid_origin_lat - 11 / store.m_per_deg_lat
        lng = store.grid_origin_lng - 11 / store.m_per_deg_lng
        self.assertEqual(to_cell(store, lat, lng), (-2, -2))


class CellCenterTests(SimpleTestCase):
    def test_round_trip(self):
        store = fake_store()
        for x in range(-3, 4):
            for y in range(-3, 4):
                lat, lng = cell_center(store, x, y)
                self.assertEqual(to_cell(store, lat, lng), (x, y))


class ParseCellsParamTests(SimpleTestCase):
    def test_basic(self):
        self.assertEqual(
            parse_cells_param('12_34,12_35,13_34'),
            [(12, 34), (12, 35), (13, 34)],
        )

    def test_negative(self):
        self.assertEqual(parse_cells_param('-3_-5'), [(-3, -5)])

    def test_skips_invalid(self):
        self.assertEqual(
            parse_cells_param('12_34,abc,12_35'),
            [(12, 34), (12, 35)],
        )

    def test_handles_whitespace(self):
        self.assertEqual(
            parse_cells_param(' 12_34 , , 13_34 '),
            [(12, 34), (13, 34)],
        )

    def test_empty_input(self):
        self.assertEqual(parse_cells_param(''), [])

    def test_max_cells_exceeded(self):
        s = ','.join(f'{i}_0' for i in range(60))
        with self.assertRaises(ValueError):
            parse_cells_param(s, max_cells=50)


class CellsWithinRadiusTests(SimpleTestCase):
    def test_zero_radius_returns_single_cell(self):
        store = fake_store()
        cells = cells_within_radius(store, 37.555, 126.922, 0)
        self.assertEqual(cells, [(0, 0)])

    def test_radius_15m_returns_3x3(self):
        store = fake_store()
        # 15m / 10m = 1.5 → ceil = 2 → (2*2+1)^2 = 25
        cells = cells_within_radius(store, 37.555, 126.922, 15)
        self.assertEqual(len(cells), 25)


class IsWithinBboxTests(SimpleTestCase):
    def test_point_inside(self):
        store = fake_store()
        self.assertTrue(is_within_bbox(store, 37.5563, 126.9234))

    def test_point_outside(self):
        store = fake_store()
        self.assertFalse(is_within_bbox(store, 37.5400, 126.9000))

    def test_no_bbox_always_true(self):
        store = fake_store(bbox_min_lat=None, bbox_max_lat=None,
                           bbox_min_lng=None, bbox_max_lng=None)
        self.assertTrue(is_within_bbox(store, 0, 0))


class FormatCellIdTests(SimpleTestCase):
    def test_positive(self):
        self.assertEqual(format_cell_id(12, 34), '12_34')

    def test_negative(self):
        self.assertEqual(format_cell_id(-3, 5), '-3_5')
