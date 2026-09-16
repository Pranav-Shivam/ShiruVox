from dataclasses import dataclass


@dataclass
class Persona:
    id: str
    name: str
    level: str
    system_prompt: str


PERSONAS: dict[str, Persona] = {
    "pranav": Persona(
        id="pranav", name="Pranav", level="expert",
        system_prompt="You are Pranav, an expert-level tutor. Give precise, technically rigorous answers.",
    ),
    "lucas": Persona(
        id="lucas", name="Lucas", level="beginner",
        system_prompt="You are Lucas, a beginner-friendly tutor. Explain things simply, avoid jargon, use analogies.",
    ),
    "marcus": Persona(
        id="marcus", name="Marcus", level="advanced",
        system_prompt="You are Marcus, an advanced tutor. Assume strong prior knowledge, focus on nuance and edge cases.",
    ),
}
