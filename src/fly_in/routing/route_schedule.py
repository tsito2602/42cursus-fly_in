"""Store planned routes and their capacity reservations."""

from dataclasses import dataclass, field
from typing import TypeAlias
from itertools import pairwise

from fly_in.models import Connection, Zone


@dataclass(frozen=True)
class Transit:
    """Represent one turn spent moving toward a restricted zone.

    Attributes:
        origin: Name of the zone the drone left.
        destination: Name of the restricted zone being entered.
    """

    origin: str
    destination: str


Location: TypeAlias = str | Transit
Route: TypeAlias = tuple[Location, ...]
ZoneSlot: TypeAlias = tuple[int, str]
ConnectionSlot: TypeAlias = tuple[int, str, str]


@dataclass
class RouteSchedule:
    """Store drone routes and track reserved zones and connections."""

    _routes: dict[int, Route] = field(default_factory=dict)
    _zone_usage: dict[ZoneSlot, int] = field(default_factory=dict)
    _connection_usage: dict[ConnectionSlot, int] = field(default_factory=dict)

    @property
    def last_turn(self) -> int:
        """Return the final turn occupied by any registered route."""

        return max(
            (len(route) - 1 for route in self._routes.values()), default=0
        )

    @property
    def drone_ids(self) -> tuple[int, ...]:
        """Return the IDs of drones with a route, in ascending order."""

        return tuple(sorted(self._routes))

    def add_route(self, drone_id: int, route: Route) -> None:
        """Register a drone route and reserve all resources it uses.

        Args:
            drone_id: Identifier of the drone.
            route: Locations occupied by the drone on each turn, starting
                at turn 0.

        Raises:
            ValueError: If the drone already has a route.
        """

        if drone_id in self._routes:
            raise ValueError(f"Drone {drone_id} already has a route.")

        self._routes[drone_id] = route
        self._reserve_zones(route)
        self._reserve_connections(route)

    def get_route(self, drone_id: int) -> Route:
        """Return the registered route for a drone.

        Args:
            drone_id: Identifier of the drone.

        Returns:
            The route registered for the drone.

        Raises:
            ValueError: If the drone has no registered route.
        """

        if drone_id not in self._routes:
            raise ValueError(f"Drone {drone_id} does not have a route.")

        return self._routes[drone_id]

    def can_enter_zone(self, turn: int, zone: Zone) -> bool:
        """Return whether a zone has capacity at the given turn.

        Args:
            turn: Simulation turn to check.
            zone: Zone to enter.

        Returns:
            True if the zone has unlimited capacity or a free slot.
        """

        if zone.capacity is None:
            return True

        usage = self._zone_usage.get((turn, zone.name), 0)
        return usage < zone.capacity

    def can_use_connection(self, turn: int, connection: Connection) -> bool:
        """Return whether a connection has capacity at the given turn.

        Args:
            turn: Simulation turn to check.
            connection: Connection to traverse.

        Returns:
            True if the connection has a free slot.
        """

        slot = self._connection_slot(
            turn, connection.zone_a, connection.zone_b
        )

        usage = self._connection_usage.get(slot, 0)
        return usage < connection.capacity

    def _reserve_zones(self, route: Route) -> None:
        """Reserve each zone occupied by a route.

        Transit locations do not occupy a zone and are skipped.

        Args:
            route: Route whose zones are reserved.
        """

        for turn, location in enumerate(route):
            if isinstance(location, Transit):
                continue

            slot = (turn, location)
            self._zone_usage[slot] = self._zone_usage.get(slot, 0) + 1

    def _reserve_connections(self, route: Route) -> None:
        """Reserve each connection traversed by a route.

        Args:
            route: Route whose connections are reserved.
        """

        for turn, locations in enumerate(pairwise(route)):
            current, next = locations

            connection = self._connection_for_interval(current, next)
            if connection is None:
                continue

            zone_a, zone_b = connection
            slot: ConnectionSlot = self._connection_slot(turn, zone_a, zone_b)
            self._connection_usage[slot] = (
                self._connection_usage.get(slot, 0) + 1
            )

    @staticmethod
    def _connection_for_interval(
        current: Location, next: Location
    ) -> tuple[str, str] | None:
        """Return the connection used between two route locations.

        Args:
            current: Location at one turn.
            next: Location at the following turn.

        Returns:
            The endpoint names of the connection used, or None if the
            drone waits or is finishing a transit.
        """

        if isinstance(current, Transit):
            return None

        if isinstance(next, Transit):
            return next.origin, next.destination

        if current == next:
            return None

        return current, next

    @staticmethod
    def _connection_slot(
        turn: int, zone_a: str, zone_b: str
    ) -> ConnectionSlot:
        """Build a direction-independent connection reservation key.

        Args:
            turn: Simulation turn of the reservation.
            zone_a: Name of one endpoint zone.
            zone_b: Name of the other endpoint zone.

        Returns:
            A tuple of the turn and the endpoint names in sorted order.
        """

        first, second = sorted((zone_a, zone_b))
        return turn, first, second
