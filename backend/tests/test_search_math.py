"""Unit tests for distance and ETA calculations in app.services.search."""

import pytest

from app.services.search import (
    DEFAULT_TRAVEL_MINUTES,
    estimate_eta_minutes,
    estimate_travel_minutes,
    haversine_km,
)


def test_haversine_same_point_is_zero() -> None:
    assert haversine_km(19.076, 72.8777, 19.076, 72.8777) == pytest.approx(0.0, abs=1e-6)


def test_haversine_known_distance_mumbai_to_pune() -> None:
    # Straight-line distance between Mumbai and Pune is roughly ~118-120 km
    km = haversine_km(19.0760, 72.8777, 18.5204, 73.8567)
    assert 115.0 < km < 125.0


def test_estimate_travel_minutes_defaults_when_user_coords_missing() -> None:
    km, travel = estimate_travel_minutes(19.076, 72.8777, None, None)
    assert km is None
    assert travel == DEFAULT_TRAVEL_MINUTES


def test_estimate_travel_minutes_has_minimum_floor() -> None:
    # Very close restaurant (same coordinates) still takes at least 5 minutes
    km, travel = estimate_travel_minutes(19.076, 72.8777, 19.076, 72.8777)
    assert km == 0.0
    assert travel == 5


def test_estimate_eta_minutes_adds_prep_and_travel() -> None:
    eta = estimate_eta_minutes(20, 19.076, 72.8777, 19.076, 72.8777)
    assert eta == 25  # 20 prep + 5 minimum travel
