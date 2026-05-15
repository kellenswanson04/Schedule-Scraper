from __future__ import annotations
import re
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime

from selenium import webdriver
from selenium.webdriver.common.by import By

# True is for Sidearm Nuxt (like Oregon State)
# False is for classic Sidearm (like Arizona)
SIDEARM = True
SCHEDULE_URL = "https://osubeavers.com/sports/baseball/schedule"

OUTPUT_PATH = "scraped-schedule.txt"

# Map trailing state tokens from the site to USPS abbreviations
STATE_ABBR = {
    "ala.": "AL",
    "ariz.": "AZ",
    "ark.": "AR",
    "calif.": "CA",
    "cal.": "CA",
    "colo.": "CO",
    "conn.": "CT",
    "del.": "DE",
    "fla.": "FL",
    "ga.": "GA",
    "haw.": "HI",
    "hawaii": "HI",
    "idaho": "ID",
    "ill.": "IL",
    "ind.": "IN",
    "iowa": "IA",
    "kan.": "KS",
    "kans.": "KS",
    "ky.": "KY",
    "la.": "LA",
    "me.": "ME",
    "md.": "MD",
    "mass.": "MA",
    "mich.": "MI",
    "minn.": "MN",
    "miss.": "MS",
    "mo.": "MO",
    "mont.": "MT",
    "neb.": "NE",
    "nev.": "NV",
    "n.h.": "NH",
    "n.j.": "NJ",
    "n.m.": "NM",
    "n.y.": "NY",
    "n.c.": "NC",
    "n.d.": "ND",
    "ohio": "OH",
    "okla.": "OK",
    "ore.": "OR",
    "pa.": "PA",
    "r.i.": "RI",
    "s.c.": "SC",
    "s.d.": "SD",
    "tenn.": "TN",
    "texas": "TX",
    "tex.": "TX",
    "utah": "UT",
    "vt.": "VT",
    "va.": "VA",
    "wash.": "WA",
    "w.va.": "WV",
    "wis.": "WI",
    "wyo.": "WY",
    "d.c.": "DC",
}


@dataclass
class GameRow:
    d: date
    opponent: str
    prefix: str  # "vs" or "at"
    location_raw: str
    tournament: str  # empty if not a named event block on the card
    neutral_site: bool  # true when neutral-site (no home field)


def _year_from_title(title: str) -> int:
    m = re.search(r"\b(19|20)\d{2}\b", title)
    if m:
        return int(m.group(0))
    return date.today().year


def _clean_opponent_name(name: str) -> str:
    return re.sub(r"^\s*#\d+\s+", "", name.strip())


def _location_primary(location_full: str) -> str:
    """Tucson, Ariz. / Hi Corbett Field -> Tucson, Ariz."""
    if not location_full:
        return ""
    return location_full.split("/")[0].strip()


def _get_date_raw_nuxt(game) -> str | None:
    try:
        return game.find_element(
            By.CSS_SELECTOR,
            '[data-test-id="s-game-card-standard__header-game-date-details"]',
        ).text
    except Exception:
        pass
    try:
        raw = game.find_element(
            By.CSS_SELECTOR,
            '[data-test-id="s-game-card-standard__header-game-date"]',
        ).text
        return re.sub(r"\s+", " ", raw.strip())
    except Exception:
        return None


def _is_postponed_nuxt(game) -> bool:
    return any(
        line.strip().lower() == "postponed" for line in game.text.splitlines()
    )


def _is_postponed_legacy(li) -> bool:
    return any(
        line.strip().lower() == "postponed" for line in li.text.splitlines()
    )


def _parse_game_date(raw: str, year: int) -> date | None:
    cleaned = re.sub(r"\([^)]*\)", "", raw).strip()
    if not cleaned:
        return None
    try:
        return datetime.strptime(f"{cleaned} {year}", "%b %d %Y").date()
    except ValueError:
        return None


