# Schedule Scraper

A small Python scraper for Sidearm baseball schedule pages. It loads the schedule page with Selenium, extracts opponent, date, location, and tournament data, then writes a cleaned text schedule to scraped-schedule.txt.

## Features

- Supports both Sidearm Nuxt and legacy Sidearm schedule layouts
- Skips postponed games
- Normalizes opponent names and location state abbreviations
- Writes a compact, human-readable schedule text file

## Requirements

- Python 3.10 or newer
- Google Chrome installed
- ChromeDriver available on PATH and compatible with your Chrome version
- selenium Python package

## Usage

1. Open sched-scraper.py and update the constants as needed:
   - SCHEDULE_URL - the Sidearm schedule page URL to scrape
   - SIDEARM - True for Nuxt-style Sidearm pages, False for Sidearm classic pages
   - OUTPUT_PATH - output text file path

2. Run the scraper:

```bash
python sched-scraper.py
```

3. The cleaned schedule will be written to scraped-schedule.txt by default.

## Notes

- The script uses Selenium to load and scroll the schedule page, so a browser driver is required.
- It is designed specifically for Sidearm-hosted college baseball schedule pages.

## Credits

- Author: Kellen Swanson
