# ==========================================================
# Copyright (c) 2026 MGB NOT FREE CODER
# All Rights Reserved.
#
# Project      : MGB API Telegram Music Bot
# Powered By   : ❖ MGB NOT FREE (@MGB_NOT_FREE_1) ❖
# Type         : API Based Telegram Music Bot
#
# Bot          : @Yasmeen_api_bot
# Channel      : https://t.me/MGB_SUPPROT_GROUP
# Group        : https://t.me/mgb_not_free_coder
# GitHub       : https://github.com/mgbnotfree-creator/MGBKINGS
#
# Unauthorized copying, modification, or redistribution
# of this source code without permission is prohibited.
# ==========================================================


import asyncio
import html
import json
import os
import re
import threading as _threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import aiohttp
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
from pyrogram import enums, filters
from pyrogram.enums import ButtonStyle
from pyrogram.errors import TopicClosed
from pyrogram.types import (
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from MGBKINGS import app, config, db, logger
from MGBKINGS.helpers._inline import STYLE_NAMES, next_color

from ._textimg import draw_text

# ─────────────────────────── PATHS ───────────────────────────
_BASE = Path(__file__).resolve().parent.parent / "MGB_assets"
CARD_PATH = str(_BASE / "welcome_card.png")
FALLBACK_PIC = str(_BASE / "upic.png")

# ─────────────────────────── TEXT ────────────────────────────
BTN_VIEW = "ᴠɪєᴡ ϻєϻʙєʀ"
BTN_ADD = "ᴧᴅᴅ ϻє ᴛσ ʏσυʀ ɢʀσυᴘ"

CAPTION_TXT = """✨❄───✧ <b>ᴡᴇʟᴄᴏᴍᴇ</b> ✧───❄✨
🥀 <b>{chat_title}</b> 🥀

╔═══════════════════╗
║ 👤 <b>Nᴀᴍᴇ</b> : {mention}
║ 🆔 <b>Iᴅ</b> : <code>{uid}</code>
║ 🔗 <b>Usᴇʀɴᴀᴍᴇ</b> : @{uname}
║ 🌐 <b>Tᴏᴛᴀʟ Mᴇᴍʙᴇʀs</b> : {count}
╚═══════════════════╝

❄✦─────❅💖💖✦─────✦❄"""

# ─────────────────────── ANTI-SPAM SETTINGS ───────────────────────
JOIN_THRESHOLD = 20   # joins inside TIME_WINDOW => treated as a raid
TIME_WINDOW = 10      # seconds
COOL_MINUTES = 5      # base cooldown
WELCOME_LIMIT = 5     # keep only the last N welcome messages per chat

last_messages: dict[int, list] = {}


# ═══════════════════════════════════════════════════════════
#  DATABASE  (uses the bot's existing MongoDB connection)
# ═══════════════════════════════════════════════════════════
def _col():
    return db.db.welcome


async def is_on(chat_id: int) -> bool:
    doc = await _col().find_one({"_id": chat_id}, {"state": 1})
    return (doc or {}).get("state", "on") == "on"


async def set_state(chat_id: int, flag: str) -> None:
    if flag not in ("on", "off"):
        raise ValueError("flag must be 'on' or 'off'")
    update = {"$set": {"state": flag}}
    if flag == "on":
        update["$unset"] = {"cool_until": ""}
    await _col().update_one({"_id": chat_id}, update, upsert=True)


async def bump(chat_id: int, time_window: int = 8) -> int:
    now = datetime.now(timezone.utc)
    doc = await _col().find_one({"_id": chat_id}, {"last_ts": 1, "join_cnt": 1})
    last_ts: Optional[datetime] = doc.get("last_ts") if doc else None

    if last_ts and last_ts.tzinfo is None:
        last_ts = last_ts.replace(tzinfo=timezone.utc)

    if last_ts and (now - last_ts).total_seconds() <= time_window:
        cnt = int(doc.get("join_cnt") or 0) + 1
    else:
        cnt = 1

    await _col().update_one(
        {"_id": chat_id},
        {"$set": {"last_ts": now, "join_cnt": cnt}},
        upsert=True,
    )
    return cnt


async def cool(chat_id: int, cool_minutes: int = 10) -> None:
    now = datetime.now(timezone.utc)
    await _col().update_one(
        {"_id": chat_id},
        {"$set": {"state": "off", "cool_until": now + timedelta(minutes=cool_minutes)}},
        upsert=True,
    )


async def auto_on(chat_id: int) -> bool:
    """Re-enable welcome after an anti-raid cooldown has expired."""
    now = datetime.now(timezone.utc)
    doc = await _col().find_one({"_id": chat_id}, {"cool_until": 1})
    cool_until: Optional[datetime] = (doc or {}).get("cool_until")

    if cool_until and cool_until.tzinfo is None:
        cool_until = cool_until.replace(tzinfo=timezone.utc)

    if cool_until and now >= cool_until:
        await _col().update_one(
            {"_id": chat_id},
            {"$set": {"state": "on"}, "$unset": {"cool_until": ""}},
            upsert=True,
        )
        return True
    return False


# ═══════════════════════════════════════════════════════════
#  HTML COLORED BUTTONS (sendRichMessage + <tg-button>)
# ═══════════════════════════════════════════════════════════
_http: Optional[aiohttp.ClientSession] = None


def _get_session() -> aiohttp.ClientSession:
    """One shared session for Bot API calls (keeps the connection warm)."""
    global _http
    if _http is None or _http.closed:
        _http = aiohttp.ClientSession()
    return _http


def styled_button(text: str, url: str, style: str | None = None) -> dict:
    if not style:
        st = next_color()
        style = "danger" if st == ButtonStyle.DANGER else ("success" if st == ButtonStyle.SUCCESS else "primary")
    return {"text": text, "url": url, "style": style}


def _to_markup(buttons: list[list[dict]]) -> InlineKeyboardMarkup:
    _style_map = {
        "primary": ButtonStyle.PRIMARY,
        "success": ButtonStyle.SUCCESS,
        "danger": ButtonStyle.DANGER,
    }
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    b["text"],
                    url=b["url"],
                    style=_style_map.get(b.get("style"), ButtonStyle.PRIMARY),
                )
                for b in row
            ]
            for row in buttons
        ]
    )


