from dataclasses import dataclass
from math import isfinite
from typing import Iterable


SUPPORTED_VEHICLE_TYPES = frozenset({"bicycle", "motorbike", "car"})
INITIAL_SEARCH_RADIUS_KM = 5.0
MAX_SEARCH_RADIUS_KM = 15.0


@dataclass(frozen=True)
class RiderCandidate:
    rider_id: str
    vehicle_type: str
    distance_km: float
    eta_minutes: float
    zone_id: str
    is_active: bool = True
    is_available: bool = True


def rank_rider_candidates(
    candidates: Iterable[RiderCandidate],
    *,
    zone_id: str | None = None,
    initial_radius_km: float = INITIAL_SEARCH_RADIUS_KM,
    maximum_radius_km: float = MAX_SEARCH_RADIUS_KM,
) -> list[RiderCandidate]:
    if (
        not isfinite(initial_radius_km)
        or not isfinite(maximum_radius_km)
        or initial_radius_km < 0
        or maximum_radius_km < initial_radius_km
    ):
        raise ValueError("Search radii must be finite and ordered.")

    eligible = [
        rider
        for rider in candidates
        if rider.is_active
        and rider.is_available
        and (zone_id is None or rider.zone_id == zone_id)
        and rider.vehicle_type in SUPPORTED_VEHICLE_TYPES
        and isfinite(rider.distance_km)
        and isfinite(rider.eta_minutes)
        and 0 <= rider.distance_km <= maximum_radius_km
        and rider.eta_minutes >= 0
    ]

    def rank_key(rider: RiderCandidate) -> tuple[float, float, str]:
        return (
            rider.eta_minutes,
            rider.distance_km,
            rider.rider_id.casefold(),
        )

    nearby = sorted(
        (rider for rider in eligible if rider.distance_km <= initial_radius_km),
        key=rank_key,
    )
    expanded = sorted(
        (rider for rider in eligible if rider.distance_km > initial_radius_km),
        key=rank_key,
    )
    return nearby + expanded
