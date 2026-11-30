# ==========================================================
# Copyright (c) 2026 MGB NOT FREE CODER
# All Rights Reserved.
#
# Project      : MGBKINGS API Telegram Music Bot
# Powered By   : ❖ MGB NOT FREE ❖
# Type         : API Based Telegram Music Bot
#
# Channel      : https://t.me/MGB_SUPPROT_GROUP
# Group        : https://t.me/BOT_TESTING_MGB
# ==========================================================

import asyncio
import html
import itertools
import os
import random
from typing import Optional

import aiohttp
from pyrogram import StopPropagation, enums, filters, types

from MGBKINGS import app, config, db, lang, logger
from MGBKINGS.helpers import buttons, utils

# ----------------------------------------------------------
# ⚡ FAST STREAMING INTRO TEXT (WITH EFFECT, NO QUOTE) ⚡
# ----------------------------------------------------------
EFFECT_IDS = [
    "5104841245755180586",  # 🔥 Fire
    "5046509860389126442",  # 🎉 Celebration
    "5159385139981059251",  # ❤️ Hearts
]

_INTRO_CHUNKS = [
    "Hey...",
    "Hey, We are starting...",
    "Listen to free music in telegram VCs and in private...",
]

# ----------------------------------------------------------
# 🎨 AUTO COLOUR CHANGE + FULL-WIDTH HTML BUTTON ENGINE 🎨
# ----------------------------------------------------------
_STYLE_CYCLE = ("primary", "success", "danger")
_COLOR_SHIFT = itertools.count(0)
_PULSE_TASKS: dict[tuple[int, int], asyncio.Task] = {}


def _bot_token() -> str:
    return getattr(config, "BOT_TOKEN", None) or os.getenv("BOT_TOKEN", "")


def _bot_username() -> str:
    return getattr(app, "username", None) or "Yasmeen_api_bot"


def get_random_start_img() -> str:
    raw = getattr(config, "START_IMG", None)
    if not raw:
        return "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"
    img_list = str(raw).split()
    return random.choice(img_list) if img_list else "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"


def _stop_pulse(chat_id: int, message_id: int) -> None:
    task = _PULSE_TASKS.pop((chat_id, message_id), None)
    if task and not task.done():
        task.cancel()


def _to_url(url=None, callback_data=None) -> str:
    if url:
        u = str(url).strip()
        if u.startswith("tg://openmessage"):
            return "https://t.me/MGB_NOT_FREE_1"
        return u
    bot_uname = _bot_username()
    cb = str(callback_data or "").strip()
    if cb == "help" or cb.startswith("help_"):
        return f"https://t.me/{bot_uname}?start=help"
    if cb == "start":
        return f"https://t.me/{bot_uname}?start=true"
    return getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"


async def _fast_text_intro(chat_id: int) -> None:
    """Stream intro text at top with effect (no reply/quote box)."""
    token = _bot_token()
    if not token:
        return

    timeout = aiohttp.ClientTimeout(total=10, connect=5)
    draft_id = random.randint(1000, 999999)
    used_draft = False

    async with aiohttp.ClientSession(timeout=timeout) as session:
        # 1) Try native streaming draft first (smooth fade-in typing)
        try:
            for chunk in _INTRO_CHUNKS:
                async with session.post(
                    f"https://api.telegram.org/bot{token}/sendMessageDraft",
                    json={"chat_id": chat_id, "draft_id": draft_id, "text": chunk},
                ) as resp:
                    res = await resp.json(content_type=None)
                    if not res.get("ok"):
                        used_draft = False
                        break
                    used_draft = True
                await asyncio.sleep(0.32)
            if used_draft:
                await asyncio.sleep(0.35)
                return
        except Exception:
            used_draft = False

        # 2) Fallback: clean unquoted message with effect + fast typing edit
        msg_id = None
        try:
            payload = {
                "chat_id": chat_id,
                "text": _INTRO_CHUNKS[0],
                "message_effect_id": random.choice(EFFECT_IDS),
            }
            async with session.post(f"https://api.telegram.org/bot{token}/sendMessage", json=payload) as resp:
                res = await resp.json(content_type=None)
                if res.get("ok"):
                    msg_id = res["result"]["message_id"]
            if not msg_id:
                async with session.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": chat_id, "text": _INTRO_CHUNKS[0]},
                ) as resp:
                    res = await resp.json(content_type=None)
                    if res.get("ok"):
                        msg_id = res["result"]["message_id"]

            if msg_id:
                for chunk in _INTRO_CHUNKS[1:]:
                    await asyncio.sleep(0.28)
                    await session.post(
                        f"https://api.telegram.org/bot{token}/editMessageText",
                        json={"chat_id": chat_id, "message_id": msg_id, "text": chunk},
                    )
                await asyncio.sleep(0.35)
                await session.post(
                    f"https://api.telegram.org/bot{token}/deleteMessage",
                    json={"chat_id": chat_id, "message_id": msg_id},
                )
        except Exception:
            pass


