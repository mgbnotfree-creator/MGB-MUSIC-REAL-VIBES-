# ==========================================================
# Copyright (c) 2026 MGB NOT FREE CODER
# All Rights Reserved.
#
# Project      : MGB API Telegram Music Bot
# Powered By   : ❖ MGB NOT FREE ❖
# Type         : API Based Telegram Music Bot
#
# Bot          : @Yasmeen_api_bot
# Channel      : https://t.me/MGB_SUPPROT_GROUP
# Group        : https://t.me/mgb_not_free_coder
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
# ✨ DOUBLE ANIMATION & EFFECT CONFIGURATION ✨
# ----------------------------------------------------------
RAIN_EMOJIS = ["❤️", "🔥", "🥰", "❤️‍🔥", "💥", "🤩", "⚡️", "💯", "✨", "🏆"]

EFFECT_IDS = [
    "5104841245755180586",  # 🔥 Fire
    "5046509860389126442",  # 🎉 Celebration
    "5159385139981059251",  # ❤️ Hearts
]

_LOAD_FRAMES = [
    "⏳ <b>लोड हो रहा है...</b>\n<blockquote>⚡ MGB NOT FREE CODER ⚡</blockquote>\n<code>■□□□□□□□□□</code>",
    "⌛ <b>डेटा कनेक्ट कर रहा है...</b>\n<blockquote>⚡ MGB NOT FREE CODER ⚡</blockquote>\n<code>■■■■□□□□□□</code>",
    "⏳ <b>इफेक्ट्स स्टार्ट कर रहा है...</b>\n<blockquote>⚡ MGB NOT FREE CODER ⚡</blockquote>\n<code>■■■■■■■□□□</code>",
    "✨ <b>बॉट तैयार है!</b>\n<blockquote>⚡ MGB NOT FREE CODER ⚡</blockquote>\n<code>■■■■■■■■■■</code>",
]

# ----------------------------------------------------------
# 🎨 RICH HTML COLOUR BUTTON ENGINE + AUTO COLOUR CHANGE 🎨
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
    return getattr(config, "SUPPORT_CHAT", None) or "https://t.me/mgb_not_free_coder"


