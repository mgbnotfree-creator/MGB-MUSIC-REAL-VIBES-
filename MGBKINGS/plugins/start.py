# ==========================================================
# Copyright (c) 2026 MGB NOT FREE CODER
# All Rights Reserved.
#
# Project      : MGBKINGS API Telegram Music Bot
# Powered By   : ❖ MGB NOT FREE ❖
# Type         : API Based Telegram Music Bot
#
# Channel      : https://t.me/MGB_SUPPROT_GROUP
# Group        : https://t.me/mgb_not_free_coder
# ==========================================================

import asyncio
import hashlib
import html
import io
import itertools
import json
import os
import random
import re
from pathlib import Path
from typing import Optional

import aiohttp
from PIL import Image
from pyrogram import StopPropagation, enums, filters, types

from MGBKINGS import app, config, db, lang, logger
from MGBKINGS.helpers import buttons, utils

# ----------------------------------------------------------
# ✨ DOUBLE ANIMATION & EFFECT CONFIGURATION ✨
# ----------------------------------------------------------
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
# 🎨 RICH HTML ENGINE (EXACT welcome.py sendRichMessage + AUTO COLOR) 🎨
# ----------------------------------------------------------
_HTTP: Optional[aiohttp.ClientSession] = None
_RICH_STATE: dict[tuple[int, int], dict] = {}
_PULSE_TASKS: dict[tuple[int, int], asyncio.Task] = {}
_CACHE_DIR = Path("cache")
_STYLE_CYCLE = ("primary", "success", "danger")
_COLOR_SHIFT = itertools.count(0)

_HELP_CATEGORIES = [
    # Page 1
    ("admins", "Admin"),
    ("auth", "Auth"),
    ("broadcast", "G-Cast"),
    ("blacklist", "BL-Chat"),
    ("ban", "BL-Users"),
    ("play", "C-Play"),
    ("extra", "G-Ban"),
    ("loop", "Loop"),
    ("active", "Log"),
    # Page 2
    ("control", "Control"),
    ("seek", "Seek"),
    ("shuffle", "Shuffle"),
    ("queue", "Queue"),
    ("group", "Group"),
    ("clean", "Clean"),
    ("sticker", "Sticker"),
    ("tag", "Tag"),
    ("ping", "Ping"),
    ("sudo", "Sudo"),
    ("restart", "Restart"),
]


def _get_session() -> aiohttp.ClientSession:
    global _HTTP
    if _HTTP is None or _HTTP.closed:
        _HTTP = aiohttp.ClientSession()
    return _HTTP


def _bot_token() -> str:
    return getattr(config, "BOT_TOKEN", None) or os.getenv("BOT_TOKEN", "")


def get_random_start_img() -> str:
    raw = getattr(config, "START_IMG", None)
    if not raw:
        return "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"
    img_list = str(raw).split()
    return random.choice(img_list) if img_list else "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"


def _btn(text: str, *, url: str = None, callback_data: str = None, style: Optional[str] = "primary") -> dict:
    item = {"text": text, "style": style}
    if url:
        item["url"] = url
    if callback_data:
        item["callback_data"] = callback_data
    return item


def _build_buttons_html(rows: list[list[dict]], neutral_style: Optional[str] = "secondary") -> str:
    """Exact welcome.py <tg-button-row><tg-button> HTML builder."""
    rows_html = []
    for row in rows:
        btns_html = []
        for b in row:
            raw_st = b.get("style")
            style = raw_st if raw_st in _STYLE_CYCLE else neutral_style
            style_attr = f' style="{style}"' if style else ""
            text = html.escape(str(b.get("text", "")))
            if b.get("url"):
                u = html.escape(str(b["url"]), quote=True)
                btns_html.append(f'<tg-button type="url"{style_attr} url="{u}">{text}</tg-button>')
            elif b.get("callback_data"):
                cb = html.escape(str(b["callback_data"]), quote=True)
                btns_html.append(f'<tg-button type="callback"{style_attr} data="{cb}">{text}</tg-button>')
        if btns_html:
            rows_html.append(f'<tg-button-row align="center">{"".join(btns_html)}</tg-button-row>')
    return "".join(rows_html)