def _build_buttons_html(buttons: list[list[dict]]) -> str:
    """Convert button rows into Rich HTML <tg-button-row> and <tg-button> tags."""
    rows_html = []
    for row in buttons:
        btns_html = []
        for b in row:
            style = b.get("style") or "primary"
            text = html.escape(str(b.get("text", "")))
            if "url" in b:
                url = html.escape(str(b["url"]), quote=True)
                btns_html.append(f'<tg-button type="url" style="{style}" url="{url}">{text}</tg-button>')
            elif "callback_data" in b:
                data = html.escape(str(b["callback_data"]), quote=True)
                btns_html.append(f'<tg-button type="callback" style="{style}" data="{data}">{text}</tg-button>')
        if btns_html:
            rows_html.append(f'<tg-button-row align="center">{"".join(btns_html)}</tg-button-row>')
    return "".join(rows_html)


async def _send_media_colored(chat_id: int, path: str, caption: str, buttons: list[list[dict]]):
    """Send a local photo with Rich HTML Colored Buttons (<tg-button>) via sendRichMessage.

    Falls back to standard Bot API sendPhoto if sendRichMessage is unsupported.
    Returns {"chat_id", "message_id"} on success, None on failure.
    """
    if not config.BOT_TOKEN:
        return None

    session = _get_session()
    timeout = aiohttp.ClientTimeout(total=35, connect=10)
    btn_html = _build_buttons_html(buttons)
    clean_caption = re.sub(r'<a\s+href=([^"\'>\s]+)>', r'<a href="\1">', caption)
    full_html = f'<img src="tg://photo?id=welcome_cover"/><br>{clean_caption.replace(chr(10), "<br>")}<br><br>{btn_html}'

    # 1. Primary Method: sendRichMessage with multipart upload (attach://welcome_cover)
    rich_url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendRichMessage"
    try:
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
        form.add_field("rich_message", json.dumps(rich_payload, ensure_ascii=False))
        with open(path, "rb") as f:
            form.add_field("welcome_cover", f.read(), filename="welcome.png", content_type="image/png")

        async with session.post(rich_url, data=form, timeout=timeout) as resp:
            data = await resp.json(content_type=None)
        if data.get("ok"):
            res = data["result"]
            return {"chat_id": res["chat"]["id"], "message_id": res["message_id"]}
    except Exception as e:
        logger.debug(f"Welcome direct sendRichMessage multipart failed: {e}")

    # 2. Fallback Method: sendPhoto with styled inline_keyboard JSON
    photo_url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendPhoto"
    try:
        form = aiohttp.FormData()
        form.add_field("chat_id", str(chat_id))
        form.add_field("caption", caption)
        form.add_field("parse_mode", "HTML")
        form.add_field("reply_markup", json.dumps({"inline_keyboard": buttons}))
        with open(path, "rb") as f:
            form.add_field("photo", f.read(), filename="welcome.png", content_type="image/png")

        async with session.post(photo_url, data=form, timeout=timeout) as resp:
            data = await resp.json(content_type=None)
        if data.get("ok"):
            res = data["result"]
            return {"chat_id": res["chat"]["id"], "message_id": res["message_id"]}
        logger.warning(f"Welcome colored send failed: {data.get('description')}")
    except Exception as e:
        logger.warning(f"Welcome colored send error: {e}")
    return None


