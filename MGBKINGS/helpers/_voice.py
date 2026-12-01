# ==========================================================
# Copyright (c) 2026 MGB NOT FREE CODER
# All Rights Reserved.
#
# Project      : MGB API Telegram Music Bot
# Powered By   : MGB NOT FREE (@MGB_NOT_FREE_1)
# Type         : API Based Telegram Music Bot
# ==========================================================
import asyncio
import os
import subprocess
from typing import Optional

from ntgcalls import ConnectionNotFound
from pytgcalls import exceptions, types

from MGBKINGS import app, db, logger, queue

VOICE_CACHE_DIR = "cache/voices"
VOICE_MODEL = "hi-IN-SwaraNeural"  # Hindi Female Voice ("hi-IN-MadhurNeural" for Male)

START_TEXT = "MGB Music Bot mein aapka swagat hai!"
PLAY_INTRO_TEXT = "MGB Music Bot mein aapka swagat hai, abhi aapka song play ho raha hai."
WELCOME_VC_TEXT = "Aapka MGB group mein swagat hai!"


async def _measure_duration(audio_path: str) -> float:
    """Detect exact audio duration in seconds via ffprobe (fallback 3.5s)."""
    def _probe() -> float:
        try:
            out = subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    audio_path,
                ],
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
            val = float(out.decode().strip())
            if 0.5 <= val <= 15.0:
                return val
        except Exception:
            pass
        return 3.5

    return await asyncio.to_thread(_probe)


async def ensure_voice_file(key: str, text: str) -> Optional[str]:
    """Generate and cache Hindi voice audio once using edge-tts."""
    os.makedirs(VOICE_CACHE_DIR, exist_ok=True)
    out_path = os.path.join(VOICE_CACHE_DIR, f"{key}.mp3")
    if os.path.isfile(out_path) and os.path.getsize(out_path) > 512:
        return out_path

    try:
        import edge_tts

        communicate = edge_tts.Communicate(text, VOICE_MODEL)
        await communicate.save(out_path)
        if os.path.isfile(out_path) and os.path.getsize(out_path) > 512:
            return out_path
    except ImportError:
        logger.warning("edge-tts not installed! Add 'edge-tts' to requirements.txt for auto voice.")
    except Exception as e:
        logger.debug(f"TTS voice generation failed ({key}): {e}")
    return None


async def send_start_voice(chat_id: int) -> None:
    """Send welcome voice note automatically when a user sends /start in PM."""
    path = await ensure_voice_file("start_welcome", START_TEXT)
    if not path:
        return
    try:
        await app.send_voice(chat_id, path)
    except Exception as e:
        logger.debug(f"send_start_voice failed for {chat_id}: {e}")


async def play_vc_intro(chat_id: int, client=None) -> bool:
    """Play welcome intro directly inside Group Voice Chat before the requested song starts."""
    path = await ensure_voice_file("play_intro", PLAY_INTRO_TEXT)
    if not path:
        return False

    try:
        ub = client or await db.get_assistant(chat_id)
        if not ub:
            return False

        dur = await _measure_duration(path)
        stream = types.MediaStream(
            media_path=path,
            audio_parameters=types.AudioQuality.STUDIO,
            audio_flags=types.MediaStream.Flags.REQUIRED,
            video_flags=types.MediaStream.Flags.IGNORE,
        )
        await ub.play(
            chat_id=chat_id,
            stream=stream,
            config=types.GroupCallConfig(auto_start=True),
        )
        await asyncio.sleep(dur + 0.35)
        return True
    except Exception as e:
        logger.debug(f"play_vc_intro skipped for {chat_id}: {e}")
        return False


async def play_vc_member_welcome(chat_id: int) -> None:
    """If an active Voice Chat is already running in the group (and no song is playing), play welcome voice."""
    if chat_id in db.active_calls or queue.get_current(chat_id):
        return

    path = await ensure_voice_file("member_welcome", WELCOME_VC_TEXT)
    if not path:
        return

    try:
        ub = await db.get_assistant(chat_id)
        if not ub:
            return
        try:
            call = await ub.get_call(chat_id)
            if not call:
                return
        except (ConnectionNotFound, exceptions.NotInCallError):
            return

        dur = await _measure_duration(path)
        stream = types.MediaStream(
            media_path=path,
            audio_parameters=types.AudioQuality.STUDIO,
            audio_flags=types.MediaStream.Flags.REQUIRED,
            video_flags=types.MediaStream.Flags.IGNORE,
        )
        await ub.play(
            chat_id=chat_id,
            stream=stream,
            config=types.GroupCallConfig(auto_start=False),
        )
        await asyncio.sleep(dur + 0.35)
        try:
            await ub.leave_call(chat_id, close=False)
        except Exception:
            pass
    except Exception as e:
        logger.debug(f"play_vc_member_welcome skipped for {chat_id}: {e}")