def _build_start_rows(shift: int) -> list[list[dict]]:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"
    channel_url = getattr(config, "SUPPORT_CHANNEL", None) or "https://t.me/MGB_SUPPROT_GROUP"
    owner_url = "https://t.me/MGB_NOT_FREE_1"
    bot_uname = _bot_username()

    c0 = _STYLE_CYCLE[(0 + shift) % 3]
    c1 = _STYLE_CYCLE[(1 + shift) % 3]
    c2 = _STYLE_CYCLE[(2 + shift) % 3]

    return [
        [{"text": "Add Me in your Group", "url": f"https://t.me/{bot_uname}?startgroup=true", "style": c0}],
        [{"text": "Join Today", "url": channel_url, "style": c0}],
        [
            {"text": "Updates", "url": channel_url, "style": c1},
            {"text": "Support", "url": support_url, "style": c1},
        ],
        [
            {"text": "Developer", "url": owner_url, "style": c1},
            {"text": "Website", "url": "https://github.com/mgbnotfree-creator/MGBMusic", "style": c1},
        ],
        [{"text": "Help & Commands", "url": f"https://t.me/{bot_uname}?start=help", "style": c2}],
    ]


def _markup_to_rows(markup, shift: int = 0) -> list[list[dict]]:
    if not markup:
        return []
    if isinstance(markup, list):
        return markup
    kb = getattr(markup, "inline_keyboard", None) or []
    rows = []
    idx = 0
    for row in kb:
        r = []
        for btn in row:
            st = _STYLE_CYCLE[(idx + shift) % 3]
            idx += 1
            raw_text = str(getattr(btn, "text", "") or "").strip()
            url = getattr(btn, "url", None)
            cb = getattr(btn, "callback_data", None)
            if not raw_text or (not url and not cb):
                continue
            r.append({
                "text": raw_text,
                "url": _to_url(url=url, callback_data=cb),
                "style": st,
            })
        if r:
            rows.append(r)
    return rows


def _shift_rows(rows: list[list[dict]], step: int = 1) -> list[list[dict]]:
    out = []
    for row in rows:
        nr = []
        for b in row:
            nb = dict(b)
            cur = nb.get("style", "primary")
            if cur in _STYLE_CYCLE:
                nb["style"] = _STYLE_CYCLE[(_STYLE_CYCLE.index(cur) + step) % 3]
            nr.append(nb)
        out.append(nr)
    return out


def _rows_to_tg_html(rows: list[list[dict]]) -> str:
    """Full-width <tg-button-row> (no align="center") so buttons stretch wide."""
    out = []
    for row in rows:
        btns = []
        for b in row:
            text = html.escape(str(b.get("text", "")))
            style = b.get("style") if b.get("style") in _STYLE_CYCLE else "primary"
            u = html.escape(_to_url(url=b.get("url"), callback_data=b.get("callback_data")), quote=True)
            btns.append(f'<tg-button type="url" style="{style}" url="{u}">{text}</tg-button>')
        if btns:
            out.append(f"<tg-button-row>{''.join(btns)}</tg-button-row>")
    return "".join(out)


def _compose_rich_payload(photo_url: str, body_html: str, rows: list[list[dict]], cover_id: str) -> dict:
    btn_html = _rows_to_tg_html(rows) if rows else ""
    full_html = f'<img src="tg://photo?id={cover_id}"/>{body_html}{btn_html}'
    return {
        "html": full_html,
        "media": [{"id": cover_id, "media": {"type": "photo", "media": photo_url}}],
    }


