#!/usr/bin/env python3
"""A tiny artificial-life world on a GitHub contribution graph, drawn as an animated SVG.

    life.py USER FOLDER                 reads the graph with $GH_TOKEN
    life.py --calendar FILE FOLDER      reads a saved answer instead

Each day with contributions starts one creature and is richer ground. The sun crosses the year and grows food from the
soil; creatures eat, move, split, change color a little and die. All energy is a whole number and none is ever made or
lost: what a creature spends goes back to the soil, and every step checks the sum. The same graph gives the same world.
Standard library only.
"""
import json
import os
import random
import sys
import urllib.request

STEPS, SECONDS = 200, 50       # one loop
DAY, BAND = 100, 12            # steps for the sun to cross, and how many weeks it lights to each side
SPLIT, MOST = 12, 90           # the energy at which a creature splits, and the most that live at once
PITCH, SIZE, LEFT, TOP = 14, 11, 12, 12
LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
THEMES = {
    "life.svg": {"empty": "#ebedf0", "ground": ["#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"],
                 "food": "#2da44e", "sun": "#f5b301", "light": 42, "edge": "#ffffff"},
    "life-dark.svg": {"empty": "#161b22", "ground": ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"],
                      "food": "#2ea043", "sun": "#ffd866", "light": 66, "edge": "#0d1117"},
}
QUERY = """query($user: String!) { user(login: $user) { contributionsCollection { contributionCalendar {
  weeks { contributionDays { weekday contributionCount contributionLevel } } } } } }"""