def _rows_to_botapi_kb(rows: list[list[dict]]) -> dict:
    kb = []
    for row in rows:
        r = []
        for b in row:
            item = {"text": b["text"]}
            if b.get("url"):
                item["url"] = b["url"]
            if b.get("callback_data"):
                item["callback_data"] = b["callback_data"]
            if b.get("style") in _STYLE_CYCLE:
                item["style"] = b["style"]
            r.append(item)
        if r:
            kb.append(r)
    return {"inline_keyboard": kb}


def _rows_to_pyrogram_markup(rows: list[list[dict]]) -> types.InlineKeyboardMarkup:
    smap = {
        "primary": enums.ButtonStyle.PRIMARY,
        "success": enums.ButtonStyle.SUCCESS,
        "danger": enums.ButtonStyle.DANGER,
    }
    kb = []
    for row in rows:
        r = []
        for b in row:
            kw = {"text": b["text"]}
            if b.get("url"):
                kw["url"] = b["url"]
            if b.get("callback_data"):
                kw["callback_data"] = b["callback_data"]
            st = smap.get(b.get("style"))
            if st is not None:
                kw["style"] = st
            r.append(types.InlineKeyboardButton(**kw))
        if r:
            kb.append(r)
    return types.InlineKeyboardMarkup(kb)


def _shift_rows(rows: list[list[dict]], step: int = 1) -> list[list[dict]]:
    shifted = []
    for row in rows:
        new_row = []
        for b in row:
            nb = dict(b)
            st = nb.get("style")
            if st in _STYLE_CYCLE:
                nb["style"] = _STYLE_CYCLE[(_STYLE_CYCLE.index(st) + step) % len(_STYLE_CYCLE)]
            new_row.append(nb)
        shifted.append(new_row)
    return shifted


def _to_clean_png(raw_bytes: bytes) -> bytes:
    """Convert any downloaded image (WebP/JPEG/PNG) into clean RGB PNG just like welcome.py."""
    try:
        im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return raw_bytes


async def _fetch_png_bytes(photo_url: str) -> Optional[bytes]:
    if not photo_url:
        return None
    if os.path.isfile(photo_url):
        try:
            return await asyncio.to_thread(_to_clean_png, Path(photo_url).read_bytes())
        except OSError:
            return None

    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.md5(photo_url.encode("utf-8")).hexdigest()[:16]
    cache_file = _CACHE_DIR / f"start_rich_{digest}.png"
    if cache_file.exists() and cache_file.stat().st_size > 512:
        return cache_file.read_bytes()

    try:
        timeout = aiohttp.ClientTimeout(total=15, connect=8)
        async with _get_session().get(photo_url, timeout=timeout, allow_redirects=True) as resp:
            if resp.status == 200:
                raw = await resp.read()
                if raw and len(raw) > 512:
                    png_bytes = await asyncio.to_thread(_to_clean_png, raw)
                    cache_file.write_bytes(png_bytes)
                    return png_bytes
    except Exception as e:
        logger.debug(f"Start photo download failed for {photo_url}: {e}")
    return None


def _stop_pulse(chat_id: int, message_id: int) -> None:
    task = _PULSE_TASKS.pop((chat_id, message_id), None)
    if task and not task.done():
        task.cancel()


def _clear_state(chat_id: int, message_id: int) -> None:
    _stop_pulse(chat_id, message_id)
    _RICH_STATE.pop((chat_id, message_id), None)


