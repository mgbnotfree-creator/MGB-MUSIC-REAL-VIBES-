# ==========================================================
# Copyright (C) 2026 MGB NOT FREE CODER (@MGB_NOT_FREE)
# Project : MGBKINGS
# Group   : https://t.me/mgb_not_free_coder
# Channel : https://t.me/MGB_SUPPROT_GROUP
# GitHub  : https://github.com/mgbnotfree-creator/MGBMusic
# All rights reserved.
# ==========================================================

import asyncio
import itertools
import time

import aiohttp
import pyrogram
from pyrogram import enums, filters, types

from MGBKINGS import app, config, db, lang, logger, queue, tasks, tune, userbot, yt
from MGBKINGS.core.calls import _build_now_playing_html, _build_now_playing_rows
from MGBKINGS.helpers import buttons
from MGBKINGS.helpers._inline import (
    bot_token,
    compose_rich_payload,
    edit_rich_smart,
    markup_to_botapi_dict,
    stop_color_pulse,
)

_TIMER_SHIFT = itertools.count(0)


@app.on_message(filters.regex(r"^/") & ~filters.service, group=-1)
async def _maintenance_mode_check(_, m: types.Message):
    """
    Global maintenance mode check - runs before all other handlers.
    Blocks non-sudo users when maintenance mode is enabled.
    """
    if not m.from_user or m.from_user.id in app.sudoers:
        return

    maintenance = await db.get_maintenance()
    if maintenance:
        try:
            await m.reply_text(
                "<blockquote><b>🔧 Bot Under Maintenance</b>\n\n"
                "The bot is currently undergoing maintenance.\n"
                "Please try again later.</blockquote>"
            )
        except Exception:
            pass
        raise pyrogram.StopPropagation


@app.on_message(filters.video_chat_started, group=19)
@app.on_message(filters.video_chat_ended, group=20)
async def _watcher_vc(_, m: types.Message):
    await tune.stop(m.chat.id)


async def auto_leave():
    """Auto-leave inactive groups. Runs in background with error recovery."""
    while True:
        try:
            await asyncio.sleep(1800)
            for ub in userbot.clients:
                left = 0
                try:
                    async for dialog in ub.get_dialogs():
                        chat_id = dialog.chat.id
                        if left >= 20:
                            break
                        excluded = [app.logger] + config.EXCLUDED_CHATS
                        if chat_id in excluded:
                            continue
                        if dialog.chat.type in [
                            enums.ChatType.GROUP,
                            enums.ChatType.SUPERGROUP,
                        ]:
                            if chat_id in db.active_calls:
                                continue
                            await ub.leave_chat(chat_id)
                            left += 1
                        await asyncio.sleep(5)
                except Exception as e:
                    logger.error(f"Auto-leave error for assistant {ub.me.username if hasattr(ub, 'me') and ub.me else 'Unknown'}: {e}")
                    continue
        except Exception as e:
            logger.error(f"Critical error in auto_leave task: {e}")
            await asyncio.sleep(60)
            continue


async def track_time():
    """Track playback time. Runs in background with error recovery."""
    while True:
        try:
            await asyncio.sleep(1)
            for chat_id in list(db.active_calls):
                try:
                    if not await db.playing(chat_id):
                        continue
                    media = queue.get_current(chat_id)
                    if not media:
                        continue
                    media.time += 1
                except Exception as e:
                    logger.debug(f"track_time error for chat {chat_id}: {e}")
                    continue
        except Exception as e:
            logger.error(f"Critical error in track_time task: {e}")
            await asyncio.sleep(1)
            continue


async def _edit_now_playing_live(
    chat_id: int,
    message_id: int,
    media,
    timer_text: str,
    fallback_markup: types.InlineKeyboardMarkup,
) -> None:
    is_rich = bool(getattr(media, "is_rich_card", False))
    token = bot_token()

    if is_rich:
        if not token:
            return
        stop_color_pulse(chat_id, message_id)
        rows = _build_now_playing_rows(chat_id, media, timer_text, next(_TIMER_SHIFT))
        body_html = _build_now_playing_html(media)
        saved_ref = getattr(media, "rich_photo_ref", None) or getattr(config, "DEFAULT_THUMB", "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg")
        rich_msg = compose_rich_payload(saved_ref, body_html, rows, "np_cover", spoiler=True)
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                await edit_rich_smart(session, token, chat_id, message_id, rich_msg)
        except Exception:
            pass
        return

    # Standard photo fallback card: update colored inline_keyboard
    if token:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.post(
                    f"https://api.telegram.org/bot{token}/editMessageReplyMarkup",
                    json={
                        "chat_id": chat_id,
                        "message_id": message_id,
                        "reply_markup": markup_to_botapi_dict(fallback_markup),
                    },
                ) as resp:
                    res = await resp.json(content_type=None)
                    if res.get("ok") or "message is not modified" in str(res.get("description", "")).lower():
                        return
        except Exception:
            pass

    await app.edit_message_reply_markup(
        chat_id=chat_id,
        message_id=message_id,
        reply_markup=fallback_markup,
    )


