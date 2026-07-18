"""Session launcher — one call to get a wired, ready-to-use Prime.

`launch_prime` builds (or adopts) a platform, a :class:`PrimeSession`, and a
voice pipeline whose ``respond`` bridge is wired straight to Prime — so a voice
or typed command goes to Prime and comes back as Prime's reply. The terminal
client, and any web/desktop shell, use this same launcher; the front ends are
thin views over the session and the existing API/SSE, never a second copy of
the logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from jeevs.interface.personality import summarize_outcome
from jeevs.interface.session import PrimeSession
from jeevs.interface.voice import VoicePipeline
from jeevs.interface.voice_engines import VoiceConfig, build_pipeline

if TYPE_CHECKING:
    from jeevs.platform import JeevsPlatform


@dataclass(frozen=True, slots=True)
class LaunchedPrime:
    """A running Prime experience: the session, the voice pipeline, and the
    platform it runs on."""

    session: PrimeSession
    voice: VoicePipeline
    platform: JeevsPlatform
    owns_platform: bool

    async def aclose(self) -> None:
        """Stop the platform if this launcher started it."""
        if self.owns_platform:
            await self.platform.stop()

    def status_line(self, submission_id: str = "") -> str:
        """A concise, senior-lead status line for the current or given goal."""
        sid = submission_id or (self.session.current_goal() or {}).get(
            "submission_id", "")
        if not sid:
            return "Ready."
        return summarize_outcome(self.session.status(sid))


def _voice_bridge(session: PrimeSession) -> Any:
    """Turn a transcribed command into a Prime reply for the voice pipeline."""

    def respond(command: str) -> str:
        if not command.strip():
            return "I didn't catch that."
        sid = session.say(command)
        # Prime's brief acknowledgement is the immediate spoken reply.
        return session.history[-1].text + " " + summarize_outcome(
            session.status(sid))

    return respond


async def launch_prime(platform: JeevsPlatform | None = None, *,
                       voice: VoiceConfig | None = None,
                       requester: str = "user") -> LaunchedPrime:
    """Start (or adopt) a platform and return a fully wired Prime experience."""
    owns = platform is None
    if platform is None:
        from jeevs.platform import JeevsPlatform
        platform = JeevsPlatform()
        await platform.start()

    session = PrimeSession(platform, requester=requester)
    pipeline = build_pipeline(_voice_bridge(session), voice or VoiceConfig())
    return LaunchedPrime(session=session, voice=pipeline, platform=platform,
                         owns_platform=owns)
