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
import os
import random
import aiohttp
from pyrogram import StopPropagation, enums, filters, types

from MGBKINGS import app, config, db, lang
from MGBKINGS.helpers import buttons, utils
from MGBKINGS.helpers._inline import (
    markup_to_botapi_dict,
    markup_to_tg_html,
    pulse_colors,
    stop_color_pulse,
)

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


# ----------------------------------------------------------
# 🎨 RICH HTML BUTTONS (sendRichMessage) + AUTO COLOR PULSE 🎨
# ----------------------------------------------------------
def get_random_start_img():
    raw = getattr(config, "START_IMG", None)
    if not raw:
        return "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"
    img_list = str(raw).split()
    if not img_list:
        return "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"
    return random.choice(img_list)


def _bot_username() -> str:
    return getattr(app, "username", None) or "Yasmeen_api_bot"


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


def _build_start_caption(user, private: bool) -> str:
    bot_title = html.escape(app.name or "MGBKINGS")
    if private and user:
        user_tag = user.mention if getattr(user, "mention", None) else html.escape(user.first_name or "User")
        return (
            f"<b>Welcome To {bot_title} !!</b>\n\n"
            f"<blockquote><b>˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼</b> • ᴍᴜsɪᴄ\n"
            f"⚡ ᴀ ɴᴇᴡ sᴏᴜɴᴅ ᴇxᴘᴇʀɪᴇɴᴄᴇ\n"
            f"ʙᴏʀɴ ᴛᴏ ᴘʟᴀʏ ᴍᴜsɪᴄ</blockquote>\n\n"
            f"<blockquote>🎧 <b>ʜᴇʏ, {user_tag}</b></blockquote>\n\n"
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


def _build_html_button_block(markup: types.InlineKeyboardMarkup) -> str:
    """Build <tg-button type="url" style="..." url="..."> rows."""
    rows = getattr(markup, "inline_keyboard", None) or []
    html_rows = []
    for row in rows:
        btns = []
        for btn in row:
            label = html.escape(str(getattr(btn, "text", "") or ""))
            url = getattr(btn, "url", None)
            cb = getattr(btn, "callback_data", None)
            if not label or (not url and not cb):
                continue
            raw_style = getattr(btn, "style", None)
            style_val = str(
                getattr(raw_style, "value", None) or getattr(raw_style, "name", None) or raw_style or "primary"
            ).lower()
            style = style_val if style_val in ("primary", "success", "danger") else "primary"
            target_url = html.escape(_to_url(url=url, callback_data=cb), quote=True)
            btns.append(f'<tg-button type="url" style="{style}" url="{target_url}">{label}</tg-button>')
        if btns:
            html_rows.append(f'<tg-button-row align="center">{"".join(btns)}</tg-button-row>')
    if html_rows:
        return "".join(html_rows)

    rendered = markup_to_tg_html(markup)
    return rendered if rendered else ""


async def _send_rich_html_card(
    chat_id: int,
    photo_url: str,
    caption: str,
    markup: types.InlineKeyboardMarkup,
    pulses: int = 8,
):
    bot_token = getattr(config, "BOT_TOKEN", None) or os.getenv("BOT_TOKEN")
    timeout = aiohttp.ClientTimeout(total=15)

    if bot_token:
        safe_text = caption.replace("\n", "<br>")
        html_buttons = _build_html_button_block(markup)
        rich_body = f"{safe_text}<br><br>{html_buttons}" if html_buttons else safe_text
        rich_message = {
            "html": f'<img src="tg://photo?id=player_cover"/><br>{rich_body}',
            "media": [{"id": "player_cover", "media": {"type": "photo", "media": photo_url}}],
        }
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"https://api.telegram.org/bot{bot_token}/sendRichMessage",
                    json={"chat_id": chat_id, "rich_message": rich_message},
                ) as resp:
                    result = await resp.json()
                    if result.get("ok"):
                        res = result["result"]
                        msg_id = res.get("message_id")
                        if msg_id:
                            pulse_colors(chat_id, msg_id, markup, pulses=pulses, interval=3.0)
                        return res
        except Exception:
            pass

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    f"https://api.telegram.org/bot{bot_token}/sendPhoto",
                    json={
                        "chat_id": chat_id,
                        "photo": photo_url,
                        "caption": caption,
                        "parse_mode": "HTML",
                        "reply_markup": markup_to_botapi_dict(markup),
                    },
                ) as resp:
                    result = await resp.json()
                    if result.get("ok"):
                        res = result["result"]
                        msg_id = res.get("message_id")
                        if msg_id:
                            pulse_colors(chat_id, msg_id, markup, pulses=pulses, interval=3.0)
                        return res
        except Exception:
            pass

    try:
        sent_msg = await utils.send_media(
            chat_id=chat_id,
            media=photo_url,
            caption=caption,
            reply_markup=markup,
        )
        if sent_msg:
            pulse_colors(chat_id, sent_msg.id, markup, pulses=pulses, interval=3.0)
            return {"message_id": sent_msg.id}
    except Exception:
        try:
            sent_msg = await app.send_message(
                chat_id=chat_id,
                text=caption,
                reply_markup=markup,
            )
            if sent_msg:
                pulse_colors(chat_id, sent_msg.id, markup, pulses=pulses, interval=3.0)
                return {"message_id": sent_msg.id}
        except Exception:
            pass
    return None


