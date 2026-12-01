# ==========================================================
# Copyright (c) 2026 MGB NOT FREE CODER
# All Rights Reserved.
#
# Project      : MGB API Telegram Music Bot
# Powered By   : MGB NOT FREE (@MGB_NOT_FREE_1)
# Type         : API Based Telegram Music Bot
#
# Bot          : @Yasmeen_api_bot
# Channel      : https://t.me/MGB_SUPPROT_GROUP
# Group        : https://t.me/mgb_not_free_coder
# GitHub       : https://github.com/mgbnotfree-creator/MGBMusic
#
# Unauthorized copying, modification, or redistribution
# of this source code without permission is prohibited.
# ==========================================================
import asyncio
import html
import itertools
import logging
import os
import re
import time as time_module
from ntgcalls import ConnectionNotFound, TelegramServerError
from pyrogram import enums, errors
from pyrogram.types import InputMediaPhoto, Message
from pytgcalls import PyTgCalls, exceptions, types
from pytgcalls.pytgcalls_session import PyTgCallsSession

from MGBKINGS import app, config, db, lang, logger, preload, queue, userbot, yt
from MGBKINGS.core.autoplay import autoplay
from MGBKINGS.helpers import Media, Track, buttons, thumb, utils
from MGBKINGS.helpers._inline import (
    STYLE_NAMES,
    bot_username,
    center_quote_box,
    pulse_colors,
    send_rich_html_card,
    stop_color_pulse,
)

try:
    from MGBKINGS.helpers._voice import play_vc_intro
except Exception:
    play_vc_intro = None

_NP_SHIFT = itertools.count(0)


class PyTgCallsErrorFilter(logging.Filter):
    def filter(self, record):
        if "UpdateGroupCall" in record.getMessage():
            return False
        if "Connection with chat id" in record.getMessage() and "not found" in record.getMessage():
            return False
        return True


logging.getLogger("pyrogram.dispatcher").addFilter(PyTgCallsErrorFilter())


def _format_requester_label(media: Media | Track) -> str:
    user_obj = getattr(media, "from_user", None) or getattr(media, "user_obj", None)
    uname = getattr(user_obj, "username", None) if user_obj else None
    if uname:
        clean_uname = str(uname).lstrip("@").strip()
        if clean_uname:
            return f"@{html.escape(clean_uname)}"

    raw_user = str(getattr(media, "user", "") or "").strip()
    stripped = re.sub(r"<[^>]+>", "", raw_user).strip()
    if stripped.startswith("@"):
        return html.escape(stripped.split()[0])
    if stripped:
        return html.escape(stripped)
    return "User"


def _build_now_playing_rows(
    chat_id: int,
    media: Media | Track,
    timer_text: str | None,
    shift: int,
) -> list[list[dict]]:
    uname = bot_username()
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"
    channel_url = getattr(config, "SUPPORT_CHANNEL", None) or "https://t.me/MGB_SUPPROT_GROUP"

    c0 = STYLE_NAMES[(0 + shift) % 3]
    c1 = STYLE_NAMES[(1 + shift) % 3]
    c2 = STYLE_NAMES[(2 + shift) % 3]

    paused = db.active_calls.get(chat_id) == 0
    ap_on = chat_id in db.autoplay_on
    bar_label = timer_text or getattr(media, "duration", None) or "LIVE"

    return [
        [{"text": f"» {bar_label}", "url": getattr(media, "url", None) or support_url, "style": c0}],
        [
            {"text": "▷", "url": f"https://t.me/{uname}?start=cb_controls_resume_{chat_id}", "style": c1}
            if paused
            else {"text": "II", "url": f"https://t.me/{uname}?start=cb_controls_pause_{chat_id}", "style": c1},
            {"text": "‣‣I", "url": f"https://t.me/{uname}?start=cb_controls_skip_{chat_id}", "style": c1},
            {"text": "↻", "url": f"https://t.me/{uname}?start=cb_controls_replay_{chat_id}", "style": c1},
            {"text": "▢", "url": f"https://t.me/{uname}?start=cb_controls_stop_{chat_id}", "style": c1},
        ],
        [{"text": "Autoplay: On" if ap_on else "Autoplay: Off", "url": f"https://t.me/{uname}?start=cb_controls_autoplay_{chat_id}", "style": c2}],
        [{"text": "Close", "url": f"https://t.me/{uname}?start=cb_controls_close_{chat_id}", "style": c0}],
        [
            {"text": "Updates", "url": channel_url, "style": c1},
            {"text": "Support", "url": support_url, "style": c2},
        ],
    ]


