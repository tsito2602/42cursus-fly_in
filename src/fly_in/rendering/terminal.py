"""Render a route schedule as terminal output."""

from fly_in.models.map import Map
from fly_in.routing import RouteSchedule, Transit

RGB_COLORS: dict[str, tuple[int, int, int]] = {
    "black": (0, 0, 0),
    "blue": (0, 0, 255),
    "brown": (165, 42, 42),
    "crimson": (220, 20, 60),
    "cyan": (0, 255, 255),
    "darkred": (139, 0, 0),
    "gold": (255, 215, 0),
    "green": (0, 128, 0),
    "lime": (0, 255, 0),
    "magenta": (255, 0, 255),
    "maroon": (128, 0, 0),
    "orange": (255, 165, 0),
    "purple": (128, 0, 128),
    "red": (255, 0, 0),
    "violet": (238, 130, 238),
    "yellow": (255, 255, 0),
}

RAINBOW: list[str] = [
    "red",
    "orange",
    "yellow",
    "green",
    "blue",
    "purple",
]

FG_RGB = "\033[38;2;"
RESET = "\033[0m"


def render_schedule(map: Map, schedule: RouteSchedule) -> None:
    """Print all drone movements grouped by simulation turn.

    Each output line lists the drones that moved during one turn.

    Args:
        map: Map that provides the zone colors.
        schedule: Planned routes to render.
    """

    lines: list[str] = []

    for turn in range(1, schedule.last_turn + 1):
        line: list[str] = []

        for drone_id in schedule.drone_ids:
            route = schedule.get_route(drone_id)

            if len(route) <= turn:
                continue

            previous = route[turn - 1]
            current = route[turn]

            if current == previous:
                continue

            if isinstance(current, Transit):
                location = (
                    f"{_colorize_zone(current.origin, map)}-"
                    f"{_colorize_zone(current.destination, map)}"
                )
            else:
                location = _colorize_zone(current, map)

            line.append(f"D{drone_id}-{location}")

        lines.append(" ".join(line))

    print("\n".join(lines))


def _colorize_zone(zone_name: str, map: Map) -> str:
    """Return the zone name wrapped in ANSI codes for its map color.

    Args:
        zone_name: Name of the zone to colorize.
        map: Map that provides the zone color.

    Returns:
        The zone name with 24-bit ANSI color codes, or the plain name
        if the zone has no supported color.
    """

    color = map.zones[zone_name].color

    if color == "rainbow":
        out: list[str] = []
        for i, char in enumerate(zone_name):
            r, g, b = RGB_COLORS[RAINBOW[i % len(RAINBOW)]]
            out.append(f"{FG_RGB}{r};{g};{b}m{char}")
        return "".join(out) + RESET

    if color is None or color not in RGB_COLORS:
        return zone_name

    r, g, b = RGB_COLORS[color]
    return f"{FG_RGB}{r};{g};{b}m{zone_name}{RESET}"