# ----------------------------------------------------------
# 🚀 CALLBACK OVERRIDES (START & HELP WITH RICH BUTTONS + AUTO COLOUR) 🚀
# ----------------------------------------------------------
@app.on_callback_query(filters.regex(r"^start$") & ~app.bl_users, group=-1)
@lang.language()
async def rich_start_cb(_, query: types.CallbackQuery):
    await query.answer()
    chat_id = query.message.chat.id
    stop_color_pulse(chat_id, query.message.id)
    private = query.message.chat.type == enums.ChatType.PRIVATE
    _text = _build_start_caption(query.from_user, private)
    markup = buttons.start_key(query.lang, private)

    try:
        await query.message.delete()
    except Exception:
        pass

    random_pic = get_random_start_img()
    await _send_rich_html_card(chat_id, random_pic, _text, markup, pulses=8)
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
    stop_color_pulse(chat_id, query.message.id)

    if category.startswith("page_"):
        try:
            page = int(category.split("_", 1)[1])
        except ValueError:
            page = 0
        help_text = _build_help_home_caption()
        help_markup = buttons.help_markup(query.lang, back=False, chat_id=chat_id, page=page)
        try:
            await query.edit_message_caption(caption=help_text, reply_markup=help_markup)
            pulse_colors(chat_id, query.message.id, help_markup, pulses=8, interval=3.0)
            raise StopPropagation
        except StopPropagation:
            raise
        except Exception:
            try:
                await query.edit_message_text(text=help_text, reply_markup=help_markup)
                pulse_colors(chat_id, query.message.id, help_markup, pulses=8, interval=3.0)
                raise StopPropagation
            except StopPropagation:
                raise
            except Exception:
                pass

    elif category in ("main", "man") or data == "help":
        help_text = _build_help_home_caption()
        help_markup = buttons.help_markup(query.lang, back=False, chat_id=chat_id, page=0)
    else:
        raw_text = (
            buttons.help_text(query.lang, category)
            or query.lang.get(f"help_{category}")
            or "Help content not found."
        )
        help_text = (
            f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b>\n"
            f"/{category}</blockquote>\n\n"
            f"{raw_text}"
        )
        help_markup = buttons.help_markup(query.lang, back=True, chat_id=chat_id)

    try:
        await query.message.delete()
    except Exception:
        pass

    random_pic = get_random_start_img()
    await _send_rich_html_card(chat_id, random_pic, help_text, help_markup, pulses=8)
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
    help_markup = buttons.help_markup(m.lang, back=False, chat_id=m.chat.id, page=0)
    random_pic = get_random_start_img()
    sent_data = await _send_rich_html_card(m.chat.id, random_pic, help_text, help_markup, pulses=8)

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

    _text = _build_start_caption(message.from_user, private)
    markup = buttons.start_key(message.lang, private)
    random_pic = get_random_start_img()
    sent_data = await _send_rich_html_card(message.chat.id, random_pic, _text, markup, pulses=8)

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
    markup = buttons.settings_markup(
        message.lang, admin_only, force_admin, "en", message.chat.id
    )
    sent = await utils.safe_text(
        message,
        f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b>\n/settings</blockquote>\n\n"
        + message.lang["start_settings"].format(message.chat.title),
        reply_markup=markup,
        quote=True,
    )
    if sent:
        pulse_colors(message.chat.id, sent.id, markup, pulses=6, interval=3.0)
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