async def _edit_rich(
    session: aiohttp.ClientSession,
    token: str,
    chat_id: int,
    message_id: int,
    rich_message: dict,
) -> bool:
    for method in ("editMessageRichMessage", "editRichMessage"):
        try:
            async with session.post(
                f"https://api.telegram.org/bot{token}/{method}",
                json={
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "rich_message": rich_message,
                },
            ) as resp:
                res = await resp.json(content_type=None)
                if res.get("ok"):
                    return True
                desc = str(res.get("description") or "")
                if "message is not modified" in desc.lower():
                    return True
                if "not found" not in desc.lower():
                    logger.warning(f"{method} failed: {desc}")
        except Exception as e:
            logger.warning(f"{method} error: {e}")
    return False


def _start_color_pulse(
    chat_id: int,
    message_id: int,
    photo_url: str,
    body_html: str,
    rows: list[list[dict]],
    *,
    cover_id: str,
    pulses: int = 12,
    interval: float = 4.0,
) -> None:
    if not chat_id or not message_id or not rows:
        return
    _stop_pulse(chat_id, message_id)
    token = _bot_token()
    if not token:
        return

    async def _runner():
        cur_rows = rows
        timeout = aiohttp.ClientTimeout(total=15, connect=6)
        fails = 0
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for _ in range(pulses):
                    await asyncio.sleep(interval)
                    cur_rows = _shift_rows(cur_rows, step=1)
                    rich_message = _compose_rich_payload(photo_url, body_html, cur_rows, cover_id)
                    ok = await _edit_rich(session, token, chat_id, message_id, rich_message)
                    if ok:
                        fails = 0
                    else:
                        fails += 1
                        if fails >= 2:
                            break
        except asyncio.CancelledError:
            pass
        except Exception:
            pass
        finally:
            _PULSE_TASKS.pop((chat_id, message_id), None)

    try:
        _PULSE_TASKS[(chat_id, message_id)] = asyncio.get_running_loop().create_task(_runner())
    except RuntimeError:
        pass

async def _send_rich_html_only(
    chat_id: int,
    photo_url: str,
    body_html: str,
    rows: list[list[dict]],
    *,
    cover_id: str = "player_cover",
    typing_preview_html: Optional[str] = None,
    pulses: int = 12,
    interval: float = 4.0,
) -> Optional[dict]:
    token = _bot_token()
    if not token:
        return None

    timeout = aiohttp.ClientTimeout(total=20, connect=8)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            # Step 1: Send initial card (if typing preview is given, show typing stage first)
            initial_html = typing_preview_html if typing_preview_html else body_html
            initial_rows = [] if typing_preview_html else rows
            rich_message = _compose_rich_payload(photo_url, initial_html, initial_rows, cover_id)

            async with session.post(
                f"https://api.telegram.org/bot{token}/sendRichMessage",
                json={"chat_id": chat_id, "rich_message": rich_message},
            ) as resp:
                result = await resp.json(content_type=None)
                if not (result.get("ok") and isinstance(result.get("result"), dict)):
                    logger.warning(f"sendRichMessage failed: {result.get('description')}")
                    return None

                res_data = result["result"]
                msg_id = res_data.get("message_id")

            # Step 2: Reveal full text inside card (typing feel)
            if typing_preview_html and msg_id:
                await asyncio.sleep(0.35)
                await _edit_rich(
                    session,
                    token,
                    chat_id,
                    msg_id,
                    _compose_rich_payload(photo_url, body_html, [], cover_id),
                )
                # Step 3: Reveal full-width colored buttons
                await asyncio.sleep(0.35)
                await _edit_rich(
                    session,
                    token,
                    chat_id,
                    msg_id,
                    _compose_rich_payload(photo_url, body_html, rows, cover_id),
                )

            if msg_id and rows:
                _start_color_pulse(
                    chat_id,
                    msg_id,
                    photo_url,
                    body_html,
                    rows,
                    cover_id=cover_id,
                    pulses=pulses,
                    interval=interval,
                )
            return res_data
    except Exception as e:
        logger.warning(f"sendRichMessage error: {e}")

    return None


