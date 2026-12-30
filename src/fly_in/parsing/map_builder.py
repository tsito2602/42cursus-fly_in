"""Accumulate parsed map values and enforce map-wide constraints."""

from dataclasses import dataclass, field

from fly_in.models import Connection, Map, Zone

SINGLE_FIELDS = {"nb_drones", "start_hub", "end_hub"}


@dataclass
class MapBuilder:
    """Accumulate parsed values and build a validated map.

    Attributes:
        nb_drones: Parsed drone count, or None if not yet defined.
        zones: Parsed zones keyed by their names.
        connections: Parsed connections in definition order.
        start: Name of the start zone, or None if not yet defined.
        end: Name of the end zone, or None if not yet defined.
        seen_fields: Single-occurrence fields that have been parsed.
        seen_connections: Endpoint pairs of the added connections.
    """

    nb_drones: int | None = None
    zones: dict[str, Zone] = field(default_factory=dict)
    connections: list[Connection] = field(default_factory=list)
    start: str | None = None
    end: str | None = None
    seen_fields: set[str] = field(default_factory=set)
    seen_connections: set[frozenset[str]] = field(default_factory=set)

    def set_nb_drones(self, value: int) -> None:
        """Set the drone count after checking for a duplicate field.

        Args:
            value: Number of drones in the simulation.

        Raises:
            ValueError: If the drone count has already been set.
        """

        self._mark_single_field("nb_drones")
        self.nb_drones = value

    def add_zone(self, key: str, zone: Zone) -> None:
        """Add a zone and update the start or end reference if needed.

        Args:
            key: Field key, one of ``start_hub``, ``end_hub`` or ``hub``.
            zone: Zone to add.

        Raises:
            ValueError: If a single-occurrence field is repeated or the
                zone name is already used.
        """

        self._mark_single_field(key)

        if zone.name in self.zones:
            raise ValueError(f"Duplicate zone name: '{zone.name}'")

        self.zones[zone.name] = zone

        if key == "start_hub":
            self.start = zone.name
        elif key == "end_hub":
            self.end = zone.name

    def add_connection(self, connection: Connection) -> None:
        """Add a connection after checking map-wide constraints.

        Args:
            connection: Connection to add.

        Raises:
            ValueError: If an endpoint refers to an undefined zone or the
                connection duplicates an existing one.
        """

        endpoints = frozenset((connection.zone_a, connection.zone_b))
        unknown = endpoints - self.zones.keys()

        if unknown:
            names = ", ".join(sorted(unknown))
            raise ValueError(
                "Connection references zones that have not "
                f"been defined: {names}"
            )

        if endpoints in self.seen_connections:
            raise ValueError(
                "Duplicate connection: "
                f"{connection.zone_a}-{connection.zone_b}"
            )

        self.seen_connections.add(endpoints)
        self.connections.append(connection)

    def _mark_single_field(self, key: str) -> None:
        """Reject a repeated field that may appear only once.

        Args:
            key: Field key being parsed.

        Raises:
            ValueError: If ``key`` may appear only once and has already
                been seen.
        """

        if key not in SINGLE_FIELDS:
            return

        if key in self.seen_fields:
            raise ValueError(f"Duplicate field: '{key}'")

        self.seen_fields.add(key)

    def build(self) -> Map:
        """Build and validate a map from the accumulated values.

        Returns:
            The validated map.

        Raises:
            pydantic.ValidationError: If the accumulated values do not
                form a valid map.
        """

        parsed_data: dict[str, object] = {
            "zones": self.zones,
            "connections": self.connections,
        }

        if self.nb_drones is not None:
            parsed_data["nb_drones"] = self.nb_drones
        if self.start is not None:
            parsed_data["start"] = self.start
        if self.end is not None:
            parsed_data["end"] = self.end

        return Map.model_validate(parsed_data)