async def _post_rich_multipart(
    endpoint: str,
    chat_id: int,
    full_html: str,
    png_bytes: Optional[bytes],
    message_id: Optional[int] = None,
) -> dict:
    token = _bot_token()
    url = f"https://api.telegram.org/bot{token}/{endpoint}"
    timeout = aiohttp.ClientTimeout(total=25, connect=10)

    if png_bytes:
        rich_payload = {
            "html": full_html,
            "media": [
                {
                    "id": "welcome_cover",
                    "media": {"type": "photo", "media": "attach://welcome_cover"},
                }
            ],
        }
        form = aiohttp.FormData()
        form.add_field("chat_id", str(chat_id))
        if message_id is not None:
            form.add_field("message_id", str(message_id))
        form.add_field("rich_message", json.dumps(rich_payload, ensure_ascii=False))
        form.add_field("welcome_cover", png_bytes, filename="welcome.png", content_type="image/png")
        async with _get_session().post(url, data=form, timeout=timeout) as resp:
            return await resp.json(content_type=None)

    payload = {"chat_id": chat_id, "rich_message": {"html": full_html}}
    if message_id is not None:
        payload["message_id"] = message_id
    async with _get_session().post(url, json=payload, timeout=timeout) as resp:
        return await resp.json(content_type=None)


async def _send_rich_card(chat_id: int, photo_url: str, body: str, rows: list[list[dict]]) -> Optional[dict]:
    token = _bot_token()
    clean_body = re.sub(r'<a\s+href=([^"\'>\s]+)>', r'<a href="\1">', body).replace("\n", "<br>")
    png_bytes = await _fetch_png_bytes(photo_url)

    if token:
        # Try sendRichMessage with exact welcome.py multipart format.
        # Auto-tests neutral button style variants ("secondary" -> "default" -> "primary")
        # and strips <blockquote> only if Telegram rejects it, before ever falling back.
        variants = [
            (clean_body, "secondary"),
            (clean_body, "default"),
            (clean_body, "primary"),
            (clean_body.replace("<blockquote>", "").replace("</blockquote>", ""), "primary"),
        ]
        for v_body, neutral_st in variants:
            btn_html = _build_buttons_html(rows, neutral_style=neutral_st)
            if png_bytes:
                full_html = f'<img src="tg://photo?id=welcome_cover"/><br>{v_body}<br><br>{btn_html}'
            else:
                full_html = f"{v_body}<br><br>{btn_html}"
            try:
                data = await _post_rich_multipart("sendRichMessage", chat_id, full_html, png_bytes)
                if data.get("ok"):
                    msg_id = data["result"]["message_id"]
                    if len(_RICH_STATE) > 300:
                        for k in list(_RICH_STATE.keys())[:100]:
                            _RICH_STATE.pop(k, None)
                    _RICH_STATE[(chat_id, msg_id)] = {
                        "body": body,
                        "rows": rows,
                        "png_bytes": png_bytes,
                        "neutral_st": neutral_st,
                        "strip_quote": "<blockquote>" not in v_body,
                        "is_rich": True,
                    }
                    return {"chat_id": chat_id, "message_id": msg_id}
                logger.warning(f"sendRichMessage ({neutral_st}) rejected: {data.get('description')}")
            except Exception as e:
                logger.warning(f"sendRichMessage error: {e}")
                break

        # Fallback: Bot API sendPhoto with colored inline_keyboard
        try:
            timeout = aiohttp.ClientTimeout(total=25, connect=10)
            kb_dict = _rows_to_botapi_kb(rows)
            if png_bytes:
                form = aiohttp.FormData()
                form.add_field("chat_id", str(chat_id))
                form.add_field("caption", body)
                form.add_field("parse_mode", "HTML")
                form.add_field("reply_markup", json.dumps(kb_dict, ensure_ascii=False))
                form.add_field("photo", png_bytes, filename="welcome.png", content_type="image/png")
                async with _get_session().post(
                    f"https://api.telegram.org/bot{token}/sendPhoto", data=form, timeout=timeout
                ) as resp:
                    data = await resp.json(content_type=None)
            else:
                async with _get_session().post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": chat_id, "text": body, "parse_mode": "HTML", "reply_markup": kb_dict},
                    timeout=timeout,
                ) as resp:
                    data = await resp.json(content_type=None)
            if data.get("ok"):
                msg_id = data["result"]["message_id"]
                _RICH_STATE[(chat_id, msg_id)] = {
                    "body": body,
                    "rows": rows,
                    "has_photo": bool(png_bytes),
                    "is_rich": False,
                }
                return {"chat_id": chat_id, "message_id": msg_id}
        except Exception as e:
            logger.warning(f"Bot API fallback send failed: {e}")

    # Final fallback: Pyrogram
    try:
        markup = _rows_to_pyrogram_markup(rows)
        sent = await utils.send_media(chat_id=chat_id, media=photo_url, caption=body, reply_markup=markup)
        if sent:
            _RICH_STATE[(chat_id, sent.id)] = {"body": body, "rows": rows, "has_photo": True, "is_rich": False}
            return {"chat_id": chat_id, "message_id": sent.id}
    except Exception:
        try:
            sent = await app.send_message(chat_id=chat_id, text=body, reply_markup=_rows_to_pyrogram_markup(rows))
            if sent:
                _RICH_STATE[(chat_id, sent.id)] = {"body": body, "rows": rows, "has_photo": False, "is_rich": False}
                return {"chat_id": chat_id, "message_id": sent.id}
        except Exception:
            pass
    return None