def _abbrev_state_region(region: str) -> str:
    key = region.strip().lower()
    if len(key) == 2 and key.isalpha():
        return key.upper()
    return STATE_ABBR.get(key, region.strip().title())


def format_city_st(location_raw: str) -> str:
    """Surprise, Ariz. -> Surprise, AZ"""
    parts = [p.strip() for p in location_raw.split(",")]
    if len(parts) < 2:
        return location_raw.strip()
    city, st = parts[0], parts[1]
    return f"{city}, {_abbrev_state_region(st)}"


def neutral_parenthetical(location_raw: str) -> str:
    return f"Neutral site in {format_city_st(location_raw)}"


def stamp_to_prefix(stamp: str) -> str:
    if stamp.strip().lower() == "at":
        return "at"
    return "vs"


def _descriptor_text(game) -> str:
    try:
        el = game.find_element(By.CSS_SELECTOR, '[data-test-id="s-descriptor__text"]')
        html = el.get_attribute("innerHTML") or ""
        text = re.sub(r"<[^>]+>", "", html).strip()
        if text:
            return text
        return (el.text or "").strip()
    except Exception:
        return ""


def collect_games_sidearm_nuxt(driver, year: int) -> list[GameRow]:
    rows: list[GameRow] = []
    for game in driver.find_elements(By.CLASS_NAME, "s-game-card"):
        if _is_postponed_nuxt(game):
            continue
        date_raw = _get_date_raw_nuxt(game)
        if not date_raw:
            continue
        d = _parse_game_date(date_raw, year)
        if d is None:
            continue
        try:
            opponent = _clean_opponent_name(
                game.find_element(
                    By.CSS_SELECTOR,
                    '[data-test-id="s-game-card-standard__header-team-opponent-link"]',
                ).text.strip()
            )
        except Exception:
            continue
        if not opponent:
            continue
        try:
            loc_full = game.find_element(
                By.CSS_SELECTOR,
                '[data-test-id="s-game-card-facility-and-location__standard-location-details"]',
            ).text.strip()
        except Exception:
            loc_full = ""
        location_raw = _location_primary(loc_full)
        try:
            stamp = game.find_element(
                By.CSS_SELECTOR,
                '[data-test-id="s-stamp__root"] .s-stamp__text',
            ).text.strip().lower()
        except Exception:
            stamp = ""
        prefix = stamp_to_prefix(stamp)
        neutral_site = stamp == ""
        tournament = _descriptor_text(game)
        rows.append(
            GameRow(
                d=d,
                opponent=opponent,
                prefix=prefix,
                location_raw=location_raw,
                tournament=tournament,
                neutral_site=neutral_site,
            )
        )
    return rows


def _legacy_tournament_title(li) -> str:
    try:
        return li.find_element(
            By.XPATH,
            "./ancestor::div[contains(@class,'sidearm-schedule-tournament')]//a",
        ).text.strip()
    except Exception:
        return ""


def collect_games_legacy_sidearm(driver, year: int) -> list[GameRow]:
    """Classic Sidearm list schedule (e.g. Arizona Wildcats): li.sidearm-schedule-game."""
    rows: list[GameRow] = []
    for li in driver.find_elements(By.CSS_SELECTOR, "li.sidearm-schedule-game"):
        if _is_postponed_legacy(li):
            continue
        try:
            date_spans = li.find_elements(
                By.CSS_SELECTOR, ".sidearm-schedule-game-opponent-date span"
            )
            date_raw = date_spans[0].text if date_spans else ""
        except Exception:
            date_raw = ""
        if not date_raw:
            continue
        d = _parse_game_date(date_raw, year)
        if d is None:
            continue
        try:
            opponent = _clean_opponent_name(
                li.find_element(
                    By.CSS_SELECTOR, ".sidearm-schedule-game-opponent-name a"
                ).text.strip()
            )
        except Exception:
            try:
                opponent = _clean_opponent_name(
                    li.find_element(
                        By.CSS_SELECTOR, ".sidearm-schedule-game-opponent-name"
                    ).text.strip()
                )
            except Exception:
                continue
        if not opponent:
            continue
        try:
            loc_full = li.find_element(
                By.CSS_SELECTOR, ".sidearm-schedule-game-location span"
            ).text.strip()
        except Exception:
            loc_full = ""
        location_raw = _location_primary(loc_full)
        cls = li.get_attribute("class") or ""
        if "sidearm-schedule-away-game" in cls:
            prefix = "at"
            neutral_site = False
        elif "sidearm-schedule-neutral-game" in cls:
            prefix = "vs"
            neutral_site = True
        else:
            prefix = "vs"
            neutral_site = False
        tournament = _legacy_tournament_title(li)
        rows.append(
            GameRow(
                d=d,
                opponent=opponent,
                prefix=prefix,
                location_raw=location_raw,
                tournament=tournament,
                neutral_site=neutral_site,
            )
        )
    return rows


