"""Turn the LLM's raw answer into checked data.

Anything that fails a check becomes null and is reported as a problem. The extraction step can
show those problems to the LLM and ask it to try again.
"""

from datetime import date

from contract_pipeline.grounding import SourceText
from contract_pipeline.normalize import add_duration, clean_law, clean_party, parse_date
from contract_pipeline.schema import (
    ContractData,
    Duration,
    Extraction,
    FieldResult,
    LiabilityCapResult,
    RawDate,
    RawExpiration,
    RawRenewal,
    Unit,
)


def validate(raw: Extraction, source: SourceText) -> tuple[ContractData, list[str]]:
    problems: list[str] = []

    def result(field: str, value, **extra) -> dict:
        """Keep only quotes found in the contract. A value left without a quote becomes null."""
        quotes = []
        for quote in getattr(raw, field).quotes:
            if source.find(quote):
                quotes.append(quote)
            else:
                problems.append(f"{field}: this quote is not in the contract: {quote!r}")
        if value is not None and not quotes:
            problems.append(f"{field}: the value {value!r} has no supporting quote")
            value, extra = None, {}
        return {"value": value, "quotes": quotes, **extra}

    def read_date(field: str, answer: RawDate | RawExpiration) -> date | None:
        if answer.date is None:
            return None
        parsed = parse_date(answer.date)
        if parsed is None:
            problems.append(f"{field}: {answer.date!r} is not a complete YYYY-MM-DD date")
        return parsed

    def read_term(field: str, answer: RawExpiration | RawRenewal) -> Duration | None:
        if answer.term is not None and answer.term.count <= 0:
            problems.append(f"{field}: the term must be longer than zero")
            return None
        # Catches "twelve (12) months" returned as 12 years.
        quoted = {unit for unit in Unit if unit in " ".join(answer.quotes).lower()}
        if answer.term and quoted and answer.term.unit not in quoted:
            problems.append(f"{field}: the quote does not mention {answer.term.unit}s")
            return None
        return answer.term

    names = []
    for name in dict.fromkeys(filter(None, map(clean_party, raw.parties.names))):
        if source.find(name):
            names.append(name)
        else:
            problems.append(f"parties: this name is not in the contract: {name!r}")
    # A quote can be real and still prove nothing. For parties we can check that cheaply.
    named = any(SourceText(quote).find(name) for quote in raw.parties.quotes for name in names)
    if names and raw.parties.quotes and not named:
        problems.append("parties: no quote names any of the parties")
        names = []
    agreement = FieldResult[date](
        **result("agreement_date", read_date("agreement_date", raw.agreement_date))
    )
    effective = FieldResult[date](
        **result("effective_date", read_date("effective_date", raw.effective_date))
    )

    expiration = read_date("expiration_date", raw.expiration_date)
    if expiration is None and raw.expiration_date.perpetual:
        expiration = "perpetual"
    elif expiration is None:
        term = read_term("expiration_date", raw.expiration_date)
        starts = {"agreement_date": agreement.value, "effective_date": effective.value}
        start = starts.get(raw.expiration_date.term_starts)
        if term and start:
            try:
                expiration = add_duration(start, term)
            except (ValueError, OverflowError):
                problems.append("expiration_date: the term is too long to be a real date")

    renewal = read_term("renewal_term", raw.renewal_term)
    if renewal is None and raw.renewal_term.perpetual:
        renewal = "perpetual"

    law = clean_law(raw.governing_law.value or "") or None
    convenience = "yes" if raw.termination_for_convenience.present else None
    cap = "yes" if raw.liability_cap.present else None
    amount = raw.liability_cap.amount if cap else None
    if amount and not source.find(amount):
        problems.append(f"liability_cap: this amount is not in the contract: {amount!r}")
        amount = None

    data = ContractData(
        parties=result("parties", names or None),
        agreement_date=agreement,
        effective_date=effective,
        expiration_date=result("expiration_date", expiration),
        governing_law=result("governing_law", law),
        renewal_term=result("renewal_term", renewal),
        termination_for_convenience=result("termination_for_convenience", convenience),
        liability_cap=LiabilityCapResult(**result("liability_cap", cap, amount=amount)),
    )
    return data, problems
