"""Finding Snapgram users close by.

Coordinates are bucketed into a grid so a lookup only compares against the nine
cells around the caller instead of every user on the service. Matching is done
with the haversine distance, so the answer is a real metre count rather than a
bucket guess.

Privacy: a position is only held while the user shares it. `clear` drops it, and
lookups never return anyone whose position has been cleared.
"""

import math

EARTH_RADIUS_M = 6371000.0
DEFAULT_RADIUS_M = 500
CELL_DEGREES = 0.005  # ~550 m of latitude per cell


def haversine_m(a, b):
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def cell(lat, lon):
    return (int(math.floor(lat / CELL_DEGREES)), int(math.floor(lon / CELL_DEGREES)))


def cells_around(lat, lon, radius_m):
    """Cells to inspect: enough to cover the radius, never the whole planet."""
    span = max(1, int(math.ceil(radius_m / (EARTH_RADIUS_M * math.radians(CELL_DEGREES)))))
    row, col = cell(lat, lon)
    return [(row + dr, col + dc)
            for dr in range(-span, span + 1)
            for dc in range(-span, span + 1)]


class LocationIndex:
    """Latest known position per Snapgram Number, bucketed for lookups."""

    def __init__(self):
        self._cells = {}
        self._position = {}

    def update(self, number, lat, lon):
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError('position out of range: %s,%s' % (lat, lon))
        self.clear(number)
        bucket = cell(lat, lon)
        self._cells.setdefault(bucket, set()).add(number)
        self._position[number] = (lat, lon)

    def clear(self, number):
        position = self._position.pop(number, None)
        if position is not None:
            bucket = cell(*position)
            peers = self._cells.get(bucket)
            if peers:
                peers.discard(number)
                if not peers:
                    del self._cells[bucket]

    def position(self, number):
        return self._position.get(number)

    def nearby(self, lat, lon, radius_m=DEFAULT_RADIUS_M, exclude=()):
        """[(number, distance_m)] closest first, self and `exclude` removed."""
        skip = set(exclude)
        found = []
        for bucket in cells_around(lat, lon, radius_m):
            for number in self._cells.get(bucket, ()):
                if number in skip:
                    continue
                distance = haversine_m((lat, lon), self._position[number])
                if distance <= radius_m:
                    found.append((number, round(distance, 1)))
        found.sort(key=lambda entry: entry[1])
        return found
