from __future__ import annotations

import heapq
import sys
from collections import deque
from dataclasses import dataclass
from pathlib import Path

Point = tuple[int, int]

DIRECTIONS: list[Point] = [(0, -1), (0, 1), (-1, 0), (1, 0)]

WALL = "#"
ROBOT = "@"
SHELTER = "S"


def read_regions(path: Path) -> list[list[str]]:
    blocks = path.read_text().split("\n\n")
    return [
        [line for line in block.split("\n") if line.strip()]
        for block in blocks
        if block.strip()
    ]


def find_tiles(region: list[str], wanted: str) -> list[Point]:
    return [
        (x, y)
        for y, row in enumerate(region)
        for x, tile in enumerate(row)
        if tile == wanted
    ]


def find_robots(region: list[str]) -> list[Point]:
    return find_tiles(region, ROBOT)


def find_shelters(region: list[str]) -> list[Point]:
    return find_tiles(region, SHELTER)


def walkable(region: list[str], point: Point) -> bool:
    x, y = point
    if not (0 <= y < len(region) and 0 <= x < len(region[y])):
        return False
    return region[y][x] != WALL


def around(region: list[str], point: Point) -> list[Point]:
    x, y = point
    return [(x + dx, y + dy) for dx, dy in DIRECTIONS if walkable(region, (x + dx, y + dy))]


def distances_from(region: list[str], start: Point) -> dict[Point, int]:
    distances = {start: 0}
    frontier = deque([start])
    while frontier:
        current = frontier.popleft()
        for neighbour in around(region, current):
            if neighbour not in distances:
                distances[neighbour] = distances[current] + 1
                frontier.append(neighbour)
    return distances


def cheapest_assignment(cost: list[list[int | None]]) -> int:
    robot_count = len(cost)
    full = (1 << robot_count) - 1
    unreachable = float("inf")
    best = [unreachable] * (1 << robot_count)
    best[0] = 0
    for used in range(1 << robot_count):
        if best[used] == unreachable:
            continue
        robot = bin(used).count("1")
        if robot == robot_count:
            continue
        for shelter in range(robot_count):
            if used >> shelter & 1:
                continue
            reached = cost[robot][shelter]
            if reached is None:
                continue
            candidate = best[used] + reached
            if candidate < best[used | (1 << shelter)]:
                best[used | (1 << shelter)] = candidate
    return best[full]


def fewest_instructions(region: list[str]) -> int:
    robots = find_robots(region)
    shelters = find_shelters(region)
    cost = []
    for robot in robots:
        distances = distances_from(region, robot)
        cost.append([distances.get(shelter) for shelter in shelters])
    return cheapest_assignment(cost)


@dataclass(frozen=True)
class Corridor:
    cells: list[Point]
    start_index: int
    shelter_indexes: frozenset[int]
    steps: list[list[int]]          # steps[index][direction] — the same index if blocked
    distance_to_shelter: list[int | None]


def corridor_of(region: list[str], robot: Point) -> Corridor:
    cells = sorted(distances_from(region, robot))
    index_of = {cell: index for index, cell in enumerate(cells)}
    shelter_indexes = frozenset(
        index for index, cell in enumerate(cells) if region[cell[1]][cell[0]] == SHELTER
    )
    distance_by_cell: dict[Point, int] = {}
    for shelter_index in shelter_indexes:
        for cell, distance in distances_from(region, cells[shelter_index]).items():
            known = distance_by_cell.get(cell)
            if known is None or distance < known:
                distance_by_cell[cell] = distance
    steps = [
        [
            index_of.get((cell[0] + dx, cell[1] + dy), index)
            for dx, dy in DIRECTIONS
        ]
        for index, cell in enumerate(cells)
    ]
    return Corridor(
        cells=cells,
        start_index=index_of[robot],
        shelter_indexes=shelter_indexes,
        steps=steps,
        distance_to_shelter=[distance_by_cell.get(cell) for cell in cells],
    )


BITS_PER_ROBOT = 12


def pack_positions(positions: list[int]) -> int:
    joint_state = 0
    for robot, position in enumerate(positions):
        joint_state |= position << (BITS_PER_ROBOT * robot)
    return joint_state


def unpack_positions(robot_count: int, joint_state: int) -> list[int]:
    mask = (1 << BITS_PER_ROBOT) - 1
    return [(joint_state >> (BITS_PER_ROBOT * robot)) & mask for robot in range(robot_count)]


def move_all(corridors: list[Corridor], joint_state: int, direction: int) -> int:
    positions = unpack_positions(len(corridors), joint_state)
    return pack_positions(
        [corridor.steps[position][direction] for corridor, position in zip(corridors, positions)]
    )


def all_sheltered(corridors: list[Corridor], joint_state: int) -> bool:
    positions = unpack_positions(len(corridors), joint_state)
    occupied = {corridor.cells[position] for corridor, position in zip(corridors, positions)}
    if len(occupied) != len(corridors):
        return False
    return all(
        position in corridor.shelter_indexes
        for corridor, position in zip(corridors, positions)
    )


def furthest_remaining(corridors: list[Corridor], joint_state: int) -> int:
    positions = unpack_positions(len(corridors), joint_state)
    furthest = 0
    for corridor, position in zip(corridors, positions):
        distance = corridor.distance_to_shelter[position]
        if distance is None:
            return 10 ** 6
        furthest = max(furthest, distance)
    return furthest


def broadcast_instructions(region: list[str]) -> int:
    corridors = [corridor_of(region, robot) for robot in find_robots(region)]
    start = pack_positions([corridor.start_index for corridor in corridors])
    if all_sheltered(corridors, start):
        return 0
    best = {start: 0}
    frontier = [(furthest_remaining(corridors, start), 0, start)]
    while frontier:
        _, steps, joint_state = heapq.heappop(frontier)
        if best.get(joint_state) != steps:
            continue                                  # superseded by a cheaper route
        for direction in range(len(DIRECTIONS)):
            nxt = move_all(corridors, joint_state, direction)
            if all_sheltered(corridors, nxt):
                return steps + 1
            if nxt in best and best[nxt] <= steps + 1:
                continue
            best[nxt] = steps + 1
            heapq.heappush(frontier, (steps + 1 + furthest_remaining(corridors, nxt), steps + 1, nxt))
    raise RuntimeError("no broadcast sequence moves every robot onto a shelter")


def main(path: Path) -> None:
    regions = read_regions(path)
    part_one = 1
    part_two = 1
    for region in regions:
        part_one *= fewest_instructions(region)
        part_two *= broadcast_instructions(region)
    print(f"part one: {part_one}")
    print(f"part two: {part_two}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "input"))
