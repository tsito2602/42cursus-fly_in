"""Route planning functionality."""

from dataclasses import dataclass
from heapq import heappop, heappush
from typing import TypeAlias
from fly_in.models import Map
from fly_in.models import ZoneType
from .route_schedule import Location, Route, RouteSchedule, Transit


@dataclass(frozen=True)
class _SearchState:
    """Identify a zone occupied at a specific simulation turn.

    Attributes:
        turn: Simulation turn at which the zone is occupied.
        zone_name: Name of the occupied zone.
    """

    turn: int
    zone_name: str


CameFrom: TypeAlias = dict[_SearchState, _SearchState | None]


class RoutePlanner:
    """Plan conflict-free routes for every drone on a map."""

    def __init__(self, map: Map):
        """Create a planner for the given map.

        Args:
            map: Map on which the routes are planned.
        """

        self._map = map
        self._schedule = RouteSchedule()
        self._min_turns_to_goal: dict[str, int] = (
            self._calc_min_turns_to_goal()
        )

    def plan_routes(self) -> RouteSchedule | None:
        """Plan and reserve one route for each drone.

        Returns:
            The schedule containing every drone's route, or None if any
            drone cannot reach the end zone.
        """

        for drone_id in range(1, self._map.nb_drones + 1):
            route = self._find_route()

            if route is None:
                return None

            self._schedule.add_route(drone_id, route)

        return self._schedule

    def _find_route(self) -> Route | None:
        """Find the earliest valid route for the next drone.

        The search respects the capacity already reserved by the routes
        planned for previous drones.

        Returns:
            The route from the start zone to the end zone, or None if no
            valid route exists.
        """

        start = _SearchState(turn=0, zone_name=self._map.start)

        if start.zone_name not in self._min_turns_to_goal:
            return None

        candidates = [start]
        came_from: CameFrom = {start: None}

        while candidates:
            current = min(
                candidates,
                key=self._candidate_priority,
            )
            candidates.remove(current)

            if current.zone_name == self._map.end:
                return self._construct_route(came_from, current)

            for next_state in self._next_states(current):
                if next_state in came_from:
                    continue

                if next_state.zone_name not in self._min_turns_to_goal:
                    continue

                came_from[next_state] = current
                candidates.append(next_state)

        return None

    def _candidate_priority(self, state: _SearchState) -> tuple[int, bool]:
        """Rank a state by estimated arrival time and zone priority.

        Args:
            state: Search state to rank.

        Returns:
            A tuple of the estimated arrival turn and a flag that is
            False for priority zones. Smaller tuples are explored first.
        """

        estimated_turns = state.turn + self._heuristic(state)
        is_not_priority = (
            self._map.zones[state.zone_name].zone_type is not ZoneType.PRIORITY
        )

        return estimated_turns, is_not_priority

    def _construct_route(
        self, came_from: CameFrom, goal: _SearchState
    ) -> Route:
        """Rebuild a route from linked search states.

        Args:
            came_from: Predecessor of each visited search state.
            goal: Search state that reached the end zone.

        Returns:
            The route with one location per turn, including transits
            into restricted zones.
        """

        states: list[_SearchState] = []
        current: _SearchState | None = goal

        while current is not None:
            states.append(current)
            current = came_from[current]

        states.reverse()

        locations: list[Location] = [states[0].zone_name]

        for index in range(1, len(states)):
            previous = states[index - 1]
            current = states[index]

            if current.turn - previous.turn == 2:
                locations.append(
                    Transit(
                        origin=previous.zone_name,
                        destination=current.zone_name,
                    )
                )

            locations.append(current.zone_name)

        return tuple(locations)

    def _next_states(self, current: _SearchState) -> list[_SearchState]:
        """Return valid moves and waiting states after the current state.

        Args:
            current: Search state to expand.

        Returns:
            The search states reachable by one move or by waiting.
        """

        next_states: list[_SearchState] = []

        for connection in self._map.connections:
            if current.zone_name == connection.zone_a:
                destination_name = connection.zone_b
            elif current.zone_name == connection.zone_b:
                destination_name = connection.zone_a
            else:
                continue

            destination = self._map.zones[destination_name]

            if destination.zone_type is ZoneType.BLOCKED:
                continue

            arrival_turn = current.turn + self._movement_turns(
                destination_name
            )

            if not self._schedule.can_use_connection(current.turn, connection):
                continue

            if not self._schedule.can_enter_zone(arrival_turn, destination):
                continue

            next_states.append(_SearchState(arrival_turn, destination_name))

        wait_turn = current.turn + 1
        current_zone = self._map.zones[current.zone_name]

        if self._schedule.can_enter_zone(wait_turn, current_zone):
            next_states.append(_SearchState(wait_turn, current.zone_name))

        return next_states

    def _heuristic(self, state: _SearchState) -> int:
        """Estimate the remaining turns from a state to the goal.

        Args:
            state: Search state to evaluate.

        Returns:
            The minimum number of turns from the state's zone to the end
            zone.
        """

        return self._min_turns_to_goal[state.zone_name]

    def _calc_min_turns_to_goal(self) -> dict[str, int]:
        """Calculate goal-distance estimates for all reachable zones.

        Capacity limits are ignored, so the estimates are lower bounds.

        Returns:
            The minimum number of turns to the end zone keyed by zone
            name. Zones that cannot reach the end zone are omitted.
        """

        min_turns = {self._map.end: 0}
        candidates = [(0, self._map.end)]

        while candidates:
            turns, current_zone_name = heappop(candidates)

            if turns != min_turns[current_zone_name]:
                continue

            for connection in self._map.connections:
                if current_zone_name == connection.zone_a:
                    neighbor_zone_name = connection.zone_b
                elif current_zone_name == connection.zone_b:
                    neighbor_zone_name = connection.zone_a
                else:
                    continue

                current_zone = self._map.zones[current_zone_name]
                neighbor_zone = self._map.zones[neighbor_zone_name]

                if (
                    current_zone.zone_type is ZoneType.BLOCKED
                    or neighbor_zone.zone_type is ZoneType.BLOCKED
                ):
                    continue

                new_turns = turns + self._movement_turns(current_zone_name)
                known_turns = min_turns.get(neighbor_zone_name)
                if known_turns is not None and known_turns <= new_turns:
                    continue

                min_turns[neighbor_zone_name] = new_turns
                heappush(candidates, (new_turns, neighbor_zone_name))

        return min_turns

    def _movement_turns(self, destination_name: str) -> int:
        """Return the turn cost of entering a destination zone.

        Args:
            destination_name: Name of the zone being entered.

        Returns:
            2 for a restricted zone, otherwise 1.
        """

        destination = self._map.zones[destination_name]
        if destination.zone_type is ZoneType.RESTRICTED:
            return 2

        return 1