def fetch(user):
    body = json.dumps({"query": QUERY, "variables": {"user": user}}).encode()
    request = urllib.request.Request("https://api.github.com/graphql", body, {
        "Authorization": "bearer " + os.environ["GH_TOKEN"], "User-Agent": "contribution-life"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.load(answer)


def cells(answer):
    """(week, weekday) -> level from 0 to 4."""
    weeks = answer["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {(x, day["weekday"]): LEVELS.index(day["contributionLevel"])
            for x, week in enumerate(weeks) for day in week["contributionDays"]}


class World:
    def __init__(self, levels):
        self.levels = levels
        self.width = 1 + max(x for x, _ in levels)
        self.random = random.Random(repr(sorted(levels.items())))
        self.most = {at: 2 if level == 0 else 3 + level for at, level in levels.items()}
        self.food = {at: 0 if level == 0 else self.most[at] for at, level in levels.items()}
        self.soil = len(levels)
        self.creatures, self.tracks = [], []
        for at in sorted(at for at, level in levels.items() if level):
            self.born(at, 6, self.random.randrange(360), 0)
        self.total = self.energy()

    def energy(self):
        return self.soil + sum(self.food.values()) + sum(it["energy"] for it in self.creatures)

    def born(self, at, energy, hue, step):
        it = {"at": at, "energy": energy, "hue": hue % 360, "born": step, "died": None, "path": [(step, at)]}
        self.creatures.append(it)
        self.tracks.append(it)

    def sun(self, step):
        """The week over which the sun stands. It starts at the newest one, where the work is, and goes back in time."""
        return self.width - 1 + BAND - (step % DAY) * (self.width + 2 * BAND) / DAY

    def near(self, at):
        around = [(at[0] + dx, at[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
        taken = {it["at"] for it in self.creatures}
        return [it for it in around if it in self.food and it not in taken]

    def step(self, step):
        sun = self.sun(step)
        for at in sorted(self.food):
            if abs(at[0] - sun) <= BAND and self.soil and self.food[at] < self.most[at] and self.random.randrange(4) == 0:
                self.soil -= 1
                self.food[at] += 1
        for it in list(self.creatures):
            if step % 5 == 0:
                it["energy"] -= 1
                self.soil += 1
            if it["energy"] == 0:
                it["died"] = step
                self.creatures.remove(it)
                continue
            bite = min(2, self.food[it["at"]])
            self.food[it["at"]] -= bite
            it["energy"] += bite
            free = self.near(it["at"])
            if it["energy"] >= SPLIT and free and len(self.creatures) < MOST:
                half = it["energy"] // 2
                it["energy"] -= half
                self.born(self.random.choice(free), half, it["hue"] + self.random.randrange(-24, 25), step)
            elif not self.food[it["at"]] and free:
                best = max(self.food[at] for at in free)
                it["at"] = self.random.choice([at for at in free if self.food[at] == best])
                it["path"].append((step, it["at"]))
        assert self.energy() == self.total, "energy was made or lost"


def number(value):
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def animate(attribute, points, mode):
    """`points` is (step, value). SVG wants the first at 0 and, unless the mode is discrete, the last at 1."""
    points = [(step / STEPS, value) for step, value in points]
    if points[0][0] > 0:
        points.insert(0, (0, points[0][1]))
    if points[-1][0] < 1:
        points.append((1, points[-1][1]))
    return (f'<animate attributeName="{attribute}" dur="{SECONDS}s" repeatCount="indefinite" calcMode="{mode}" '
            f'keyTimes="{";".join(number(at) for at, _ in points)}" values="{";".join(str(v) for _, v in points)}"/>')


def moves(path, axis, origin):
    """Stay, then glide during the one step before each move."""
    points = [(path[0][0], origin + PITCH * path[0][1][axis])]
    for (_, old), (step, new) in zip(path, path[1:]):
        if old[axis] != new[axis]:
            if points[-1][0] < step - 1:
                points.append((step - 1, origin + PITCH * old[axis]))
            points.append((step, origin + PITCH * new[axis]))
    return points


def draw(levels, theme):
    world = World(levels)
    meals = {at: [(0, amount)] for at, amount in world.food.items()}
    most_alive = len(world.creatures)
    for step in range(1, STEPS):
        world.step(step)
        most_alive = max(most_alive, len(world.creatures))
        for at, amount in world.food.items():
            if meals[at][-1][1] != amount:
                meals[at].append((step, amount))
    width, height = 2 * LEFT + PITCH * world.width - (PITCH - SIZE), 2 * TOP + PITCH * 7 - (PITCH - SIZE)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           f'role="img"><title>A small world of creatures living on a contribution graph</title>',
           f'<defs><linearGradient id="sun"><stop offset="0" stop-color="{theme["sun"]}" stop-opacity="0"/>'
           f'<stop offset=".5" stop-color="{theme["sun"]}" stop-opacity=".22"/>'
           f'<stop offset="1" stop-color="{theme["sun"]}" stop-opacity="0"/></linearGradient></defs>']
    fade = animate("opacity", [(0, 0), (3, 1), (STEPS - 5, 1), (STEPS, 0)], "linear")
    for (x, y), level in sorted(levels.items()):
        left, top = LEFT + PITCH * x, TOP + PITCH * y
        out.append(f'<rect x="{left}" y="{top}" width="{SIZE}" height="{SIZE}" rx="2" fill="{theme["ground"][level]}"/>')
        if len(meals[x, y]) > 1:
            shown = [(step, number(0.45 * amount / world.most[x, y])) for step, amount in meals[x, y]]
            out.append(f'<rect x="{left}" y="{top}" width="{SIZE}" height="{SIZE}" rx="2" fill="{theme["food"]}" '
                       f'fill-opacity="{shown[0][1]}">{animate("fill-opacity", shown, "discrete")}</rect>')
    middle = LEFT + SIZE / 2
    band = 2 * BAND * PITCH
    first, last = (int(middle + PITCH * week - band / 2) for week in (world.width - 1 + BAND, -BAND))
    out.append(f'<rect y="0" x="{first}" width="{band}" height="{height}" fill="url(#sun)"><animate attributeName="x" '
               f'dur="{number(SECONDS * DAY / STEPS)}s" repeatCount="indefinite" values="{first};{last}"/></rect>')
    out.append(f"<g>{fade}")
    for it in world.tracks:
        born, died = it["born"], it["died"] or STEPS
        seen = ([(0, 0), (born, 1)] if born else [(0, 1)]) + ([(died, 0)] if it["died"] else [])
        x, y = moves(it["path"], 0, middle), moves(it["path"], 1, TOP + SIZE / 2)
        out.append(f'<circle r="4" cx="{x[0][1]}" cy="{y[0][1]}" fill="hsl({it["hue"]} 85% {theme["light"]}%)" '
                   f'stroke="{theme["edge"]}" opacity="{seen[0][1]}">'
                   + (animate("cx", x, "linear") if len(x) > 1 else "") + (animate("cy", y, "linear") if len(y) > 1 else "")
                   + (animate("opacity", seen, "discrete") if len(seen) > 1 else "") + "</circle>")
    out.append("</g></svg>\n")
    print(f"{len(world.tracks)} creatures lived, at most {most_alive} at once, {len(world.creatures)} at the end; "
          f"energy stayed {world.total}")
    return "".join(out)


def main(words):
    if len(words) == 3 and words[0] == "--calendar":
        with open(words[1], encoding="utf-8") as file:
            answer = json.load(file)
    elif len(words) == 2:
        answer = fetch(words[0])
    else:
        sys.exit(__doc__)
    levels = cells(answer)
    os.makedirs(words[-1], exist_ok=True)
    for name, theme in THEMES.items():
        with open(os.path.join(words[-1], name), "w", encoding="utf-8") as file:
            file.write(draw(levels, theme))


if __name__ == "__main__":
    main(sys.argv[1:])