def _build_now_playing_html(media: Media | Track) -> str:
    bot_title = html.escape(app.name or "MGBKINGS")
    title_raw = str(getattr(media, "title", "Unknown Track") or "Unknown Track").strip()
    title_esc = html.escape(title_raw[:75])
    url_esc = html.escape(str(getattr(media, "url", "") or "https://t.me/MGB_SUPPROT_GROUP"), quote=True)
    dur_esc = html.escape(str(getattr(media, "duration", "N/A") or "N/A"))
    req_label = _format_requester_label(media)

    title_box = f'<blockquote>➲ <a href="{url_esc}"><b>{title_esc}</b></a></blockquote>'
    meta_box = center_quote_box(
        f"✦ DURATION: {dur_esc} • USER: {req_label}",
        f"✦ <b>DURATION:</b> <code>{dur_esc}</code><br>✦ <b>USER:</b> <b>{req_label}</b>",
    )
    return (
        f"<b><i>{bot_title}</i></b>"
        f"{title_box}"
        f"{meta_box}"
    )


class TgCall(PyTgCalls):
    def __init__(self):
        self.clients = []
        self._play_next_locks = {}
        self._stream_end_cache = {}

    async def _edit_media_with_retry(self, message: Message, media_obj: InputMediaPhoto, reply_markup):
        try:
            return await message.edit_media(media=media_obj, reply_markup=reply_markup)
        except errors.FloodWait as fw:
            await asyncio.sleep(fw.value + 1)
            try:
                return await message.edit_media(media=media_obj, reply_markup=reply_markup)
            except Exception:
                return None
        except errors.MessageNotModified:
            return None
        except Exception:
            return None

    async def _send_photo_with_retry(self, chat_id: int, photo, caption: str, reply_markup):
        try:
            return await utils.send_media(
                chat_id=chat_id,
                media=photo,
                caption=caption,
                reply_markup=reply_markup,
                spoiler=True,
            )
        except errors.FloodWait as fw:
            await asyncio.sleep(fw.value + 1)
            try:
                return await utils.send_media(
                    chat_id=chat_id,
                    media=photo,
                    caption=caption,
                    reply_markup=reply_markup,
                    spoiler=True,
                )
            except Exception as e:
                logger.error(f"Now Playing photo send failed after FloodWait for {chat_id}: {e}")
                return None
        except Exception as e:
            logger.error(f"Now Playing photo send failed for {chat_id}: {e}")
            return None

    async def _send_now_playing_card(
        self,
        target_chat: int,
        thumb_src,
        media: Media | Track,
        caption_fallback: str,
        keyboard,
        timer_text: str | None,
        vc_chat_id: int | None = None,
    ) -> int:
        body_html = _build_now_playing_html(media)
        rows = _build_now_playing_rows(vc_chat_id or target_chat, media, timer_text, next(_NP_SHIFT))
        is_local = isinstance(thumb_src, str) and os.path.isfile(thumb_src)
        photo_ref = (
            thumb_src
            if isinstance(thumb_src, str)
            else getattr(config, "DEFAULT_THUMB", "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg")
        )

        sent_rich = await send_rich_html_card(
            target_chat,
            photo_ref,
            body_html,
            rows,
            cover_id="np_cover",
            is_local_file=is_local,
            spoiler=True,
            pulses=15,
            interval=5.5,
        )
        if sent_rich and isinstance(sent_rich, dict) and sent_rich.get("message_id"):
            return int(sent_rich["message_id"])

        sent_photo = await self._send_photo_with_retry(
            chat_id=target_chat,
            photo=thumb_src,
            caption=caption_fallback,
            reply_markup=keyboard,
        )
        if sent_photo:
            pulse_colors(target_chat, sent_photo.id, keyboard, pulses=20, interval=3.5)
            return int(sent_photo.id)
        return 0

    async def pause(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        try:
            await client.pause(chat_id)
            await db.playing(chat_id, paused=True)
            return True
        except (ConnectionNotFound, exceptions.NotInCallError):
            await db.playing(chat_id, paused=False)
            await db.remove_call(chat_id)
            queue.clear(chat_id)
            logger.warning(f"Pause requested but assistant not in call for {chat_id}, syncing state")
            return False
        except Exception as e:
            await db.playing(chat_id, paused=False)
            logger.error(f"Pause failed for {chat_id}: {e}")
            return False

    async def resume(self, chat_id: int) -> bool:
        client = await db.get_assistant(chat_id)
        try:
            await client.resume(chat_id)
            await db.playing(chat_id, paused=False)
            return True
        except (ConnectionNotFound, exceptions.NotInCallError):
            await db.playing(chat_id, paused=False)
            await db.remove_call(chat_id)
            queue.clear(chat_id)
            logger.warning(f"Resume requested but assistant not in call for {chat_id}, syncing state")
            return False
        except Exception as e:
            await db.playing(chat_id, paused=False)
            logger.error(f"Resume failed for {chat_id}: {e}")
            return False

    async def stop(self, chat_id: int) -> None:
        client = await db.get_assistant(chat_id)

        try:
            cur = queue.get_current(chat_id)
            if cur and getattr(cur, "message_id", None):
                stop_color_pulse(chat_id, cur.message_id)
        except Exception:
            pass

        try:
            await preload.cancel_preload(chat_id)
        except Exception as e:
            logger.debug(f"Error cancelling preload for {chat_id}: {e}")

        try:
            queue.clear(chat_id)
            await db.remove_call(chat_id)
        except Exception as e:
            logger.warning(f"Error clearing queue/call for {chat_id}: {e}")

        try:
            await client.leave_call(chat_id, close=False)
            await asyncio.sleep(0.5)
        except (ConnectionNotFound, exceptions.NotInCallError):
            pass
        except Exception as e:
            error_msg = str(e).lower()
            if not any(ignore in error_msg for ignore in [
                "not in a call",
                "not in the group call",
                "groupcall_forbidden",
                "no active group call",
                "call was already stopped",
                "call already disconnected",
            ]):
                logger.warning(f"Error leaving call for {chat_id}: {e}")

    async def play_media(
        self,
        chat_id: int,
        message: Message | None,
        media: Media | Track,
        seek_time: int = 0,
        message_chat_id: int = None,
        _retry: bool = True,
    ) -> None:
        client = await db.get_assistant(chat_id)
        _lang = await lang.get_lang_for(getattr(media, "user_id", None), chat_id)
        await db.get_autoplay(chat_id)

        target_chat_for_messages = message_chat_id if message_chat_id else chat_id

        if not media.file_path:
            if message:
                return await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
            else:
                logger.error(f"No file path for media in {chat_id}")
                return

        try:
            chat = await app.get_chat(chat_id)
            if chat.type not in [enums.ChatType.SUPERGROUP, enums.ChatType.GROUP, enums.ChatType.CHANNEL]:
                logger.error(f"Invalid chat type for {chat_id}: {chat.type}")
                if message:
                    await message.edit_text("❌ Can only play in groups/channels.")
                return
            if chat.type == enums.ChatType.CHANNEL:
                userbot_client = await db.get_client(chat_id)
                if not userbot_client:
                    logger.error(f"No userbot client available for {chat_id}")
                    if message:
                        await message.edit_text("❌ No assistant available.")
                    return

                try:
                    assistant_member = await app.get_chat_member(chat_id, userbot_client.me.id)
                    if assistant_member.status == enums.ChatMemberStatus.BANNED:
                        logger.error(f"Assistant banned in channel {chat_id}")
                        if message:
                            await message.edit_text("❌ Assistant is banned in this channel.")
                        await db.set_cmode(chat_id, None)
                        return
                except errors.RPCError as e:
                    if "CHANNEL_INVALID" in str(e) or "USER_NOT_PARTICIPANT" in str(e):
                        logger.error(f"Assistant not in channel {chat_id}: {e}")
                        if message:
                            await message.edit_text(
                                "❌ <b>Assistant not in channel!</b>\n\n"
                                f"<blockquote>Please add @{userbot_client.me.username} to the channel as admin with voice chat permissions.</blockquote>"
                            )
                        await db.set_cmode(chat_id, None)
                        return
        except errors.RPCError as e:
            if "CHANNEL_INVALID" in str(e):
                logger.error(f"Invalid channel {chat_id}: {e}")
                if message:
                    await message.edit_text("❌ Invalid channel. Disabling channel play.")
                await db.set_cmode(chat_id, None)
                return
            raise

        if seek_time > 1:
            ffmpeg_params = f"-ss {seek_time} -probesize 10M -analyzeduration 5M -rtbufsize 5M -fflags +genpts+igndts"
        else:
            ffmpeg_params = "-probesize 10M -analyzeduration 5M -rtbufsize 5M -fflags +genpts+igndts -sync ext"

        _src = str(media.file_path)
        if _src.startswith(("http://", "https://")) and not getattr(media, "is_live", False):
            ffmpeg_params += " -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"

        is_video = getattr(media, "video", False)
        video_flags = (
            types.MediaStream.Flags.AUTO_DETECT
            if is_video
            else types.MediaStream.Flags.IGNORE
        )

        stream = types.MediaStream(
            media_path=media.file_path,
            audio_parameters=types.AudioQuality.STUDIO,
            audio_flags=types.MediaStream.Flags.REQUIRED,
            video_flags=video_flags,
            ffmpeg_parameters=ffmpeg_params,
        )

        try:
            call = await client.get_call(chat_id)
            if call:
                logger.debug(f"Already connected to {chat_id}, leaving before reconnecting...")
                await client.leave_call(chat_id, close=False)
        except (ConnectionNotFound, exceptions.NotInCallError):
            pass
        except Exception as e:
            logger.debug(f"Error checking connection state for {chat_id}: {e}")

        max_retries = 3
        retry_delay = 1

        try:
            if play_vc_intro and not seek_time and not await db.get_call(chat_id):
                await play_vc_intro(chat_id, client=client)

            for attempt in range(max_retries):
                try:
                    await client.play(
                        chat_id=chat_id,
                        stream=stream,
                        config=types.GroupCallConfig(auto_start=True),
                    )
                    break
                except (exceptions.NoActiveGroupCall, errors.RPCError) as e:
                    error_msg = str(e)
                    if "GROUPCALL_INVALID" in error_msg or "GROUPCALL" in error_msg or isinstance(e, exceptions.NoActiveGroupCall):
                        if attempt < max_retries - 1:
                            logger.debug(f"Group call transitioning for {chat_id}, retrying in {retry_delay}s... (attempt {attempt + 1}/{max_retries})")
                            await asyncio.sleep(retry_delay)
                            continue
                        else:
                            raise
                    else:
                        raise
                except Exception as e:
                    error_msg = str(e).lower()
                    if "cannot be initialized more than once" in error_msg or "connection" in error_msg:
                        if attempt < max_retries - 1:
                            logger.debug(f"Connection error for {chat_id}, leaving and retrying... (attempt {attempt + 1}/{max_retries})")
                            try:
                                await client.leave_call(chat_id, close=False)
                                await asyncio.sleep(retry_delay)
                            except Exception:
                                pass
                            continue
                        else:
                            raise
                    else:
                        raise

            if seek_time:
                media.time = seek_time
            else:
                media.time = 1

            if not seek_time:
                await db.add_call(chat_id)
                req_label = _format_requester_label(media)
                text = (
                    f'<blockquote>➲ <a href="{media.url}"><b>{media.title}</b></a></blockquote>'
                    f"<blockquote>✦ <b>DURATION:</b> <code>{media.duration}</code>\n"
                    f"✦ <b>USER:</b> <b>{req_label}</b></blockquote>"
                )
                timer_text = None
                if not media.is_live and media.duration_sec:
                    played = media.time
                    duration = media.duration_sec
                    bar_length = 10
                    percentage = 0 if duration == 0 else min((played / duration) * 100, 100)
                    _pos = min(int(percentage / 100 * bar_length), bar_length - 1)
                    timer_bar = "━" * _pos + "●" + "─" * (bar_length - 1 - _pos)
                    if duration >= 3600:
                        played_time = time_module.strftime("%H:%M:%S", time_module.gmtime(played))
                        total_time = time_module.strftime("%H:%M:%S", time_module.gmtime(duration))
                    else:
                        played_time = time_module.strftime("%M:%S", time_module.gmtime(played))
                        total_time = time_module.strftime("%M:%S", time_module.gmtime(duration))
                    timer_text = f"{played_time} {timer_bar} {total_time}"
                    keyboard = buttons.controls(chat_id, timer=timer_text)
                else:
                    keyboard = buttons.controls(chat_id)

                if config.THUMB_GEN and isinstance(media, Track):
                    try:
                        _thumb = await thumb.generate(media)
                    except Exception as e:
                        logger.debug(f"Thumbnail generation failed for {chat_id}: {e}")
                        _thumb = config.DEFAULT_THUMB
                else:
                    _thumb = config.DEFAULT_THUMB

                if message:
                    try:
                        await message.delete()
                    except Exception:
                        pass

                mid = await self._send_now_playing_card(
                    target_chat=target_chat_for_messages,
                    thumb_src=_thumb,
                    media=media,
                    caption_fallback=text,
                    keyboard=keyboard,
                    timer_text=timer_text,
                    vc_chat_id=chat_id,
                )
                if mid:
                    media.message_id = mid

                try:
                    asyncio.create_task(preload.start_preload(chat_id))
                except Exception as e:
                    logger.debug(f"Error starting preload for {chat_id}: {e}")
        except FileNotFoundError:
            logger.warning(f"File not found for media in {chat_id}, skipping to next track")
            if message:
                try:
                    await message.edit_text(_lang["error_no_file"].format(config.SUPPORT_CHAT))
                except Exception:
                    pass
            await self.play_next(chat_id)
        except exceptions.NoActiveGroupCall:
            await self.stop(chat_id)
            if message:
                try:
                    await message.edit_text(_lang["error_vc_disabled"])
                except Exception:
                    pass
        except errors.RPCError as e:
            error_str = str(e)
            if any(x in error_str for x in ["CHAT_ADMIN_REQUIRED", "phone.CreateGroupCall", "GROUPCALL_FORBIDDEN", "GROUPCALL_CREATE_FORBIDDEN", "VOICE_MESSAGES_FORBIDDEN"]):
                await self.stop(chat_id)
                if message:
                    try:
                        await message.edit_text(_lang["error_vc_disabled"])
                    except Exception:
                        pass
            elif "GROUPCALL_INVALID" in error_str or "GROUPCALL" in error_str:
                await self.stop(chat_id)
                if message:
                    try:
                        await message.edit_text(_lang["error_no_call"])
                    except Exception:
                        pass
            else:
                logger.error(f"RPC error in play_media for {chat_id}: {e}")
                await self.stop(chat_id)
        except exceptions.NoAudioSourceFound:
            media_id = getattr(media, "id", None)
            if _retry and not getattr(media, "is_live", False) and yt.is_yt_id(media_id):
                is_vid = getattr(media, "video", False)
                try:
                    logger.warning(f"No audio in file for {media_id} — deleting and re-downloading")
                    await yt.purge_bad_download(media_id, video=is_vid, force=True)
                    media.file_path = await yt.download(media_id, video=is_vid)
                except Exception as e:
                    logger.warning(f"Re-download failed for {media_id}: {e}")
                    media.file_path = None
                if media.file_path:
                    return await self.play_media(
                        chat_id, message, media, seek_time=seek_time,
                        message_chat_id=message_chat_id, _retry=False,
                    )
            if message:
                try:
                    await message.edit_text(_lang["error_no_audio"])
                except Exception:
                    pass
            await self.play_next(chat_id)
        except (ConnectionNotFound, TelegramServerError):
            await self.stop(chat_id)
            if message:
                try:
                    await message.edit_text(_lang["error_tg_server"])
                except Exception:
                    pass
        except TimeoutError as e:
            error_msg = str(e)
            logger.warning(f"⏱️ Timeout joining voice chat {chat_id}: {error_msg}")
            await self.stop(chat_id)
            if message:
                try:
                    await message.edit_text(
                        "⏱️ <b>Connection timed out!</b>\n\n"
                        "<blockquote>Failed to join voice chat. Please check your network and try again.</blockquote>"
                    )
                except Exception:
                    pass
            await asyncio.sleep(2)
            await self.play_next(chat_id)
        except Exception as e:
            logger.error(f"Unexpected error in play_media for {chat_id}: {e}", exc_info=True)
            await self.stop(chat_id)
            if message:
                try:
                    await message.edit_text(f"❌ Playback error: {str(e)[:100]}")
                except Exception:
                    pass

    async def replay(self, chat_id: int) -> None:
        try:
            if not await db.get_call(chat_id):
                return
            message_chat_id = None
            try:
                chat = await app.get_chat(chat_id)
                if chat.type == enums.ChatType.CHANNEL:
                    group_id = await db.get_group_for_channel(chat_id)
                    if group_id:
                        message_chat_id = group_id
            except Exception:
                pass
            media = queue.get_current(chat_id)
            _lang = await lang.get_lang_for(getattr(media, "user_id", None), chat_id)
            target_chat = message_chat_id if message_chat_id else chat_id
            msg = await app.send_message(chat_id=target_chat, text=_lang["play_again"])
            await self.play_media(chat_id, msg, media, message_chat_id=message_chat_id)
        except Exception as e:
            logger.error(f"Error in replay for {chat_id}: {e}", exc_info=True)

    async def seek_stream(self, chat_id: int, seconds: int) -> bool:
        try:
            if not await db.get_call(chat_id):
                return False
            media = queue.get_current(chat_id)
            if not media or media.is_live:
                return False
            _lang = await lang.get_lang_for(getattr(media, "user_id", None), chat_id)
            message_chat_id = None
            try:
                chat = await app.get_chat(chat_id)
                if chat.type == enums.ChatType.CHANNEL:
                    group_id = await db.get_group_for_channel(chat_id)
                    if group_id:
                        message_chat_id = group_id
            except Exception:
                pass
            media.time = seconds
            target_chat = message_chat_id if message_chat_id else chat_id
            try:
                msg = await app.get_messages(target_chat, media.message_id)
            except Exception:
                msg = None
            if not msg:
                msg = await app.send_message(chat_id=target_chat, text=_lang["seeking"])
            await self.play_media(chat_id, msg, media, seek_time=seconds, message_chat_id=message_chat_id)
            return True
        except Exception as e:
            logger.warning(f"Seek stream failed for {chat_id}: {e}")
            return False

    async def play_next(self, chat_id: int) -> None:
        lock = self._play_next_locks.setdefault(chat_id, asyncio.Lock())
        if lock.locked():
            logger.info(f"play_next already running for {chat_id}, skipping duplicate call")
            return
        async with lock:
            try:
                if not await db.get_call(chat_id):
                    return
                message_chat_id = None
                try:
                    chat = await app.get_chat(chat_id)
                    if chat.type == enums.ChatType.CHANNEL:
                        group_id = await db.get_group_for_channel(chat_id)
                        if group_id:
                            message_chat_id = group_id
                except Exception:
                    pass
                target_chat = message_chat_id if message_chat_id else chat_id
                loop_mode = await db.get_loop(chat_id)
                if loop_mode == 1:
                    media = queue.get_current(chat_id)
                    if media:
                        _lang = await lang.get_lang_for(getattr(media, "user_id", None), chat_id)
                        try:
                            msg = await app.send_message(chat_id=target_chat, text=_lang["play_again"])
                            await self.play_media(chat_id, msg, media, message_chat_id=message_chat_id)
                        except errors.ChannelPrivate:
                            logger.warning(f"Bot removed from {chat_id}, cleaning up")
                            try:
                                await self.leave_call(chat_id)
                            except (AttributeError, Exception) as leave_ex:
                                logger.debug(f"Could not leave call for {chat_id}: {leave_ex}")
                            await db.rm_chat(chat_id)
                        return
                finished = queue.get_current(chat_id)
                media = queue.get_next(chat_id)
                if not media and loop_mode == 10:
                    all_items = queue.get_all(chat_id)
                    if all_items:
                        first_track = all_items[0]
                        try:
                            msg = await app.send_message(chat_id=target_chat, text="🔁 Looping queue...")
                            if not first_track.file_path:
                                first_track.file_path = await yt.get_play_source(first_track)
                            first_track.message_id = msg.id
                            await self.play_media(chat_id, msg, first_track, message_chat_id=message_chat_id)
                        except errors.ChannelPrivate:
                            logger.warning(f"Bot removed from {chat_id}, cleaning up")
                            await self.leave_call(chat_id)
                            await db.rm_chat(chat_id)
                        return
                try:
                    if media and media.message_id:
                        stop_color_pulse(target_chat, media.message_id)
                        await app.delete_messages(
                            chat_id=chat_id,
                            message_ids=media.message_id,
                            revoke=True,
                        )
                        media.message_id = 0
                except Exception as e:
                    logger.debug(f"Could not delete previous message in {chat_id}: {e}")
                if not media and finished and await self._try_autoplay(
                    chat_id, target_chat, message_chat_id, finished
                ):
                    return
                if not media:
                    await self.stop(chat_id)
                    return
                _lang = await lang.get_lang_for(getattr(media, "user_id", None), chat_id)
                msg = None
                if not media.file_path:
                    media.file_path = await yt.get_play_source(media)
                    if not media.file_path:
                        await self.stop(chat_id)
                        return
                try:
                    msg = await app.send_message(chat_id=target_chat, text=_lang["play_next"])
                except errors.FloodWait as fw:
                    logger.warning(f"FloodWait in play_next for {chat_id}: skipping status message ({fw.value}s)")
                    msg = None
                except errors.ChannelPrivate:
                    logger.warning(f"Bot removed from {chat_id}, cleaning up")
                    await self.leave_call(chat_id)
                    await db.rm_chat(chat_id)
                    return
                except Exception as e:
                    logger.error(f"Failed to send play_next message for {chat_id}: {e}")
                    msg = None
                media.message_id = msg.id if msg else 0
                if msg:
                    await self.play_media(chat_id, msg, media, message_chat_id=message_chat_id)
                else:
                    logger.info(f"Playing next track for {chat_id} without message update")
                    await self.play_media(chat_id, None, media, message_chat_id=message_chat_id)
                try:
                    asyncio.create_task(preload.start_preload(chat_id))
                except Exception as e:
                    logger.debug(f"Error starting preload after play_next for {chat_id}: {e}")
            except Exception as e:
                logger.error(f"Error in play_next for {chat_id}: {e}", exc_info=True)
                try:
                    await self.stop(chat_id)
                except Exception:
                    pass

    async def _has_listeners(self, chat_id: int) -> bool | None:
        try:
            client = await db.get_assistant(chat_id)
            participants = await client.get_participants(chat_id)
            return len(participants) >= 2
        except Exception as e:
            logger.debug(f"Could not read VC participants for {chat_id}: {e}")
            return None

    async def _try_autoplay(self, chat_id: int, target_chat: int, message_chat_id, finished) -> bool:
        try:
            if not await db.get_autoplay(chat_id):
                return False
            listeners = await self._has_listeners(chat_id)
            if listeners is not True:
                if listeners is False:
                    await db.set_autoplay(chat_id, False)
                    autoplay.forget(chat_id)
                    try:
                        await app.send_message(
                            chat_id=target_chat,
                            text=(
                                "<blockquote>⏹ <b>Autoplay: OFF</b>\n\n"
                                "Nobody was in the VC, so autoplay has been turned off.\n"
                                "Use /autoplay again to turn it on.</blockquote>"
                            ),
                        )
                    except Exception:
                        pass
                return False
            try:
                msg = await app.send_message(
                    chat_id=target_chat, text="🔎 Finding the next song from the playlist..."
                )
            except Exception:
                msg = None

            async def _fail(text: str) -> bool:
                if msg:
                    try:
                        await msg.edit_text(text)
                    except Exception:
                        pass
                return False

            track = await autoplay.find_next(chat_id, finished)
            if not track:
                return await _fail("❌ Autoplay: no similar song found.")
            track.video = getattr(finished, "video", False)
            track.file_path = await yt.get_play_source(track)
            if not track.file_path:
                return await _fail("❌ Autoplay: failed to fetch the next song.")
            track.message_id = msg.id if msg else 0
            queue.add(chat_id, track)
            await self.play_media(chat_id, msg, track, message_chat_id=message_chat_id)
            try:
                asyncio.create_task(preload.start_preload(chat_id))
            except Exception:
                pass
            return True
        except Exception as e:
            logger.error(f"Autoplay failed for {chat_id}: {e}", exc_info=True)
            queue.clear(chat_id)
            return False

    async def ping(self) -> float:
        pings = [client.ping for client in self.clients]
        return round(sum(pings) / len(pings), 2)

    async def decorators(self, client: PyTgCalls) -> None:
        for client in self.clients:
            @client.on_update()
            async def update_handler(_, update: types.Update) -> None:
                if isinstance(update, types.StreamEnded):
                    if update.stream_type == types.StreamEnded.Type.AUDIO:
                        chat_id = update.chat_id
                        current_time = asyncio.get_event_loop().time()
                        if chat_id in self._stream_end_cache:
                            if current_time - self._stream_end_cache[chat_id] < 2.0:
                                return
                        self._stream_end_cache[chat_id] = current_time
                        self._stream_end_cache = {
                            cid: t for cid, t in self._stream_end_cache.items()
                            if current_time - t < 5.0
                        }
                        await self.play_next(chat_id)
                elif isinstance(update, types.ChatUpdate):
                    if update.status in [
                        types.ChatUpdate.Status.KICKED,
                        types.ChatUpdate.Status.LEFT_GROUP,
                        types.ChatUpdate.Status.CLOSED_VOICE_CHAT,
                    ]:
                        await self.stop(update.chat_id)
                elif isinstance(update, getattr(types, "UpdatedGroupCallParticipant", ())):
                    try:
                        from MGBKINGS.MGBBOTS.vclog import handle_participant
                        asyncio.create_task(handle_participant(update))
                    except Exception as e:
                        logger.debug(f"vclog hook failed: {e}")

    async def boot(self) -> None:
        PyTgCallsSession.notice_displayed = True
        for ub in userbot.clients:
            client = PyTgCalls(ub, cache_duration=100)
            await client.start()
            self.clients.append(client)
            await self.decorators(client)
        logger.info("📞 PyTgCalls client(s) started.")
