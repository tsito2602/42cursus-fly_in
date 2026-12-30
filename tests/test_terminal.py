import pytest

from fly_in.models import Map, Zone, ZoneRole
from fly_in.rendering import render_schedule
from fly_in.rendering.terminal import FG_RGB, RESET
from fly_in.routing import RouteSchedule, Transit


def make_map(colors: dict[str, str | None] | None = None) -> Map:
    colors = colors or {}
    roles = {
        "start": ZoneRole.START,
        "hub": ZoneRole.HUB,
        "restricted": ZoneRole.HUB,
        "goal": ZoneRole.END,
    }
    zones = {
        name: Zone(
            name=name,
            x=index,
            y=0,
            zone_role=role,
            color=colors.get(name),
        )
        for index, (name, role) in enumerate(roles.items())
    }
    return Map(
        nb_drones=1,
        zones=zones,
        connections=[],
        start="start",
        end="goal",
    )


def ansi(rgb: tuple[int, int, int]) -> str:
    r, g, b = rgb
    return f"{FG_RGB}{r};{g};{b}m"


def test_renders_movements_by_turn(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(1, ("start", "hub", "goal"))
    schedule.add_route(2, ("start", "start", "hub", "goal"))

    render_schedule(make_map(), schedule)

    assert capsys.readouterr().out == (
        "D1-hub\n"
        "D1-goal D2-hub\n"
        "D2-goal\n"
    )


def test_renders_transit_as_a_connection(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(
        1,
        ("start", Transit("start", "restricted"), "restricted", "goal"),
    )

    render_schedule(make_map(), schedule)

    assert capsys.readouterr().out == (
        "D1-start-restricted\n"
        "D1-restricted\n"
        "D1-goal\n"
    )


def test_the_initial_placement_is_not_printed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(1, ("start", "goal"))

    render_schedule(make_map(), schedule)

    assert capsys.readouterr().out == "D1-goal\n"


def test_a_waiting_drone_is_omitted_from_its_turn(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(1, ("start", "start", "goal"))
    schedule.add_route(2, ("start", "goal"))

    render_schedule(make_map(), schedule)

    assert capsys.readouterr().out == (
        "D2-goal\n"
        "D1-goal\n"
    )


def test_a_delivered_drone_is_no_longer_tracked(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(1, ("start", "goal"))
    schedule.add_route(2, ("start", "hub", "goal"))

    render_schedule(make_map(), schedule)

    assert capsys.readouterr().out == (
        "D1-goal D2-hub\n"
        "D2-goal\n"
    )


def test_drones_are_listed_in_ascending_id_order(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(3, ("start", "goal"))
    schedule.add_route(1, ("start", "goal"))
    schedule.add_route(2, ("start", "goal"))

    render_schedule(make_map(), schedule)

    assert capsys.readouterr().out == "D1-goal D2-goal D3-goal\n"


def test_no_output_is_produced_without_any_movement(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(1, ("start",))

    render_schedule(make_map(), schedule)

    assert "D" not in capsys.readouterr().out


def test_a_colored_zone_is_wrapped_in_ansi_codes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(1, ("start", "goal"))

    render_schedule(make_map({"goal": "red"}), schedule)

    assert capsys.readouterr().out == (
        f"D1-{ansi((255, 0, 0))}goal{RESET}\n"
    )


def test_an_unknown_color_is_printed_without_ansi_codes(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(1, ("start", "goal"))

    render_schedule(make_map({"goal": "not-a-color"}), schedule)

    assert capsys.readouterr().out == "D1-goal\n"


def test_transit_endpoints_use_their_own_colors(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(
        1,
        ("start", Transit("start", "restricted"), "restricted"),
    )

    render_schedule(
        make_map({"start": "green", "restricted": "blue"}),
        schedule,
    )

    green = f"{ansi((0, 128, 0))}start{RESET}"
    blue = f"{ansi((0, 0, 255))}restricted{RESET}"
    assert capsys.readouterr().out == (
        f"D1-{green}-{blue}\n"
        f"D1-{blue}\n"
    )


def test_a_rainbow_zone_colors_each_character(
    capsys: pytest.CaptureFixture[str],
) -> None:
    schedule = RouteSchedule()
    schedule.add_route(1, ("start", "hub"))

    render_schedule(make_map({"hub": "rainbow"}), schedule)

    expected = (
        f"{ansi((255, 0, 0))}h"
        f"{ansi((255, 165, 0))}u"
        f"{ansi((255, 255, 0))}b"
        f"{RESET}"
    )
    assert capsys.readouterr().out == f"D1-{expected}\n"
