# ==========================================================
# Copyright (C) 2026 MGB NOT FREE CODER (@MGB_NOT_FREE)
# Project : MGBKINGS
# Group   : https://t.me/mgb_not_free_coder
# Channel : https://t.me/MGB_SUPPROT_GROUP
# GitHub  : https://github.com/mgbnotfree-creator/MGBMusic
# All rights reserved.
# ==========================================================
import asyncio
import html
import logging

from pyrogram import filters, types
from pyrogram.errors import (
    ChatSendPlainForbidden,
    ChatWriteForbidden,
    FloodWait,
    MessageDeleteForbidden,
    MessageIdInvalid,
)

from MGBKINGS import app, config, db, lang, queue, tg, tune, yt
from MGBKINGS.helpers import buttons, utils
from MGBKINGS.helpers._inline import next_color, pulse_colors
from MGBKINGS.helpers._play import checkUB

logger = logging.getLogger(__name__)

_FRAME_MIN_SECONDS = 1.0


def _short(text: str, limit: int = 40) -> str:
    """Trim + HTML-escape text so it is safe inside a Telegram HTML message."""
    text = " ".join(str(text).split())
    if len(text) > limit:
        text = text[:limit].rstrip()
    return html.escape(text)


def _searching_text(query: str) -> str:
    return f"🔍🎶 sєᴧʀᴄʜɪηɢ ғσʀ: {_short(query)} ... ⚡✨"


def _downloading_text(title: str) -> str:
    return f'📥 ᴅσᴡηʟσᴧᴅɪηɢ sσηɢ "{_short(title)} ..."'


async def _show_downloading(sent, started_at: float, title: str) -> None:
    wait = _FRAME_MIN_SECONDS - (asyncio.get_running_loop().time() - started_at)
    if wait > 0:
        await asyncio.sleep(wait)
    await safe_edit(sent, _downloading_text(title))


async def safe_edit(message, text, **kwargs):
    try:
        await message.edit_text(text, **kwargs)
        return True
    except FloodWait as e:
        await asyncio.sleep(e.value)
        try:
            await message.edit_text(text, **kwargs)
            return True
        except (MessageIdInvalid, MessageDeleteForbidden, Exception):
            return False
    except (MessageIdInvalid, MessageDeleteForbidden):
        return False
    except Exception:
        return False


async def safe_reply(message, text, **kwargs):
    try:
        return await message.reply_text(text, **kwargs)
    except (ChatSendPlainForbidden, ChatWriteForbidden):
        logger.warning(f"Cannot send text in chat {message.chat.id} (chat write forbidden)")
        return None
    except Exception as e:
        logger.error(f"Failed to send reply: {e}")
        return None


def queue_play_now(chat_id: int, item_id: str) -> types.InlineKeyboardMarkup:
    """Single full-width 'Play Now' button with rotating auto colour style."""
    return types.InlineKeyboardMarkup([[
        types.InlineKeyboardButton(
            text="▷ ᴘʟᴀʏ ɴᴏᴡ",
            callback_data=f"controls force {chat_id} {item_id}",
            style=next_color(),
        )
    ]])


def queue_controls(chat_id: int) -> types.InlineKeyboardMarkup:
    markup = buttons.controls(chat_id)
    _hidden = ("controls replay", "controls autoplay")
    markup.inline_keyboard = [
        [b for b in row if not (b.callback_data or "").startswith(_hidden)]
        for row in markup.inline_keyboard
    ]
    markup.inline_keyboard = [row for row in markup.inline_keyboard if row]
    return markup


def playlist_to_queue(chat_id: int, tracks: list) -> str:
    text = "<blockquote expandable>"
    for track in tracks:
        pos = queue.add(chat_id, track)
        display_pos = pos if pos >= 1 else 1
        text += f"<b>{display_pos}.</b> {track.title}\n"
    text = text[:1948] + "</blockquote>"
    return text


