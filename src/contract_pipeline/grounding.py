"""Check that a quote really appears in the contract."""

import re
import unicodedata

# Kept because they change meaning: $1.5 is not $15, and 5% is not 5.
MEANINGFUL = "$\u20ac\u00a3%"


def _squash(text: str) -> tuple[str, list[int]]:
    """Drop spacing, case and most punctuation, which PDF parsing changes.

    Also returns the position in the original text of every character kept.
    """
    characters, positions = [], []
    for position, original in enumerate(text):
        for char in unicodedata.normalize("NFKC", original).lower():
            between_digits = (
                char in ".,"
                and text[position - 1 : position].isdigit()
                and text[position + 1 : position + 2].isdigit()
            )
            if char.isalnum() or char in MEANINGFUL or between_digits:
                characters.append(char)
                positions.append(position)
    return "".join(characters), positions


def _same_word(text: str, position: int) -> bool:
    """Is there no word break here? "11.1This" has one: PDFs often lose that space."""
    before, after = text[position - 1 : position], text[position : position + 1]
    return (before.isalpha() and after.isalpha()) or (before.isdigit() and after.isdigit())


class SourceText:
    """A contract's text, prepared once so that many quotes can be checked against it."""

    def __init__(self, text: str):
        self.text = text
        self._squashed, self._positions = _squash(text)

    def find(self, quote: str) -> tuple[int, int] | None:
        """Start and end of the quote in the original text, or None if it is not there."""
        target, _ = _squash(quote)
        if not target:
            return None
        for match in re.finditer(f"(?={re.escape(target)})", self._squashed):
            start = self._positions[match.start()]
            end = self._positions[match.start() + len(target) - 1] + 1
            # Whole words only, so "art" is not found inside "party".
            if not (_same_word(self.text, start) or _same_word(self.text, end)):
                return start, end
        return None
