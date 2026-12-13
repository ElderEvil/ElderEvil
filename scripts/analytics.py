"""Generate a self-contained GitHub activity panel. No external image hosts."""

import json
import math
import re
import subprocess
from datetime import date, datetime, time, timedelta
from html.parser import HTMLParser
from itertools import groupby
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
KYIV = ZoneInfo("Europe/Kyiv")
DAYS = 365
QUERY = """
query($start: DateTime!, $end: DateTime!) {
  user(login: "ElderEvil") {
    contributionsCollection(from: $start, to: $end) {
      totalCommitContributions
      totalIssueContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
    }
  }
}
"""


def fetch(now):
    start = datetime.combine(now.date() - timedelta(days=DAYS - 1), time.min, KYIV)
    result = subprocess.run(
        [
            "gh",
            "api",
            "graphql",
            "-f",
            f"query={QUERY}",
            "-f",
            f"start={start.isoformat()}",
            "-f",
            f"end={now.isoformat(timespec='seconds')}",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=45,
    )
    return json.loads(result.stdout)["data"]["user"]["contributionsCollection"]


class PublicCalendar(HTMLParser):
    """Match each public calendar cell to its accessible contribution count."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.counts = {}
        self.target = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            self.cells[attrs["id"]] = date.fromisoformat(attrs["data-date"])
        if tag == "tool-tip":
            self.target = self.cells.get(attrs.get("for"))

    def handle_data(self, text):
        if self.target:
            match = re.match(r"(No|[0-9,]+) contributions? on ", text.strip())
            if match:
                number = match[1].replace(",", "")
                self.counts[self.target] = 0 if number == "No" else int(number)

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.target = None


def public_counts():
    request = Request(
        "https://github.com/users/ElderEvil/contributions",
        headers={"Accept-Language": "en", "User-Agent": "ElderEvil-profile"},
    )
    parser = PublicCalendar()
    with urlopen(request, timeout=30) as response:
        parser.feed(response.read().decode())
    parser.close()
    return parser.counts


def calendar(counts, today):
    dates = [today - timedelta(days=i) for i in reversed(range(DAYS))]
    values = [counts[d] for d in dates]
    if not all(type(n) is int and n >= 0 for n in values) or not sum(values):
        raise ValueError(
            "No valid calendar returned. Keeping the last successful snapshot."
        )
    return dates, values


def streaks(values):
    # An unfinished day does not break yesterday's streak.
    complete = values if values[-1] else values[:-1]
    current = next(
        (i for i, n in enumerate(reversed(complete)) if not n), len(complete)
    )
    longest = max(
        (len(list(g)) for active, g in groupby(values, bool) if active), default=0
    )
    return current, longest


def render(dates, values, data, *, light=False, compact=False, theme="violet"):
    bg, text, muted, purple, accent, line = (
        ("#f8f6ff", "#1c152a", "#534764", "#7940b2", "#347400", "#dcd3e9")
        if light
        else ("#100e19", "#f8f6ff", "#c0b7d2", "#c18afb", "#c1fc50", "#342c45")
    )
    if theme == "violet":
        purple, accent = ("#8234c1", "#be103e") if light else ("#c279fc", "#ff486c")
    current, longest = streaks(values)
    stats = [
        ("Commits", data["totalCommitContributions"]),
        ("Pull requests", data["totalPullRequestContributions"]),
        ("Issues", data["totalIssueContributions"]),
        ("Reviews", data["totalPullRequestReviewContributions"]),
    ]
    width, height = (580, 420) if compact else (960, 374)
    mid = width / 2
    start, end = dates[0].strftime("%d %b %Y"), dates[-1].strftime("%d %b %Y")
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">',
        f"<title>{sum(values):,} contributions from {start} to {end}. Current streak {current} days. Longest streak {longest} days.</title>",
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="18" fill="{bg}" stroke="{line}"/>',
        '<g font-family="DejaVu Sans, Arial, sans-serif">',
    ]

    def label(x, y, value, size, color=muted, weight=400, anchor="middle"):
        svg.append(
            f'<text x="{x:g}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{value}</text>'
        )

    def rule(x1, y1, x2, y2):
        svg.append(f'<path d="M{x1:g} {y1}L{x2:g} {y2}" stroke="{line}"/>')

    for i, (title, n, color) in enumerate(
        [
            ("Contributions", sum(values), text),
            ("Current streak", current, accent),
            ("Longest streak", longest, purple),
        ]
    ):
        x = (i + 0.5) * width / 3
        if i:
            rule(width * i / 3, 26, width * i / 3, 90)
        label(x, 56, f"{n:,}", 37 if compact else 40, color, 700)
        if compact:
            label(x, 87, title, 20)
        else:
            label(x, 85, title if not i else title + " (days)", 17)

    # One bar per calendar week, with partial weeks at the edges.
    weeks = []
    for _, group in groupby(zip(dates, values), lambda pair: pair[0].isocalendar()[:2]):
        items = list(group)
        weeks.append((items[0][0], sum(n for _, n in items)))
    peak = max(n for _, n in weeks)
    ceiling = math.ceil(peak / 20) * 20
    left, right, baseline = 54, width - 26, 252
    step = (right - left) / len(weeks)
    label(26, 132, "Weekly contributions", 20 if compact else 17, text, 700, "start")
    label(right, 132, f"{start} – {end}", 18 if compact else 16, muted, 400, "end")
    for mark in (0, ceiling // 2, ceiling):
        y = baseline - 96 * mark / ceiling
        rule(left, y, right, y)
        label(left - 9, int(y + 5), mark, 18 if compact else 14, muted, 400, "end")
    for i, (day, count) in enumerate(weeks):
        x = left + step * i
        h = 96 * count / ceiling
        if count:
            color = accent if count == peak else purple
            svg.append(
                f'<rect x="{x + 1:.1f}" y="{baseline - h:.1f}" width="{step - 2:.1f}" height="{h:.1f}" rx="2" fill="{color}"><title>Week of {day} · {count}</title></rect>'
            )
    for i in range(7):
        idx = round((len(weeks) - 1) * i / 6)
        label(
            left + (idx + 0.5) * step,
            276,
            weeks[idx][0].strftime("%b"),
            18 if compact else 15,
        )
    rule(24, 295, width - 24, 295)
    for i, (caption, value) in enumerate(stats):
        if compact:
            x = 30 + i % 2 * mid
            y = 342 + i // 2 * 47
            label(x, y, caption, 21, muted, 400, "start")
            label(x + mid - 60, y, f"{value:,}", 22, text, 700, "end")
        else:
            x = width * (i + 0.5) / 4
            label(x, 331, f"{value:,}", 25, text, 700)
            label(x, 355, caption, 16)
    return "\n".join([*svg, "</g></svg>", ""])


def main():
    now = datetime.now(KYIV)
    counts = public_counts()
    today = min(now.date(), max(counts))
    if (now.date() - today).days > 1:
        raise ValueError("GitHub calendar is stale")
    dates, values = calendar(counts, today)
    data = fetch(min(now, datetime.combine(today, time(23, 59, 59), KYIV)))
    theme = (ROOT / "themes/active").read_text().strip()
    if theme not in {"violet", "lime"}:
        raise ValueError("Choose violet or lime in themes/active")
    (ROOT / "assets/elder-evil.png").write_bytes(
        (ROOT / "themes" / f"{theme}.png").read_bytes()
    )
    for mode in ("light", "dark"):
        for size in ("wide", "compact"):
            panel = render(
                dates,
                values,
                data,
                light=mode == "light",
                compact=size == "compact",
                theme=theme,
            )
            (ROOT / "assets" / f"activity-{mode}-{size}.svg").write_text(
                panel, encoding="utf-8"
            )
    print(
        f"Updated {len(values)} days through {dates[-1]} with {sum(values)} contributions."
    )


if __name__ == "__main__":
    main()