async def _edit_rich_card(
    chat_id: int,
    message_id: int,
    *,
    body: Optional[str] = None,
    rows: Optional[list[list[dict]]] = None,
) -> bool:
    state = _RICH_STATE.get((chat_id, message_id))
    token = _bot_token()

    if state and state.get("is_rich") and token:
        new_body = body if body is not None else state["body"]
        new_rows = rows if rows is not None else state["rows"]
        clean_body = re.sub(r'<a\s+href=([^"\'>\s]+)>', r'<a href="\1">', new_body).replace("\n", "<br>")
        if state.get("strip_quote"):
            clean_body = clean_body.replace("<blockquote>", "").replace("</blockquote>", "")
        btn_html = _build_buttons_html(new_rows, neutral_style=state.get("neutral_st", "primary"))
        png_bytes = state.get("png_bytes")
        full_html = (
            f'<img src="tg://photo?id=welcome_cover"/><br>{clean_body}<br><br>{btn_html}'
            if png_bytes
            else f"{clean_body}<br><br>{btn_html}"
        )
        try:
            data = await _post_rich_multipart(
                "editMessageRichMessage", chat_id, full_html, png_bytes, message_id=message_id
            )
            if data.get("ok"):
                state["body"] = new_body
                state["rows"] = new_rows
                return True
            desc = (data.get("description") or "").lower()
            if "message is not modified" in desc:
                return True
            if any(x in desc for x in ("message to edit not found", "message_id_invalid", "chat not found")):
                _clear_state(chat_id, message_id)
                return False
            logger.debug(f"editMessageRichMessage rejected: {data.get('description')}")
        except Exception as e:
            logger.debug(f"editMessageRichMessage error: {e}")
        return False

    try:
        markup = _rows_to_pyrogram_markup(rows) if rows is not None else None
        if body is None and markup is not None:
            await app.edit_message_reply_markup(chat_id=chat_id, message_id=message_id, reply_markup=markup)
            return True
        if state and state.get("has_photo"):
            await app.edit_message_caption(chat_id=chat_id, message_id=message_id, caption=body, reply_markup=markup)
        else:
            await app.edit_message_text(chat_id=chat_id, message_id=message_id, text=body, reply_markup=markup)
        return True
    except Exception:
        return False


