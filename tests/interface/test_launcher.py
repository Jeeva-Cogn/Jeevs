"""The session launcher wires a ready-to-use Prime in one call.

Proves the single entry point the terminal and any web/desktop shell share:
one call yields a session + a voice pipeline whose respond bridge goes to
Prime and back, over a real (keyless) platform.
"""

from __future__ import annotations

from jeevs.interface import (
    LaunchedPrime,
    VoiceConfig,
    VoiceSettings,
    launch_prime,
)


async def test_launch_prime_owns_and_closes_its_platform() -> None:
    prime = await launch_prime(
        voice=VoiceConfig(settings=VoiceSettings(push_to_talk=True)))
    try:
        assert isinstance(prime, LaunchedPrime)
        assert prime.owns_platform is True
        assert prime.platform.started is True
        assert prime.status_line() == "Ready."
    finally:
        await prime.aclose()
    assert prime.platform.started is False       # launcher stopped it


async def test_launch_prime_adopts_an_existing_platform() -> None:
    import tempfile
    from pathlib import Path

    from jeevs.platform import JeevsPlatform
    with tempfile.TemporaryDirectory() as tmp:
        platform = JeevsPlatform(state_dir=Path(tmp))
        await platform.start()
        prime = await launch_prime(platform)
        assert prime.owns_platform is False
        await prime.aclose()
        assert platform.started is True          # not owned → left running
        await platform.stop()


async def test_voice_bridge_routes_to_prime_and_back() -> None:
    prime = await launch_prime(
        voice=VoiceConfig(settings=VoiceSettings(push_to_talk=True)))
    try:
        exchange = prime.voice.exchange("Build a health endpoint")
        assert "Understood" in exchange.reply     # Prime's brief acknowledgement
        assert prime.session.session_summary()["goals"] == 1
        # The status line reflects the real submission state.
        assert prime.status_line()
    finally:
        await prime.aclose()


async def test_empty_voice_command_is_handled_gracefully() -> None:
    prime = await launch_prime(
        voice=VoiceConfig(settings=VoiceSettings(push_to_talk=True)))
    try:
        exchange = prime.voice.exchange("   ")
        assert exchange.reply == "I didn't catch that."
        assert prime.session.session_summary()["goals"] == 0   # no goal created
    finally:
        await prime.aclose()
