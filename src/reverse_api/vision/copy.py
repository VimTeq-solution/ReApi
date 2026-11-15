"""Short headlines for pipeline stages."""

from __future__ import annotations

from reverse_api.pipeline import Stage

DEFAULT_HEADLINES: dict[Stage, str] = {
    Stage.INIT: "Getting ready",
    Stage.CAPTURE: "Listening to the network",
    Stage.FILTER: "Keeping the API calls",
    Stage.ENGINEER: "Writing your client",
    Stage.VERIFY: "Checking it works",
    Stage.EXPORT: "Packing the boarding pass",
}


def headline_for(stage: Stage | None, message: str = "") -> str:
    if message.strip():
        return message.strip()
    if stage is None:
        return "Client ready"
    return DEFAULT_HEADLINES[stage]