def _start_pulse(chat_id: int, message_id: int, rows: list[list[dict]], pulses: int = 5, interval: float = 3.5) -> None:
    if not chat_id or not message_id or not rows:
        return
    _stop_pulse(chat_id, message_id)

    async def _runner():
        cur_rows = rows
        try:
            for _ in range(pulses):
                await asyncio.sleep(interval)
                cur_rows = _shift_rows(cur_rows, step=1)
                ok = await _edit_rich_card(chat_id, message_id, rows=cur_rows)
                if not ok:
                    break
        except asyncio.CancelledError:
            pass
        finally:
            _PULSE_TASKS.pop((chat_id, message_id), None)

    try:
        _PULSE_TASKS[(chat_id, message_id)] = asyncio.get_running_loop().create_task(_runner())
    except RuntimeError:
        pass


# ----------------------------------------------------------
# 🧩 UI LAYOUTS (EXACT VIDEO STYLE + AUTO COLOUR ROTATION) 🧩
# ----------------------------------------------------------
def _build_start_caption(user, private: bool) -> str:
    bot_title = html.escape(app.name or "MGBKINGS")
    if private and user:
        user_tag = user.mention if getattr(user, "mention", None) else html.escape(user.first_name or "User")
        return (
            f"<b>Welcome To <i>{bot_title}</i>!!</b>\n\n"
            f"<blockquote><b><i>MGBKINGS</i></b> • ᴍᴜsɪᴄ\n"
            f"⚡ ᴀ ɴᴇᴡ sᴏᴜɴᴅ ᴇxᴘᴇʀɪᴇɴᴄᴇ\n"
            f"ʙᴏʀɴ ᴛᴏ ᴘʟᴀʏ ᴍᴜsɪᴄ</blockquote>\n\n"
            f"<blockquote>🎧 <b>ʜᴇʏ, {user_tag}</b></blockquote>\n\n"
            f"<i>Enjoy Premium and unlimited Listening experience with <b>{bot_title}</b> ✦</i>"
        )
    return (
        f"<b>Welcome To <i>{bot_title}</i>!!</b>\n\n"
        f"<blockquote><b><i>MGBKINGS</i></b> • ᴍᴜsɪᴄ\n"
        f"⚡ 24/7 ᴏɴʟɪɴᴇ • ᴄʀʏsᴛᴀʟ ᴄʟᴇᴀʀ ᴀᴜᴅɪᴏ</blockquote>\n\n"
        f"✦ <i>Use <code>/play</code> followed by a song name or link to start streaming.</i>"
    )


def _build_start_rows() -> list[list[dict]]:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/mgb_not_free_coder"
    channel_url = getattr(config, "SUPPORT_CHANNEL", None) or "https://t.me/MGB_SUPPROT_GROUP"
    owner_url = (
        f"tg://openmessage?user_id={config.OWNER_ID}"
        if getattr(config, "OWNER_ID", None)
        else "https://t.me/MGB_NOT_FREE_1"
    )
    shift = next(_COLOR_SHIFT) % 3
    c_top = _STYLE_CYCLE[(0 + shift) % 3]    # Blue -> Green -> Red
    c_mid = _STYLE_CYCLE[(1 + shift) % 3]    # Green -> Red -> Blue
    c_pair = _STYLE_CYCLE[(2 + shift) % 3]   # Red -> Blue -> Green
    return [
        [_btn("Add Me in your Group", url=f"https://t.me/{app.username}?startgroup=true", style=c_top)],
        [_btn("Join Today", url=channel_url, style=c_mid)],
        [
            _btn("Updates", url=channel_url, style=c_pair),
            _btn("Support", url=support_url, style=c_pair),
        ],
        [
            _btn("Developer", url=owner_url, style=c_pair),
            _btn("Website", url="https://github.com/mgbnotfree-creator/MGBMusic", style=c_pair),
        ],
        [_btn("Help & Commands", callback_data="help", style=None)],
    ]


