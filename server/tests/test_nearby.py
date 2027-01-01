"""Nearby friends: real distances, a radius, and nobody who is not sharing."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from snapgram_mtproto.nearby import LocationIndex, haversine_m

HERE = (51.5074, -0.1278)          # London, Trafalgar Square
ROOM = (51.5079, -0.1278)          # ~55 m north
STREET = (51.5124, -0.1278)        # ~550 m north
FAR = (51.5974, -0.1278)           # ~10 km north


def test_distance_is_metres():
    assert 50 < haversine_m(HERE, ROOM) < 60, haversine_m(HERE, ROOM)
    assert 9800 < haversine_m(HERE, FAR) < 10100


def test_radius_and_order():
    index = LocationIndex()
    index.update(1, *FAR)
    index.update(2, *STREET)
    index.update(3, *ROOM)
    found = index.nearby(*HERE, radius_m=1000)
    assert [number for number, _ in found] == [3, 2], found
    assert found[0][1] < found[1][1]


def test_self_and_excluded_are_not_returned():
    index = LocationIndex()
    index.update(1, *HERE)
    index.update(2, *ROOM)
    found = index.nearby(*HERE, radius_m=500, exclude=[1])
    assert [number for number, _ in found] == [2]


def test_clearing_a_position_removes_it():
    index = LocationIndex()
    index.update(7, *ROOM)
    index.clear(7)
    assert index.nearby(*HERE) == []
    assert index.position(7) is None


def test_moving_updates_the_bucket():
    index = LocationIndex()
    index.update(5, *ROOM)
    index.update(5, *FAR)
    assert index.nearby(*HERE, radius_m=500) == []
    assert index.nearby(*FAR, radius_m=100)[0][0] == 5


if __name__ == '__main__':
    test_distance_is_metres()
    test_radius_and_order()
    test_self_and_excluded_are_not_returned()
    test_clearing_a_position_removes_it()
    test_moving_updates_the_bucket()
    print('nearby ok')
