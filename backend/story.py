"""Structured, explicitly attributed case story metadata."""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=8000)]


class StoryEvent(BaseModel):
    date: str = Field(pattern=r"^[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?$")
    title: ShortText = Field(min_length=1)
    description: LongText = ""
    classification: Literal["reported", "unverified claim", "verified fact", "observation", "hypothesis", "generated material"] = "reported"

    @field_validator("date")
    @classmethod
    def validate_date(cls, value):
        date.fromisoformat(value + {4: "-01-01", 7: "-01", 10: ""}[len(value)])
        return value


class Story(BaseModel):
    historical_context: LongText = ""
    witness_claims: LongText = ""
    contradictions: LongText = ""
    category: ShortText = ""
    uncertainty_km: float | None = Field(default=None, gt=0, le=10000)
    country: ShortText = ""
    region: ShortText = ""
    location_note: LongText = ""
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    topic: ShortText = ""
    analysis: LongText = ""
    timeline: list[StoryEvent] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both coordinates or leave both blank")
        if self.uncertainty_km is not None and self.latitude is None:
            raise ValueError("An uncertainty radius requires coordinates")
        if self.latitude is not None and not self.location_note:
            raise ValueError("Describe what the approximate coordinates represent")
        self.timeline.sort(key=lambda event: event.date)
        return self


SEED_STORIES = {
    "Jonathan Reed / LINK Artifact": Story(
        country="United States", region="Washington", latitude=47.4, longitude=-121.28,
        location_note="Approximate marker for the Rachel Lake / Box Canyon Creek location hypothesis. "
                      "The alleged encounter location has not been verified.",
        topic="Reported glyphs",
        timeline=[StoryEvent(
            date="1996-10-15", title="Alleged forest encounter",
            description="Reed's account places the alleged encounter in Washington. "
                        "A bracelet associated with the account reportedly bears three apparent glyphs.",
            classification="unverified claim",
        )],
    ),
    "CARET / Isaac": Story(
        location_note="No geographic location is established for the material. The timeline refers to public circulation.",
        topic="Reported glyphs",
        timeline=[StoryEvent(
            date="2007", title="CARET material circulates publicly",
            description="Documents attributed to Isaac circulated in 2007, including alleged linguistic analysis diagrams. "
                        "The author and the documents' provenance remain unverified.",
        )],
    ),
}