# ----------------------------------------------------------
# 📝 COMPACT HTML TEXT BUILDERS (ZERO EXTRA BLANK GAPS) 📝
# ----------------------------------------------------------
def _build_start_preview_html() -> str:
    bot_title = html.escape(app.name or "MGB_KINGS_MUSIC")
    return (
        f"<b>Welcome To <i>{bot_title}</i>!!</b>"
        f"<blockquote> </blockquote>"
        f"<blockquote> </blockquote>"
    )


def _build_start_html(user, private: bool) -> str:
    bot_title = html.escape(app.name or "MGB_KINGS_MUSIC")
    if private and user:
        uname = html.escape(user.first_name or "User")
        return (
            f"<b>Welcome To <i>{bot_title}</i>!!</b>"
            f"<blockquote><b><i>˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼</i> • ᴍᴜsɪᴄ</b><br>"
            f"⚡ ᴀ ɴᴇᴡ sᴏᴜɴᴅ ᴇxᴘᴇʀɪᴇɴᴄᴇ<br>"
            f"ʙᴏʀɴ ᴛᴏ ᴘʟᴀʏ ᴍᴜsɪᴄ</blockquote>"
            f"<blockquote>🎧 <b>ʜᴇʏ, {uname}</b></blockquote>"
            f"<blockquote><b>Enjoy Premium and unlimited Listening experience with <i>{bot_title}</i> ✦</b></blockquote>"
        )
    return (
        f"<b>Welcome To <i>{bot_title}</i>!!</b>"
        f"<blockquote><b><i>˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼</i> • ᴍᴜsɪᴄ</b><br>"
        f"⚡ 24/7 ᴏɴʟɪɴᴇ • ᴄʀʏsᴛᴀʟ ᴄʟᴇᴀʀ ᴀᴜᴅɪᴏ</blockquote>"
        f"<blockquote>✦ Use <code>/play</code> followed by a song name or link.</blockquote>"
    )


def _build_help_html() -> str:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"
    return (
        f'🔗 <b>ᴀsᴋ ʏᴏᴜʀ ᴅᴏᴜʙᴛs ᴀᴛ <a href="{support_url}">sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ</a></b><br>'
        f"❖ <b>ʜᴇʟᴘ ᴅᴇᴛᴀɪʟs</b> ❖"
        f"<blockquote>ᴄʜᴏᴏsᴇ ᴛʜᴇ ᴄᴀᴛᴇɢᴏʀʏ ꜰᴏʀ ᴡʜɪᴄʜ ʏᴏᴜ ᴡᴀɴɴᴀ ɢᴇᴛ ʜᴇʟᴘ.<br>"
        f"👑 ᴠɪᴘ-sᴛʏʟᴇ sᴜᴘᴘᴏʀᴛ • 22 ʟᴀɴɢᴜᴀɢᴇs • ᴘʀᴇꜰɪx: <code>/</code></blockquote>"
    )


# ----------------------------------------------------------
# 🚀 CALLBACK OVERRIDES (START & HELP WITH RICH HTML BUTTONS) 🚀
# ----------------------------------------------------------
@app.on_callback_query(filters.regex(r"^start$") & ~app.bl_users, group=-1)
@lang.language()
async def rich_start_cb(_, query: types.CallbackQuery):
    await query.answer()
    chat_id = query.message.chat.id
    _stop_pulse(chat_id, query.message.id)
    private = query.message.chat.type == enums.ChatType.PRIVATE
    body_html = _build_start_html(query.from_user, private)
    rows = _build_start_rows(next(_COLOR_SHIFT))
    pic = get_random_start_img()

    try:
        await query.message.delete()
    except Exception:
        pass

    await _send_rich_html_only(chat_id, pic, body_html, rows, cover_id="player_cover")
    raise StopPropagation


