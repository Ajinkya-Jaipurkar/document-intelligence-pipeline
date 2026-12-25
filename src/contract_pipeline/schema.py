"""The data shapes: what the LLM returns, and the checked result we store and serve.

They are separate on purpose. The LLM reports what the contract says ("5 years from the effective
date"). Our code then cleans it, does the date arithmetic and checks the quotes.
"""

from datetime import date
from enum import StrEnum
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Unit(StrEnum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Duration(Strict):
    count: int
    unit: Unit


# ---------------------------------------------------------------- what the LLM returns
# Every key is required, so the LLM must state "null" rather than leave something out.


class Answer(Strict):
    quotes: list[str] = Field(
        description="Passages copied word for word from the contract that support the answer. "
        "Use separate items for separate passages. Empty if the contract has no such clause."
    )


class RawParties(Answer):
    names: list[str] = Field(
        description="Full name of each party that signs the contract, without defined terms "
        'such as ("Company"). Empty if there are none.'
    )


class RawDate(Answer):
    date: str | None = Field(
        description="YYYY-MM-DD. Null if absent, or if the day, month or year is blank or redacted."
    )


class RawExpiration(Answer):
    date: str | None = Field(
        description="End of the initial term as YYYY-MM-DD, only if the contract states the date."
    )
    term: Duration | None = Field(
        description="Length of the initial term, if the contract gives a length instead of a date."
    )
    term_starts: Literal["agreement_date", "effective_date"] | None = Field(
        description="Which date the term runs from. Null if it runs from any other event."
    )
    perpetual: bool = Field(description="True if the contract runs until someone terminates it.")


class RawText(Answer):
    value: str | None


class RawRenewal(Answer):
    term: Duration | None = Field(
        description="Length of one renewal period after the initial term."
    )
    perpetual: bool = Field(description="True if it renews without any end or fixed period.")


class RawClause(Answer):
    present: bool


class RawLiabilityCap(RawClause):
    amount: str | None = Field(description="The cap as the contract words it, if it states one.")


class Extraction(Strict):
    parties: RawParties
    agreement_date: RawDate = Field(description="Date of the contract itself.")
    effective_date: RawDate = Field(description="Date the contract takes effect.")
    expiration_date: RawExpiration
    governing_law: RawText = Field(description="State or country whose law governs the contract.")
    renewal_term: RawRenewal
    termination_for_convenience: RawClause = Field(
        description="Can a party terminate without cause, just by giving notice?"
    )
    liability_cap: RawLiabilityCap = Field(
        description="Does the contract limit liability for a breach? Includes a maximum amount, "
        "excluded types of damages, and a time limit for bringing claims."
    )


# ---------------------------------------------------------------- the checked result

T = TypeVar("T")


class FieldResult(Strict, Generic[T]):
    """value and quotes  -> found
    no value, quotes    -> the clause is there, but its value is blank, redacted or unclear
    neither             -> not in the contract
    """

    value: T | None = None
    quotes: list[str] = []

    @model_validator(mode="after")
    def a_value_needs_a_quote(self):
        if self.value is not None and not self.quotes:
            raise ValueError("a value needs at least one supporting quote")
        return self


class LiabilityCapResult(FieldResult[Literal["yes"]]):
    amount: str | None = None  # not evaluated: CUAD does not label amounts


class ContractData(Strict):
    parties: FieldResult[list[str]] = FieldResult()
    agreement_date: FieldResult[date] = FieldResult()
    effective_date: FieldResult[date] = FieldResult()
    expiration_date: FieldResult[date | Literal["perpetual"]] = FieldResult()
    governing_law: FieldResult[str] = FieldResult()
    renewal_term: FieldResult[Duration | Literal["perpetual"]] = FieldResult()
    termination_for_convenience: FieldResult[Literal["yes"]] = FieldResult()
    liability_cap: LiabilityCapResult = LiabilityCapResult()