@app.on_message(
    filters.command(
        [
            "play",
            "playforce",
            "cplay",
            "cplayforce",
            "vplay",
            "vplayforce",
            "cvplay",
            "cvplayforce",
        ]
    )
    & filters.group
    & ~app.bl_users
)
@lang.language()
@checkUB
async def play_hndlr(
    _,
    m: types.Message,
    force: bool = False,
    url: str = None,
    cplay: bool = False,
    video: bool = False,
) -> None:
    try:
        await m.delete()
    except Exception:
        pass

    chat_id = m.chat.id
    message_chat_id = m.chat.id
    if cplay:
        channel_id = await db.get_cmode(m.chat.id)
        if channel_id is None:
            return await safe_reply(
                m,
                "<blockquote>❌ Channel play is not enabled.\n\n"
                "To enable for linked channel:\n"
                "`/channelplay linked`\n\n"
                "To enable for any channel:\n"
                "`/channelplay [channel_id]`</blockquote>",
            )
        try:
            chat = await app.get_chat(channel_id)
            chat_id = channel_id
        except Exception:
            await db.set_cmode(m.chat.id, None)
            return await safe_reply(
                m,
                "<blockquote>❌ Cannot find channel!\n\n"
                "Please make sure I'm admin in the channel and channel exists.</blockquote>",
            )

        client = await db.get_client(channel_id)
        try:
            await app.get_chat_member(channel_id, client.id)
        except Exception:
            try:
                if chat.username:
                    invite_link = chat.username
                else:
                    try:
                        invite_link = chat.invite_link
                        if not invite_link:
                            invite_link = await app.export_chat_invite_link(channel_id)
                    except Exception:
                        return await safe_reply(
                            m,
                            f"<blockquote>❌ Assistant cannot join channel!\n\n"
                            f"Please add @{client.username if client.username else client.mention} "
                            f"to the channel as an admin with permission to join.</blockquote>",
                        )

                join_msg = await safe_reply(m, "<blockquote>🔌 Joining assistant to channel...</blockquote>")
                await client.join_chat(invite_link)
                await asyncio.sleep(1)
                try:
                    await join_msg.delete()
                except Exception:
                    pass
            except Exception as e:
                error_str = str(e)
                return await safe_reply(
                    m,
                    f"<blockquote>❌ Failed to join assistant to channel!\n\n"
                    f"Please manually add @{client.username if client.username else client.mention} "
                    f"to the channel as an admin with permission to join.\n\n"
                    f"Error: {error_str}</blockquote>",
                )

    if url:
        _label = url
    elif len(m.command) >= 2:
        _label = " ".join(m.command[1:])
    else:
        _label = "your song"
    _searching_msg = _searching_text(_label)

    try:
        sent = await safe_reply(m, _searching_msg)
    except FloodWait as e:
        await asyncio.sleep(e.value)
        try:
            sent = await safe_reply(m, _searching_msg)
        except FloodWait as e2:
            await asyncio.sleep(e2.value)
            return
        except Exception:
            return
    except Exception:
        return

    if not sent:
        return
    _anim_start = asyncio.get_running_loop().time()

    mention = m.from_user.mention
    media = tg.get_media(m.reply_to_message) if m.reply_to_message else None
    tracks = []
    file = None

    if media:
        setattr(sent, "lang", m.lang)
        file = await tg.download(m.reply_to_message, sent)

    elif url:
        if "playlist" in url:
            await safe_edit(sent, m.lang["playlist_fetch"])
            try:
                tracks = await yt.playlist(config.PLAYLIST_LIMIT, mention, url)
            except Exception:
                await safe_edit(
                    sent,
                    "<blockquote>❌ Failed to fetch playlist.\n\n"
                    "YouTube playlists are currently experiencing issues. "
                    "Please try a single track instead.</blockquote>",
                )
                return

            if not tracks:
                await safe_edit(sent, m.lang["playlist_error"])
                return

            file = tracks[0]
            tracks.remove(file)
            file.message_id = sent.id
        else:
            file = await yt.search(url, sent.id)

        if not file:
            await safe_edit(sent, m.lang["play_not_found"].format(config.SUPPORT_CHAT))
            return

    elif len(m.command) >= 2:
        query = " ".join(m.command[1:])
        file = await yt.search(query, sent.id)
        if not file:
            await safe_edit(sent, m.lang["play_not_found"].format(config.SUPPORT_CHAT))
            return

    if not file:
        return

    file.video = getattr(file, "video", False) or video
    if file.video:
        for track in tracks:
            track.video = True

    if not file.is_live and file.duration_sec > config.DURATION_LIMIT:
        await safe_edit(sent, m.lang["play_duration_limit"].format(config.DURATION_LIMIT // 60))
        return

    if await db.is_logger():
        await utils.play_log(m, file.title, file.duration)

    file.user = mention
    file.user_id = m.from_user.id
    if force:
        queue.force_add(chat_id, file)
    else:
        position = queue.add(chat_id, file)

        if await db.get_call(chat_id):
            play_now_kb = queue_play_now(chat_id, file.id)
            ok = await safe_edit(
                sent,
                m.lang["play_queued"].format(
                    position,
                    file.url,
                    file.title,
                    file.duration,
                    m.from_user.mention,
                ),
                reply_markup=play_now_kb,
            )
            if ok:
                pulse_colors(m.chat.id, sent.id, play_now_kb, pulses=10, interval=3.5)

            if tracks:
                added = playlist_to_queue(chat_id, tracks)
                try:
                    await app.send_message(
                        chat_id=m.chat.id,
                        text=m.lang["playlist_queued"].format(len(tracks)) + added,
                    )
                except Exception:
                    pass

            try:
                from MGBKINGS import preload
                asyncio.create_task(preload.start_preload(chat_id))
            except Exception:
                pass
            return

    if not file.file_path:
        await _show_downloading(sent, _anim_start, file.title)

        if file.is_live:
            file.file_path = await yt.download(file.id, is_live=True, video=False)
        else:
            file.file_path = await yt.get_play_source(file)

        if not file.file_path:
            await safe_edit(
                sent,
                "<blockquote>❌ Failed to stream media.\n\n"
                "Possible reasons:\n"
                "• YouTube bot detection (try again in a moment)\n"
                "• Video is region-blocked or private\n"
                "• Age-restricted content\n\n"
                f"Support: {config.SUPPORT_CHAT}</blockquote>",
            )
            return

    try:
        await tune.play_media(
            chat_id=chat_id,
            message=sent,
            media=file,
            message_chat_id=message_chat_id if chat_id != message_chat_id else None,
        )
        try:
            emoji = m.lang["play_emoji"]
            await m.react(emoji)
        except Exception:
            pass
    except Exception as e:
        error_msg = str(e)
        if "bot" in error_msg.lower() or "sign in" in error_msg.lower():
            await safe_edit(
                sent,
                "<blockquote>❌ YouTube bot detection triggered.\n\n"
                "Solution:\n"
                "• Wait a few minutes and try again\n"
                "• Try /radio for uninterrupted music\n\n"
                f"Support: {config.SUPPORT_CHAT}</blockquote>",
            )
        else:
            await safe_edit(
                sent,
                f"<blockquote>❌ Playback error:\n{error_msg}\n\n"
                f"Support: {config.SUPPORT_CHAT}</blockquote>",
            )
        return

    if not tracks:
        return
    added = playlist_to_queue(chat_id, tracks)
    try:
        from MGBKINGS import preload
        asyncio.create_task(preload.start_preload(chat_id))
    except Exception:
        pass
    try:
        await app.send_message(
            chat_id=m.chat.id,
            text=m.lang["playlist_queued"].format(len(tracks)) + added,
        )
    except Exception:
        pass