# ═══════════════════════════════════════════════════════════
#  IMAGE & AUTO-SCALED CARD RENDERING (ROYAL BLUE & GOLD)
# ═══════════════════════════════════════════════════════════
def _cooldown_minutes(burst: int, threshold: int = JOIN_THRESHOLD, base: int = COOL_MINUTES) -> int:
    if burst < threshold:
        return 0
    extra = max(0, burst - threshold)
    return min(60, base + extra * 2)


def _circle(im: Image.Image, d: int) -> Image.Image:
    """Square-crop (no stretching) and cut to a smooth circle of diameter d."""
    im = ImageOps.fit(im.convert("RGB"), (d, d), Image.LANCZOS).convert("RGBA")
    k = 4
    mask = Image.new("L", (d * k, d * k), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, d * k - 1, d * k - 1), fill=255)
    im.putalpha(mask.resize((d, d), Image.LANCZOS))
    return im


FONT_NAME, FONT_ROW = "Poppins-Bold.ttf", "Poppins-Medium.ttf"
TEXT_WHITE = (255, 255, 255, 255)
NAME_GRAD = ((255, 250, 220), (255, 215, 95), (255, 250, 220))  # classic bold gold-white


def _load_ttf(font_name: str, size: int):
    candidates = [
        _BASE / "fonts" / font_name,
        _BASE / font_name,
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for p in candidates:
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except Exception:
                pass
    return ImageFont.load_default()


def _cap_offset(size: int, font: str) -> int:
    probe = Image.new("RGBA", (size * 3, size * 3), (0, 0, 0, 0))
    try:
        draw_text(probe, (0, 0), "H", size, fill=(255, 255, 255, 255), primary=font)
    except Exception:
        pass
    bbox = probe.getbbox()
    return bbox[1] if bbox else 0


def _put_text(img, x, cap_top, text, size, maxw, font, fill=None, gradient=None, center=False):
    str_text = str(text)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    off = _cap_offset(size, font)
    draw_x = 0 if center else x
    try:
        draw_text(
            layer,
            (draw_x, cap_top - off),
            str_text,
            size,
            fill=(255, 255, 255, 255),
            max_width=maxw,
            min_size=20,
            primary=font,
        )
    except Exception:
        pass

    if not layer.getbbox():
        d = ImageDraw.Draw(layer)
        ttf = _load_ttf(font, size)
        d.text((draw_x, cap_top), str_text, font=ttf, fill=(255, 255, 255, 255))

    bbox = layer.getbbox()
    if not bbox:
        return

    if center:
        tw = bbox[2] - bbox[0]
        shift_x = int(x - tw / 2 - bbox[0])
        shifted = Image.new("RGBA", img.size, (0, 0, 0, 0))
        shifted.paste(layer, (shift_x, 0))
        layer = shifted
        bbox = layer.getbbox()
        if not bbox:
            return

    if gradient:
        w = max(1, bbox[2] - bbox[0])
        strip = Image.new("RGB", (w, 1))
        for i in range(w):
            u = i / max(1, w - 1) * (len(gradient) - 1)
            k = min(int(u), len(gradient) - 2)
            c = [round(gradient[k][j] + (gradient[k + 1][j] - gradient[k][j]) * (u - k)) for j in range(3)]
            strip.putpixel((i, 0), tuple(c))
        tint = Image.new("RGB", img.size, (255, 255, 255))
        tint.paste(strip.resize((w, img.height)), (bbox[0], 0))
    else:
        tint = Image.new("RGB", img.size, fill[:3])

    rgb = ImageChops.multiply(layer.convert("RGB"), tint)
    layer = Image.merge("RGBA", (*rgb.split(), layer.getchannel("A")))
    img.alpha_composite(layer)


def _badge_mask(size: tuple) -> Image.Image:
    W, H = size
    k = 4
    # Restores only the bottom "JOINED" badge cleanly on top of avatar bottom
    x0, y0, x1, y1 = int(W * 0.172), int(H * 0.768), int(W * 0.355), int(H * 0.875)
    rad = int(H * 0.052)
    m = Image.new("L", (W * k, H * k), 0)
    ImageDraw.Draw(m).rounded_rectangle((x0 * k, y0 * k, x1 * k, y1 * k), radius=rad * k, fill=255)
    return m.resize(size, Image.LANCZOS)


def build_pic(av: str, fn: str, uid: int, un: str) -> str:
    """Welcome card PNG: 100% aligned for the Royal Blue & Gold 16:9 template."""
    card = Image.open(CARD_PATH).convert("RGBA")
    base = card.copy()
    W, H = card.size

    # 1. Profile photo (Avatar) — dead-center & full size inside the golden ring
    cx, cy = int(W * 0.264), int(H * 0.495)
    av_r = int(H * 0.282)
    d = av_r * 2
    src_av = av if (av and os.path.isfile(av)) else FALLBACK_PIC
    card.alpha_composite(_circle(Image.open(src_av), d), (cx - av_r, cy - av_r))

    # Restore "JOINED" badge cleanly on top of avatar bottom
    card.paste(base, (0, 0), _badge_mask(card.size))

    # 2. Bold Name — horizontally centered inside right panel, cleanly below "Welcome!"
    name_center_x = int(W * 0.739)
    name_y = int(H * 0.435)
    name_size = max(32, int(H * 0.064))
    name_maxw = int(W * 0.34)
    _put_text(
        card,
        name_center_x,
        name_y,
        fn,
        name_size,
        name_maxw,
        FONT_NAME,
        gradient=NAME_GRAD,
        center=True,
    )

    # 3. ID & Username — cleanly after "ID |" and "@ |" vertically centered in both pills
    pill_x = int(W * 0.665)
    id_y = int(H * 0.565)
    user_y = int(H * 0.672)
    row_size = max(22, int(H * 0.044))
    row_maxw = int(W * 0.215)

    _put_text(card, pill_x, id_y, str(uid), row_size, row_maxw, FONT_ROW, fill=TEXT_WHITE)
    _put_text(card, pill_x, user_y, un, row_size, row_maxw, FONT_ROW, fill=TEXT_WHITE)

    os.makedirs("downloads", exist_ok=True)
    path = f"downloads/welcome_{uid}.png"
    card.convert("RGB").save(path)
    return path


# ═══════════════════════════════════════════════════════════
#  /welcome on | off   (group admins & sudoers)
# ═══════════════════════════════════════════════════════════
@app.on_message(filters.command(["welcome"]) & filters.group & ~app.bl_users)
async def welcome_toggle(_, m: Message):
    if not m.from_user:
        return

    admins = await db.get_admins(m.chat.id)
    if m.from_user.id not in app.sudoers and m.from_user.id not in admins:
        return await m.reply_text("<blockquote>❌  σηʟʏ ᴧᴅϻɪηs ᴄᴧη υsє ᴛʜɪs ᴄσϻϻᴧηᴅ.</blockquote>")

    state = "єηᴧʙʟєᴅ" if await is_on(m.chat.id) else "ᴅɪsᴧʙʟєᴅ"
    if len(m.command) < 2 or m.command[1].lower() not in ("on", "off", "enable", "disable"):
        return await m.reply_text(
            f"<blockquote>👋  ᴡєʟᴄσϻє ϻєssᴧɢєs: <b>{state}</b></blockquote>\n\n"
            "<blockquote><b>υsᴧɢє:</b>\n"
            "▸  <code>/welcome on</code>\n"
            "▸  <code>/welcome off</code></blockquote>"
        )

    flag = "on" if m.command[1].lower() in ("on", "enable") else "off"
    await set_state(m.chat.id, flag)
    await m.reply_text(
        "<blockquote>✅  ᴡєʟᴄσϻє ϻєssᴧɢєs єηᴧʙʟєᴅ.</blockquote>"
        if flag == "on"
        else "<blockquote>✅  ᴡєʟᴄσϻє ϻєssᴧɢєs ᴅɪsᴧʙʟєєᴅ.</blockquote>"
    )


# ═══════════════════════════════════════════════════════════
#  WELCOME HANDLER
# ═══════════════════════════════════════════════════════════
@app.on_chat_member_updated(filters.group, group=-3)
async def welcome(client, update: ChatMemberUpdated):
    old = update.old_chat_member
    new = update.new_chat_member
    cid = update.chat.id

    if not (new and new.status == enums.ChatMemberStatus.MEMBER):
        return
    if new.user.id == client.me.id:
        return

    valid_old = (enums.ChatMemberStatus.LEFT, enums.ChatMemberStatus.BANNED)
    if old and old.status not in valid_old:
        return

    if not await is_on(cid):
        if await auto_on(cid):
            try:
                await client.send_message(cid, "**ᴡєʟᴄσϻє ϻєssᴧɢєs ʀє-єηᴧʙʟєᴅ.**")
            except TopicClosed:
                return
            except Exception:
                pass
        else:
            return

    burst = await bump(cid, TIME_WINDOW)
    if burst >= JOIN_THRESHOLD:
        minutes = _cooldown_minutes(burst, JOIN_THRESHOLD, COOL_MINUTES)
        await cool(cid, minutes)
        try:
            return await client.send_message(
                cid,
                f"**ϻᴧssɪᴠє ᴊσɪη ᴅєᴛєᴄᴛєᴅ (x{burst}). ᴡєʟᴄσϻє ϻєssᴧɢєs ᴅɪsᴧʙʟєᴅ ғσʀ {minutes} ϻɪηυᴛєs.**",
            )
        except Exception:
            return

    task = asyncio.create_task(_send_welcome(client, update, new.user))
    _bg_tasks.add(task)
    task.add_done_callback(_bg_tasks.discard)


_bg_tasks: set = set()
_card_sem: Optional[asyncio.Semaphore] = None


def _get_card_sem() -> asyncio.Semaphore:
    global _card_sem
    if _card_sem is None:
        _card_sem = asyncio.Semaphore(3)
    return _card_sem


async def _send_welcome(client, update: ChatMemberUpdated, user) -> None:
    cid = update.chat.id
    avatar = img = None
    os.makedirs("downloads", exist_ok=True)
    pp_path = f"downloads/pp_{user.id}.png"
    try:
        async def _get_avatar():
            photo_obj = getattr(user, "photo", None)
            if not photo_obj:
                try:
                    full_user = await asyncio.wait_for(client.get_chat(user.id), timeout=5)
                    photo_obj = getattr(full_user, "photo", None)
                except Exception:
                    photo_obj = None
            if not photo_obj:
                return FALLBACK_PIC
            file_id = getattr(photo_obj, "big_file_id", None) or getattr(photo_obj, "small_file_id", None)
            if not file_id:
                return FALLBACK_PIC
            try:
                got = await asyncio.wait_for(
                    client.download_media(file_id, file_name=pp_path), timeout=10
                )
                if got and os.path.isfile(got):
                    return got
                if os.path.isfile(pp_path):
                    return pp_path
                return FALLBACK_PIC
            except Exception:
                return FALLBACK_PIC

        async def _count():
            try:
                return await client.get_chat_members_count(cid)
            except Exception:
                return "?"

        avatar, members = await asyncio.gather(_get_avatar(), _count())

        name = user.first_name or "υsєʀ"
        uname_txt = f"@{user.username}" if user.username else "No Username"
        async with _get_card_sem():
            img = await asyncio.to_thread(build_pic, avatar, name, user.id, uname_txt)

        caption = CAPTION_TXT.format(
            chat_title=html.escape(str(update.chat.title)),
            mention=user.mention,
            uid=user.id,
            uname=html.escape(user.username or "No Username"),
            count=members,
        )

        # 🔥 Auto-Rotating Rich HTML Colour Styles ("primary", "success", "danger")
        buttons = [
            [styled_button(BTN_VIEW, f"tg://openmessage?user_id={user.id}")],
            [styled_button(BTN_ADD, f"https://t.me/{app.username}?startgroup=true")],
        ]

        try:
            sent = await _send_media_colored(cid, img, caption, buttons)
            if not sent:
                sent = await client.send_photo(cid, img, caption=caption, reply_markup=_to_markup(buttons))
        except TopicClosed:
            return

        last_messages.setdefault(cid, []).append(sent)
        if len(last_messages[cid]) > WELCOME_LIMIT:
            old_msg = last_messages[cid].pop(0)
            try:
                if isinstance(old_msg, dict):
                    await client.delete_messages(old_msg["chat_id"], old_msg["message_id"])
                elif old_msg:
                    await old_msg.delete()
            except Exception:
                pass

    except TopicClosed:
        return
    except Exception as e:
        logger.warning(f"Welcome card failed in {cid}: {e}")
        try:
            await client.send_message(cid, f"🎉  ᴡєʟᴄσϻє, {user.mention}!")
        except Exception:
            return
    finally:
        for f in (avatar, img, pp_path):
            if f and os.path.exists(f) and str(_BASE) not in os.path.abspath(f):
                try:
                    os.remove(f)
                except Exception:
                    pass


# ─────────────── warm-up: load fonts once at startup ───────────────
def _warm_fonts() -> None:
    try:
        probe = Image.new("RGBA", (500, 200), (0, 0, 0, 0))
        draw_text(
            probe,
            (0, 0),
            "Aa Zz 123 हिन्दी العربية 中文 한국어 😎 ʟɪᴋᴇ ᴛʜɪs",
            40,
            fill=(255, 255, 255, 255),
            max_width=480,
            min_size=24,
            primary=FONT_NAME,
        )
        _cap_offset(60, FONT_NAME)
        _cap_offset(40, FONT_ROW)
        Image.open(CARD_PATH).load()
    except Exception as e:
        logger.debug(f"Welcome font warm-up skipped: {e}")


_threading.Thread(target=_warm_fonts, daemon=True).start()