def _build_start_rows(shift: int) -> list[list[dict]]:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/mgb_not_free_coder"
    channel_url = getattr(config, "SUPPORT_CHANNEL", None) or "https://t.me/MGB_SUPPROT_GROUP"
    owner_url = "https://t.me/MGB_NOT_FREE_1"
    bot_uname = _bot_username()

    c0 = _STYLE_CYCLE[(0 + shift) % 3]
    c1 = _STYLE_CYCLE[(1 + shift) % 3]
    c2 = _STYLE_CYCLE[(2 + shift) % 3]

    return [
        [{"text": "Add Me in your Group", "url": f"https://t.me/{bot_uname}?startgroup=true", "style": c0}],
        [{"text": "Join Today", "url": channel_url, "style": c1}],
        [
            {"text": "Updates", "url": channel_url, "style": c2},
            {"text": "Support", "url": support_url, "style": c2},
        ],
        [
            {"text": "Developer", "url": owner_url, "style": c0},
            {"text": "Website", "url": "https://github.com/mgbnotfree-creator/MGBMusic", "style": c0},
        ],
        [{"text": "Help & Commands", "url": f"https://t.me/{bot_uname}?start=help", "style": c1}],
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
            text = str(getattr(btn, "text", "") or "")
            url = getattr(btn, "url", None)
            cb = getattr(btn, "callback_data", None)
            if not text or (not url and not cb):
                continue
            r.append({
                "text": text,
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
    """Render HTML colored buttons using <tg-button type="url" style="primary|success|danger">."""
    out = []
    for row in rows:
        btns = []
        for b in row:
            text = html.escape(str(b.get("text", "")))
            style = b.get("style") if b.get("style") in _STYLE_CYCLE else "primary"
            u = html.escape(_to_url(url=b.get("url"), callback_data=b.get("callback_data")), quote=True)
            btns.append(f'<tg-button type="url" style="{style}" url="{u}">{text}</tg-button>')
        if btns:
            out.append(f'<tg-button-row align="center">{"".join(btns)}</tg-button-row>')
    return "".join(out)


def _compose_rich_payload(photo_url: str, caption: str, rows: list[list[dict]], cover_id: str) -> dict:
    safe_text = caption.replace("\n", "<br>")
    btn_html = _rows_to_tg_html(rows)
    rich_body = f"{safe_text}<br><br>{btn_html}" if btn_html else safe_text
    return {
        "html": f'<img src="tg://photo?id={cover_id}"/><br>{rich_body}',
        "media": [{"id": cover_id, "media": {"type": "photo", "media": photo_url}}],
    }


async def _send_rich_html_only(
    chat_id: int,
    photo_url: str,
    caption: str,
    rows: list[list[dict]],
    *,
    cover_id: str = "player_cover",
    pulses: int = 8,
    interval: float = 3.0,
) -> Optional[dict]:
    """Send rich HTML card with colored <tg-button> elements and no extra bottom keyboard."""
    token = _bot_token()
    if not token:
        return None

    rich_message = _compose_rich_payload(photo_url, caption, rows, cover_id)
    timeout = aiohttp.ClientTimeout(total=20, connect=8)

    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                f"https://api.telegram.org/bot{token}/sendRichMessage",
                json={"chat_id": chat_id, "rich_message": rich_message},
            ) as resp:
                result = await resp.json(content_type=None)
                if result.get("ok") and isinstance(result.get("result"), dict):
                    msg_id = result["result"].get("message_id")
                    if msg_id and rows:
                        _start_color_pulse(
                            chat_id,
                            msg_id,
                            photo_url,
                            caption,
                            rows,
                            cover_id=cover_id,
                            pulses=pulses,
                            interval=interval,
                        )
                    return result["result"]
                logger.warning(f"sendRichMessage failed: {result.get('description')}")
    except Exception as e:
        logger.warning(f"sendRichMessage error: {e}")

    return None


def _start_color_pulse(
    chat_id: int,
    message_id: int,
    photo_url: str,
    caption: str,
    rows: list[list[dict]],
    *,
    cover_id: str,
    pulses: int = 8,
    interval: float = 3.0,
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
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for _ in range(pulses):
                    await asyncio.sleep(interval)
                    cur_rows = _shift_rows(cur_rows, step=1)
                    rich_message = _compose_rich_payload(photo_url, caption, cur_rows, cover_id)
                    async with session.post(
                        f"https://api.telegram.org/bot{token}/editMessageRichMessage",
                        json={
                            "chat_id": chat_id,
                            "message_id": message_id,
                            "rich_message": rich_message,
                        },
                    ) as resp:
                        res = await resp.json(content_type=None)
                        if not res.get("ok"):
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


# ----------------------------------------------------------
# ✨ DOUBLE ANIMATION HELPERS ✨
# ----------------------------------------------------------
async def _emoji_burst(chat_id: int, message_id: int, emoji: str):
    try:
        await app.send_reaction(
            chat_id=chat_id,
            message_id=message_id,
            emoji=emoji,
            big=True,
        )
    except Exception:
        pass


async def _loading_animation(message: types.Message):
    msg = None
    try:
        try:
            msg = await message.reply_text(
                _LOAD_FRAMES[0],
                parse_mode=enums.ParseMode.HTML,
                effect_id=int(random.choice(EFFECT_IDS)),
            )
        except Exception:
            msg = await message.reply_text(
                _LOAD_FRAMES[0],
                parse_mode=enums.ParseMode.HTML,
            )

        for frame in _LOAD_FRAMES[1:]:
            await asyncio.sleep(0.35)
            try:
                await msg.edit_text(frame, parse_mode=enums.ParseMode.HTML)
            except Exception:
                break

        await asyncio.sleep(0.35)
        await msg.delete()
    except Exception:
        if msg:
            try:
                await msg.delete()
            except Exception:
                pass


async def _double_animation(message: types.Message):
    e1 = random.choice(["❤️", "🔥", "❤️‍🔥"])
    e2 = random.choice(["🔥", "🎉", "💥", "🤩", "⚡️"])

    async def _two_reactions():
        await _emoji_burst(message.chat.id, message.id, e1)
        await asyncio.sleep(0.75)
        await _emoji_burst(message.chat.id, message.id, e2)

    await asyncio.gather(
        _two_reactions(),
        _loading_animation(message),
    )


def _build_start_caption(user, private: bool) -> str:
    bot_title = html.escape(app.name or "MGBKINGS")
    if private and user:
        uname = html.escape(user.first_name or "User")
        return (
            f"<b>Welcome To {bot_title} !!</b>\n\n"
            f"<blockquote><b>˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼</b> • ᴍᴜsɪᴄ\n"
            f"⚡ ᴀ ɴᴇᴡ sᴏᴜɴᴅ ᴇxᴘᴇʀɪᴇɴᴄᴇ\n"
            f"ʙᴏʀɴ ᴛᴏ ᴘʟᴀʏ ᴍᴜsɪᴄ</blockquote>\n\n"
            f"<blockquote>🎧 <b>ʜᴇʏ, {uname}</b></blockquote>\n\n"
            f"<b>Enjoy Premium and unlimited Listening experience with ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ ✦</b>"
        )
    return (
        f"<b>Welcome To {bot_title} !!</b>\n\n"
        f"<blockquote><b>˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼</b> • ᴍᴜsɪᴄ\n"
        f"⚡ 24/7 ᴏɴʟɪɴᴇ • ᴄʀʏsᴛᴀʟ ᴄʟᴇᴀʀ ᴀᴜᴅɪᴏ</blockquote>\n\n"
        f"✦ <i>Use <code>/play</code> followed by a song name or link to start streaming.</i>"
    )


def _build_help_home_caption() -> str:
    support_url = getattr(config, "SUPPORT_CHAT", "https://t.me/mgb_not_free_coder")
    return (
        f'🔗 <b>ᴀsᴋ ʏᴏᴜʀ ᴅᴏᴜʙᴛs ᴀᴛ <a href="{support_url}">sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ</a></b>\n'
        f"❖ <b>ʜᴇʟᴘ ᴅᴇᴛᴀɪʟs</b> ❖\n"
        f"<blockquote>ᴄʜᴏᴏsᴇ ᴛʜᴇ ᴄᴀᴛᴇɢᴏʀʏ ꜰᴏʀ ᴡʜɪᴄʜ ʏᴏᴜ ᴡᴀɴɴᴀ ɢᴇᴛ ʜᴇʟᴘ.\n"
        f"👑 ᴠɪᴘ-sᴛʏʟᴇ sᴜᴘᴘᴏʀᴛ. ᴘʀɪᴏʀɪᴛʏ ʜᴇʟᴘ, ᴀɴʏᴛɪᴍᴇ.\n"
        f"🌐 ʟᴀɴɢᴜᴀɢᴇs: ᴀᴠᴀɪʟᴀʙʟᴇ ɪɴ 22 ʟᴀɴɢᴜᴀɢᴇs. ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅs ᴄᴀɴ ʙᴇ ᴜsᴇᴅ ᴡɪᴛʜ: <code>/</code></blockquote>"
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
    text = _build_start_caption(query.from_user, private)
    rows = _build_start_rows(next(_COLOR_SHIFT))
    pic = get_random_start_img()

    try:
        await query.message.delete()
    except Exception:
        pass

    await _send_rich_html_only(chat_id, pic, text, rows, cover_id="player_cover", pulses=8)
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
        help_text = _build_help_home_caption()
        try:
            mk = buttons.help_markup(query.lang, back=False, chat_id=chat_id, page=page)
        except TypeError:
            mk = buttons.help_markup(query.lang)
        rows = _markup_to_rows(mk, shift)
    elif category in ("main", "man") or data == "help":
        help_text = _build_help_home_caption()
        try:
            mk = buttons.help_markup(query.lang, back=False, chat_id=chat_id, page=0)
        except TypeError:
            mk = buttons.help_markup(query.lang)
        rows = _markup_to_rows(mk, shift)
    else:
        raw_text = (
            buttons.help_text(query.lang, category)
            or query.lang.get(f"help_{category}")
            or "Help content not found."
        )
        help_text = (
            f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b>\n"
            f"/{html.escape(category)}</blockquote>\n\n"
            f"{raw_text}"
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
    await _send_rich_html_only(chat_id, pic, help_text, rows, cover_id="help_cover", pulses=8)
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

    help_text = _build_help_home_caption()
    shift = next(_COLOR_SHIFT)
    try:
        mk = buttons.help_markup(m.lang, back=False, chat_id=m.chat.id, page=0)
    except TypeError:
        mk = buttons.help_markup(m.lang)
    rows = _markup_to_rows(mk, shift)
    pic = get_random_start_img()

    sent_data = await _send_rich_html_only(m.chat.id, pic, help_text, rows, cover_id="help_cover", pulses=8)
    if sent_data and "message_id" in sent_data:
        try:
            await app.send_reaction(m.chat.id, sent_data["message_id"], "👏", big=True)
        except Exception:
            pass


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
        await _double_animation(message)

    text = _build_start_caption(message.from_user, private)
    rows = _build_start_rows(next(_COLOR_SHIFT))
    pic = get_random_start_img()

    sent_data = await _send_rich_html_only(message.chat.id, pic, text, rows, cover_id="player_cover", pulses=8)
    if private and sent_data and "message_id" in sent_data:
        try:
            selected_emoji = random.choice(["🍓", "❤️‍🔥", "⚡", "🔥", "🥰", "🎉", "💖"])
            await asyncio.sleep(0.4)
            await app.send_reaction(message.chat.id, sent_data["message_id"], selected_emoji, big=True)
        except Exception:
            pass

    if private:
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
    sent = await utils.safe_text(
        message,
        f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b>\n/settings</blockquote>\n\n"
        + message.lang["start_settings"].format(message.chat.title),
        reply_markup=buttons.settings_markup(
            message.lang, admin_only, force_admin, "en", message.chat.id
        ),
        quote=True,
    )
    if sent:
        try:
            await app.send_reaction(message.chat.id, sent.id, "❤️", big=True)
        except Exception:
            pass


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
                   