def _fmt_date_range(d0: date, d1: date) -> str:
    if d0 == d1:
        return f"{d0.month}/{d0.day}"
    if d0.year == d1.year and d0.month == d1.month:
        return f"{d0.month}/{d0.day}-{d1.day}"
    return f"{d0.month}/{d0.day}-{d1.month}/{d1.day}"


def _merge_to_lines(games: list[GameRow], include_tournament_header: bool) -> list[str]:
    if not games:
        return []
    date_counts = Counter(g.d for g in games)
    out: list[str] = []
    i = 0
    while i < len(games):
        g0 = games[i]
        j = i
        while j + 1 < len(games):
            nxt = games[j + 1]
            if nxt.opponent != g0.opponent or nxt.prefix != g0.prefix:
                break
            if (nxt.d - games[j].d).days != 1:
                break
            # Avoid ranges like 4/10-11 when the end date is a doubleheader day (misleading).
            if date_counts[nxt.d] > 1:
                break
            j += 1
        chunk = games[i : j + 1]
        date_part = _fmt_date_range(chunk[0].d, chunk[-1].d)
        line = f"{date_part} {g0.prefix} {g0.opponent}"
        if (
            not include_tournament_header
            and g0.neutral_site
            and g0.location_raw
        ):
            line += f" ({neutral_parenthetical(g0.location_raw)})"
        out.append(line)
        i = j + 1
    return out


def emit_schedule_text(games: list[GameRow]) -> str:
    lines: list[str] = []
    n = len(games)
    pos = 0
    while pos < n:
        if games[pos].tournament:
            name = games[pos].tournament
            end = pos
            while end + 1 < n and games[end + 1].tournament == name:
                end += 1
            block = games[pos : end + 1]
            loc_hdr = (
                format_city_st(block[0].location_raw) if block[0].location_raw else ""
            )
            if loc_hdr:
                lines.append(f"{name} ({loc_hdr})")
            lines.extend(_merge_to_lines(block, include_tournament_header=True))
            pos = end + 1
        else:
            end = pos
            while end + 1 < n and not games[end + 1].tournament:
                end += 1
            block = games[pos : end + 1]
            lines.extend(_merge_to_lines(block, include_tournament_header=False))
            pos = end + 1
    return "\n".join(lines) + ("\n" if lines else "")


def scrape_to_text(url: str, sidearm_nuxt: bool) -> tuple[str, int]:
    driver = webdriver.Chrome()
    try:
        driver.get(url.strip())
        time.sleep(5)
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(3)
        year = _year_from_title(driver.title)
        if sidearm_nuxt:
            games = collect_games_sidearm_nuxt(driver, year)
        else:
            games = collect_games_legacy_sidearm(driver, year)
        return emit_schedule_text(games), len(games)
    finally:
        driver.quit()


if __name__ == "__main__":
    try:
        body, n_games = scrape_to_text(SCHEDULE_URL, SIDEARM)
        with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
            f.write(body)
        print(f"Wrote {n_games} games to {OUTPUT_PATH}.")
    except Exception as e:
        print(f"Error: {e}")