@app.on_callback_query(filters.regex(r"^help$|^help_") & ~app.bl_users, group=-1)
@lang.language()
async def rich_help_categories_cb(_, query: types.CallbackQuery):
    data = query.data
    category = data.replace("help_", "") if data.startswith("help_") else "main"

    if category == "langs":
        return

    await query.answer()
    chat_id = query.message.chat.id
    _stop_pulse(chat_id, query.message.id)
    shift = next(_COLOR_SHIFT)

    if category.startswith("page_"):
        try:
            page = int(category.split("_", 1)[1])
        except ValueError:
            page = 0
        help_html = _build_help_html()
        try:
            mk = buttons.help_markup(query.lang, back=False, chat_id=chat_id, page=page)
        except TypeError:
            mk = buttons.help_markup(query.lang)
        rows = _markup_to_rows(mk, shift)
    elif category in ("main", "man") or data == "help":
        help_html = _build_help_html()
        try:
            mk = buttons.help_markup(query.lang, back=False, chat_id=chat_id)
        except TypeError:
            mk = buttons.help_markup(query.lang)
        rows = _markup_to_rows(mk, shift)
    else:
        raw_text = (
            buttons.help_text(query.lang, category)
            or query.lang.get(f"help_{category}")
            or "Help content not found."
        )
        safe_raw = str(raw_text).replace("\n", "<br>")
        help_html = (
            f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b><br>"
            f"/{html.escape(category)}</blockquote>{safe_raw}"
        )
        try:
            mk = buttons.help_markup(query.lang, back=True, chat_id=chat_id)
        except TypeError:
            mk = buttons.help_markup(query.lang, back=True)
        rows = _markup_to_rows(mk, shift)

    try:
        await query.message.delete()
    except Exception:
        pass

    pic = get_random_start_img()
    await _send_rich_html_only(chat_id, pic, help_html, rows, cover_id="help_cover")
    raise StopPropagation


# ----------------------------------------------------------
# 🤖 BOT COMMANDS (START, HELP, SETTINGS) 🤖
# ----------------------------------------------------------
@app.on_message(filters.command(["help"]) & ~app.bl_users)
@lang.language()
async def _help(_, m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass

    help_html = _build_help_html()
    shift = next(_COLOR_SHIFT)
    try:
        mk = buttons.help_markup(m.lang, back=False, chat_id=m.chat.id)
    except TypeError:
        mk = buttons.help_markup(m.lang)
    rows = _markup_to_rows(mk, shift)
    pic = get_random_start_img()

    await _send_rich_html_only(m.chat.id, pic, help_html, rows, cover_id="help_cover")


@app.on_message(filters.command(["start"]))
@lang.language()
async def start(_, message: types.Message):
    if message.chat.type != enums.ChatType.PRIVATE:
        try:
            await message.delete()
        except Exception:
            pass

    if not message.from_user:
        return
    if message.from_user.id in app.bl_users and message.from_user.id not in db.notified:
        return await message.reply_text(message.lang["bl_user_notify"])
    if len(message.command) > 1 and message.command[1] == "help":
        return await _help(_, message)

    private = message.chat.type == enums.ChatType.PRIVATE
    if private:
        await _fast_text_intro(message.chat.id)

    body_html = _build_start_html(message.from_user, private)
    rows = _build_start_rows(next(_COLOR_SHIFT))
    pic = get_random_start_img()

    await _send_rich_html_only(
        message.chat.id,
        pic,
        body_html,
        rows,
        cover_id="player_cover",
        typing_preview_html=_build_start_preview_html() if private else None,
    )

    if private:
        try:
            await app.send_message(
                message.chat.id,
                "✦ Send the Song name directly in this chat, I'll download it for you, or use <code>/play {song name}</code>",
                parse_mode=enums.ParseMode.HTML,
            )
        except Exception:
            pass

        if await db.is_user(message.from_user.id):
            return
        await utils.send_log(message)
        return await db.add_user(message.from_user.id)


@app.on_message(filters.command(["playmode", "settings"]) & filters.group & ~app.bl_users)
@lang.language()
async def settings(_, message: types.Message):
    try:
        await message.delete()
    except Exception:
        pass
    admin_only = await db.get_play_mode(message.chat.id)
    force_admin = await db.get_force_mode(message.chat.id)
    await utils.safe_text(
        message,
        f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b>\n/settings</blockquote>\n\n"
        + message.lang["start_settings"].format(message.chat.title),
        reply_markup=buttons.settings_markup(
            message.lang, admin_only, force_admin, "en", message.chat.id
        ),
        quote=True,
    )


@app.on_message(filters.new_chat_members, group=7)
@lang.language()
async def _new_member(_, message: types.Message):
    if message.chat.type != enums.ChatType.SUPERGROUP:
        try:
            return await app.leave_chat(message.chat.id)
        except Exception:
            return
    for member in message.new_chat_members:
        if member.id == app.id:
            if await db.is_chat(message.chat.id):
                return
            await db.add_chat(message.chat.id)
    