def _build_help_home_caption() -> str:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/mgb_not_free_coder"
    return (
        f'🔗 <b>ᴀsᴋ ʏᴏᴜʀ ᴅᴏᴜʙᴛs ᴀᴛ <a href="{support_url}">sᴜᴘᴘᴏʀᴛ ᴄʜᴀᴛ</a></b>\n'
        f"❖ <b>ʜᴇʟᴘ ᴅᴇᴛᴀɪʟs</b> ❖\n"
        f"<blockquote>ᴄʜᴏᴏsᴇ ᴛʜᴇ ᴄᴀᴛᴇɢᴏʀʏ ꜰᴏʀ ᴡʜɪᴄʜ ʏᴏᴜ ᴡᴀɴɴᴀ ɢᴇᴛ ʜᴇʟᴘ.\n"
        f"👑 ᴠɪᴘ-sᴛʏʟᴇ sᴜᴘᴘᴏʀᴛ. ᴘʀɪᴏʀɪᴛʏ ʜᴇʟᴘ, ᴀɴʏᴛɪᴍᴇ.\n"
        f"🌐 ʟᴀɴɢᴜᴀɢᴇs: ᴀᴠᴀɪʟᴀʙʟᴇ ɪɴ 22 ʟᴀɴɢᴜᴀɢᴇs. ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅs ᴄᴀɴ ʙᴇ ᴜsᴇᴅ ᴡɪᴛʜ: <code>/</code></blockquote>"
    )


