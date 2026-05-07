"""
common.grid
───────────
좌표(lat/lng) ↔ 그리드 셀 변환 유틸. 백엔드 단일 진실 원천(SSoT).

핵심 원칙:
- 변환 상수(m_per_deg_lat/lng, cell_size_m, origin_*)는 모두 Store에 저장된 값을 사용한다.
- 클라이언트도 동일 공식을 쓰므로 양쪽이 산출하는 셀 ID가 일치한다.
- 모델 import는 함수 내부에서 (순환 import 회피).

참조: 설계 문서 §2-2, §2-3
"""

import math
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from stores.models import Store


# 셀 ID 형식: "{grid_x}_{grid_y}" — 음수 허용
_CELL_RE = re.compile(r'^(-?\d+)_(-?\d+)$')


def meters_per_deg(lat: float) -> tuple[float, float]:
    """
    WGS84 근사식 — 위도 기준 1도당 미터 (lat 방향, lng 방향).
    소형 매장 범위(수백 미터) 내에서는 상수로 취급해도 무방하므로
    Store에 저장된 값을 우선 사용하고, 본 함수는 신규 Store 등록 시 자동 채움용.
    """
    lat_rad = math.radians(lat)
    m_per_deg_lat = (
        111132.92
        - 559.82 * math.cos(2 * lat_rad)
        + 1.175 * math.cos(4 * lat_rad)
        - 0.0023 * math.cos(6 * lat_rad)
    )
    m_per_deg_lng = (
        111412.84 * math.cos(lat_rad)
        - 93.5 * math.cos(3 * lat_rad)
        + 0.118 * math.cos(5 * lat_rad)
    )
    return m_per_deg_lat, m_per_deg_lng


def to_cell(store: 'Store', lat: float, lng: float) -> tuple[int, int]:
    """좌표 → 셀. 클라이언트 동일 공식과 일치."""
    dx_m = (lng - store.grid_origin_lng) * store.m_per_deg_lng
    dy_m = (lat - store.grid_origin_lat) * store.m_per_deg_lat
    # Python의 // 는 floor division — 음수에서도 floor (-1.1 // 1 = -2)
    return int(dx_m // store.grid_cell_size_m), int(dy_m // store.grid_cell_size_m)


def cell_center(store: 'Store', grid_x: int, grid_y: int) -> tuple[float, float]:
    """셀의 중심 좌표 — 응답 시 `point` 필드 채움용."""
    dx_m = (grid_x + 0.5) * store.grid_cell_size_m
    dy_m = (grid_y + 0.5) * store.grid_cell_size_m
    return (
        store.grid_origin_lat + dy_m / store.m_per_deg_lat,
        store.grid_origin_lng + dx_m / store.m_per_deg_lng,
    )


def parse_cells_param(value: str, max_cells: int = 50) -> list[tuple[int, int]]:
    """
    `?cells=12_34,12_35,13_34` 쿼리 파라미터 파싱.
    - 잘못된 토큰은 무시
    - max_cells 초과 시 ValueError
    """
    if not value:
        return []
    out: list[tuple[int, int]] = []
    for token in value.split(','):
        token = token.strip()
        if not token:
            continue
        m = _CELL_RE.match(token)
        if not m:
            continue
        out.append((int(m.group(1)), int(m.group(2))))
    if len(out) > max_cells:
        raise ValueError(f'cells parameter exceeds max_cells={max_cells}')
    return out


def cells_within_radius(
    store: 'Store',
    lat: float,
    lng: float,
    radius_m: float,
) -> list[tuple[int, int]]:
    """
    좌표 기준 반경 m 안의 모든 셀 (정사각 영역).
    실제 거리 필터링은 호출자가 추가로 수행 (이 함수는 후보군만).
    """
    center_x, center_y = to_cell(store, lat, lng)
    radius_cells = math.ceil(radius_m / store.grid_cell_size_m)
    return [
        (x, y)
        for y in range(center_y - radius_cells, center_y + radius_cells + 1)
        for x in range(center_x - radius_cells, center_x + radius_cells + 1)
    ]


def is_within_bbox(store: 'Store', lat: float, lng: float) -> bool:
    """
    매장 bbox 내부 여부. bbox 미설정 매장은 True (검증 스킵).
    메모 작성 API에서 좌표 검증에 사용.
    """
    if store.bbox_min_lat is None:
        return True
    return (
        store.bbox_min_lat <= lat <= store.bbox_max_lat
        and store.bbox_min_lng <= lng <= store.bbox_max_lng
    )


def format_cell_id(grid_x: int, grid_y: int) -> str:
    """셀 ID 직렬화 — `{x}_{y}`."""
    return f'{grid_x}_{grid_y}'
