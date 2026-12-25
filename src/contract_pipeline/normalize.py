"""Clean up dates, durations and names."""

import calendar
import re
from datetime import date, datetime, timedelta

from contract_pipeline.schema import Duration, Unit

DATE_FORMATS = ("%Y-%m-%d", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y")


def parse_date(text: str) -> date | None:
    """Parse 2014-05-08, "May 8th, 2014" or "8th day of May, 2014".

    5/8/2014 is refused: it means 8 May in the US and 5 August elsewhere, and we never guess.
    """
    text = re.sub(r"\b(\d{1,2})(st|nd|rd|th)\b", r"\1", text.strip(), flags=re.IGNORECASE)
    text = re.sub(r"\bday of\b|[,.]", " ", text, flags=re.IGNORECASE)
    text = " ".join(text.split())
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return None


def add_duration(start: date, term: Duration) -> date:
    """Five years from 10 Feb 2014 is 10 Feb 2019, the convention CUAD's labels use."""
    if term.unit is Unit.DAY:
        return start + timedelta(days=term.count)
    if term.unit is Unit.WEEK:
        return start + timedelta(weeks=term.count)
    months = term.count * (12 if term.unit is Unit.YEAR else 1)
    year, month_index = divmod(start.year * 12 + start.month - 1 + months, 12)
    last_day = calendar.monthrange(year, month_index + 1)[1]
    return date(year, month_index + 1, min(start.day, last_day))


def clean_party(name: str) -> str:
    """'ACME,  Inc. ("Company")' -> 'ACME, Inc.'"""
    name = re.sub(r"\([^()]*[\"\u201c\u201d][^()]*\)", " ", name)
    return " ".join(name.split()).strip(" ,;")


def clean_law(place: str) -> str:
    """'the laws of the State of New York' -> 'New York'"""
    place = " ".join(place.split()).strip(" ,;.")
    prefix = r"^(the )?(laws of )?(the )?((state|commonwealth|province) of )?"
    return re.sub(prefix, "", place, flags=re.IGNORECASE)
