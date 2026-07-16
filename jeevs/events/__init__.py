"""Event system — the OS nervous system.

Public contract: :class:`Event`, :class:`EventCategory`, the
:class:`CoreEvents` name catalog, and the :class:`EventBus` transport.
See ``docs/subsystems/event-system.md`` for the full design.
"""

from jeevs.events.bus import EventBus, Subscriber
from jeevs.events.types import CoreEvents, Event, EventCategory

__all__ = ["CoreEvents", "Event", "EventBus", "EventCategory", "Subscriber"]