async def update_timer(length=10):
    """Update progress bar and live-cycle colored HTML player buttons every 6 seconds without blinking."""
    chat_tasks = {}

    async def _preload_next(chat_id, next_media):
        try:
            next_media.file_path = await yt.download(
                next_media.id,
                video=getattr(next_media, "video", False),
            )
        except Exception as e:
            print(f"Preload error for chat {chat_id}: {e}")

    async def update_chat_timer(chat_id):
        while True:
            try:
                await asyncio.sleep(4)

                if chat_id not in db.active_calls or not await db.playing(chat_id):
                    break

                media = queue.get_current(chat_id)
                if not media:
                    break

                if not hasattr(media, "time") or media.time is None:
                    media.time = 0

                duration, message_id = media.duration_sec, media.message_id
                if not duration or not message_id:
                    continue

                played = media.time
                remaining = duration - played
                bar_length = 10
                percentage = 0 if duration == 0 else min((played / duration) * 100, 100)
                _pos = min(int(percentage / 100 * bar_length), bar_length - 1)
                timer_bar = "━" * _pos + "●" + "─" * (bar_length - 1 - _pos)

                if remaining <= 30:
                    next_item = queue.get_next(chat_id, check=True)
                    if next_item and not next_item.file_path:
                        asyncio.create_task(_preload_next(chat_id, next_item))

                if remaining < 10:
                    remove = True
                    timer_text = timer_bar
                else:
                    remove = False
                    if duration >= 3600:
                        played_time = time.strftime("%H:%M:%S", time.gmtime(played))
                        total_time = time.strftime("%H:%M:%S", time.gmtime(duration))
                    else:
                        played_time = time.strftime("%M:%S", time.gmtime(played))
                        total_time = time.strftime("%M:%S", time.gmtime(duration))
                    timer_text = f"{played_time} {timer_bar} {total_time}"

                new_kb = buttons.controls(chat_id=chat_id, timer=timer_text, remove=remove)
                await _edit_now_playing_live(chat_id, message_id, media, timer_text, new_kb)
            except Exception as e:
                error_str = str(e)
                if not any(err in error_str for err in [
                    "MESSAGE_NOT_MODIFIED",
                    "MESSAGE_ID_INVALID",
                    "MESSAGE_DELETE",
                    "MESSAGE_AUTHOR_REQUIRED",
                    "CHAT_ADMIN_REQUIRED",
                    "CHANNEL_PRIVATE",
                    "haven't joined this channel",
                ]):
                    print(f"update_timer error for chat {chat_id}: {e}")
                if "CHANNEL_PRIVATE" in error_str:
                    break
                await asyncio.sleep(1)

    while True:
        await asyncio.sleep(2)

        for chat_id in list(db.active_calls):
            if chat_id not in chat_tasks:
                task = asyncio.create_task(update_chat_timer(chat_id))
                chat_tasks[chat_id] = task

        finished_chats = [
            chat_id for chat_id, task in chat_tasks.items()
            if task.done() or chat_id not in db.active_calls
        ]
        for chat_id in finished_chats:
            chat_tasks.pop(chat_id, None)


async def vc_watcher(sleep=15):
    """Leave voice chat after 5 minutes if no users are listening."""
    alone_times = {}
    LEAVE_TIMEOUT = 300

    while True:
        await asyncio.sleep(sleep)
        current_time = time.time()

        for chat_id in list(db.active_calls):
            try:
                if not await db.get_autoleave(chat_id):
                    alone_times.pop(chat_id, None)
                    continue

                client = await db.get_assistant(chat_id)
                try:
                    participants = await client.get_participants(chat_id)
                except Exception:
                    alone_times.pop(chat_id, None)
                    continue

                if len(participants) < 2:
                    if chat_id not in alone_times:
                        alone_times[chat_id] = current_time
                    else:
                        alone_duration = current_time - alone_times[chat_id]
                        if alone_duration >= LEAVE_TIMEOUT:
                            _lang = await lang.get_lang(chat_id)
                            try:
                                current_media = queue.get_current(chat_id)
                                if current_media and current_media.message_id:
                                    stop_color_pulse(chat_id, current_media.message_id)
                                    if not getattr(current_media, "is_rich_card", False):
                                        sent = await app.edit_message_reply_markup(
                                            chat_id=chat_id,
                                            message_id=current_media.message_id,
                                            reply_markup=buttons.controls(
                                                chat_id=chat_id, status=_lang["stopped"], remove=True
                                            ),
                                        )
                                        await sent.reply_text(_lang["auto_left"])
                            except Exception:
                                pass

                            await tune.stop(chat_id)
                            try:
                                await client.leave_call(chat_id, close=False)
                            except Exception as e:
                                error_msg = str(e).lower()
                                if not any(ignore in error_msg for ignore in [
                                    "not in a call",
                                    "not in the group call",
                                    "no active group call",
                                    "call was already stopped",
                                    "call already disconnected",
                                ]):
                                    print(f"Error leaving call for {chat_id}: {e}")
                            alone_times.pop(chat_id, None)
                else:
                    alone_times.pop(chat_id, None)

            except Exception as e:
                print(f"vc_watcher error for chat {chat_id}: {e}")
                alone_times.pop(chat_id, None)
                continue


tasks.append(asyncio.create_task(vc_watcher()))
if config.AUTO_LEAVE:
    tasks.append(asyncio.create_task(auto_leave()))
tasks.append(asyncio.create_task(track_time()))
tasks.append(asyncio.create_task(update_timer()))
