"""Contact physics. v0: event-driven spheres on a ground plane (exact time of
impact, zero interpenetration by construction) plus a naive baseline that the
Reality Score is expected to reject."""

from .contact import Body, simulate_event_driven, simulate_naive_euler

__all__ = ["Body", "simulate_event_driven", "simulate_naive_euler"]