def _build_help_rows(chat_id: int, *, back: bool = False, page: int = 0) -> list[list[dict]]:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/mgb_not_free_coder"
    channel_url = getattr(config, "SUPPORT_CHANNEL", None) or "https://t.me/MGB_SUPPROT_GROUP"
    shift = next(_COLOR_SHIFT) % 3

    if back:
        return [[
            _btn("Commands", callback_data="help_main", style=_STYLE_CYCLE[(1 + shift) % 3]),
            _btn("Close", callback_data=f"controls close {chat_id}", style=_STYLE_CYCLE[(2 + shift) % 3]),
        ]]

    page_size = 9
    total_pages = max(1, (len(_HELP_CATEGORIES) + page_size - 1) // page_size)
    page = page % total_pages
    chunk = _HELP_CATEGORIES[page * page_size : (page + 1) * page_size]

    rows = [[
        _btn("Support™", url=support_url, style=_STYLE_CYCLE[(0 + shift) % 3]),
        _btn("Updates™", url=channel_url, style=_STYLE_CYCLE[(1 + shift) % 3]),
    ]]

    grid = [
        _btn(label, callback_data=f"help_{key}", style=_STYLE_CYCLE[(idx + shift) % 3])
        for idx, (key, label) in enumerate(chunk)
    ]
    rows.extend([grid[i : i + 3] for i in range(0, len(grid), 3)])

    if page == 1:
        rows.append([
            _btn("🌐 Langs", callback_data="help_langs", style=_STYLE_CYCLE[(2 + shift) % 3]),
            _btn("Home", callback_data="start", style=_STYLE_CYCLE[(0 + shift) % 3]),
        ])

    prev_page = (page - 1) % total_pages
    next_page = (page + 1) % total_pages
    rows.append([
        _btn("< •", callback_data=f"help_page_{prev_page}", style=_STYLE_CYCLE[(0 + shift) % 3]),
        _btn("• >", callback_data=f"help_page_{next_page}", style=_STYLE_CYCLE[(1 + shift) % 3]),
    ])
    rows.append([
        _btn("Exit", callback_data=f"controls close {chat_id}", style=_STYLE_CYCLE[(2 + shift) % 3])
    ])
    return rows


# ----------------------------------------------------------
# ✨ DOUBLE ANIMATION HELPERS ✨
# ----------------------------------------------------------
async def _emoji_burst(chat_id: int, message_id: int, emoji: str):
    try:
        await app.send_reaction(chat_id=chat_id, message_id=message_id, emoji=emoji, big=True)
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
            msg = await message.reply_text(_LOAD_FRAMES[0], parse_mode=enums.ParseMode.HTML)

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

    await asyncio.gather(_two_reactions(), _loading_animation(message))


# ----------------------------------------------------------
# 🚀 CALLBACK HANDLERS (START & HELP) 🚀
# ----------------------------------------------------------
@app.on_callback_query(filters.regex(r"^start$") & ~app.bl_users, group=-1)
@lang.language()
async def rich_start_cb(_, query: types.CallbackQuery):
    await query.answer()
    chat_id = query.message.chat.id
    msg_id = query.message.id
    _stop_pulse(chat_id, msg_id)

    private = query.message.chat.type == enums.ChatType.PRIVATE
    body = _build_start_caption(query.from_user, private)
    rows = _build_start_rows()

    if await _edit_rich_card(chat_id, msg_id, body=body, rows=rows):
        _start_pulse(chat_id, msg_id, rows, pulses=5, interval=3.5)
        raise StopPropagation

    _clear_state(chat_id, msg_id)
    try:
        await query.message.delete()
    except Exception:
        pass

    sent = await _send_rich_card(chat_id, get_random_start_img(), body, rows)
    if sent and sent.get("message_id"):
        _start_pulse(chat_id, sent["message_id"], rows, pulses=5, interval=3.5)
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
    msg_id = query.message.id
    _stop_pulse(chat_id, msg_id)

    if category.startswith("page_"):
        try:
            page = int(category.split("_", 1)[1])
        except ValueError:
            page = 0
        body = _build_help_home_caption()
        rows = _build_help_rows(chat_id, back=False, page=page)
    elif category in ("main", "man") or data == "help":
        body = _build_help_home_caption()
        rows = _build_help_rows(chat_id, back=False, page=0)
    else:
        raw_text = (
            buttons.help_text(query.lang, category)
            or query.lang.get(f"help_{category}")
            or "Help content not found."
        )
        body = (
            f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b>\n"
            f"/{category}</blockquote>\n\n"
            f"{raw_text}"
        )
        rows = _build_help_rows(chat_id, back=True)

    if await _edit_rich_card(chat_id, msg_id, body=body, rows=rows):
        _start_pulse(chat_id, msg_id, rows, pulses=5, interval=3.5)
        raise StopPropagation

    _clear_state(chat_id, msg_id)
    try:
        await query.message.delete()
    except Exception:
        pass

    sent = await _send_rich_card(chat_id, get_random_start_img(), body, rows)
    if sent and sent.get("message_id"):
        _start_pulse(chat_id, sent["message_id"], rows, pulses=5, interval=3.5)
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

    body = _build_help_home_caption()
    rows = _build_help_rows(m.chat.id, back=False, page=0)
    sent = await _send_rich_card(m.chat.id, get_random_start_img(), body, rows)

    if sent and sent.get("message_id"):
        _start_pulse(m.chat.id, sent["message_id"], rows, pulses=5, interval=3.5)
        try:
            await app.send_reaction(m.chat.id, sent["message_id"], "👏", big=True)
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

    body = _build_start_caption(message.from_user, private)
    rows = _build_start_rows()
    sent = await _send_rich_card(message.chat.id, get_random_start_img(), body, rows)

    if sent and sent.get("message_id"):
        _start_pulse(message.chat.id, sent["message_id"], rows, pulses=5, interval=3.5)
        if private:
            try:
                selected_emoji = random.choice(["🍓", "❤️‍🔥", "⚡", "🔥", "🥰", "🎉", "💖"])
                await asyncio.sleep(0.4)
                await app.send_reaction(message.chat.id, sent["message_id"], selected_emoji, big=True)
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
        message.lang["start_settings"].format(message.chat.title),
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
        
