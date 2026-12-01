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
import itertools
import os
import threading as _threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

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
from MGBKINGS.helpers._inline import (
    STYLE_NAMES,
    bot_username,
    center_quote_box,
    pulse_colors,
    send_rich_html_card,
    stop_color_pulse,
)
from MGBKINGS.helpers._voice import play_vc_member_welcome

from ._textimg import draw_text

# ─────────────────────────── PATHS ───────────────────────────
_BASE = Path(__file__).resolve().parent.parent / "MGB_assets"
CARD_PATH = str(_BASE / "welcome_card.png")
FALLBACK_PIC = str(_BASE / "upic.png")

# ─────────────────────────── TEXT ────────────────────────────
BTN_VIEW = "View Member"
BTN_ADD = "Add Me to Your Group"
BTN_SUPPORT = "Support"
BTN_UPDATES = "Updates"

# ─────────────────────── ANTI-SPAM SETTINGS ───────────────────────
JOIN_THRESHOLD = 20   # joins inside TIME_WINDOW => treated as a raid
TIME_WINDOW = 10      # seconds
COOL_MINUTES = 5      # base cooldown
WELCOME_LIMIT = 5     # keep only the last N welcome messages per chat

last_messages: dict[int, list] = {}
_WELCOME_SHIFT = itertools.count(0)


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
#  HTML COLORED BUTTONS + CENTERED WELCOME LAYOUT
# ═══════════════════════════════════════════════════════════
def _to_markup(rows: list[list[dict]]) -> InlineKeyboardMarkup:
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
            for row in rows
        ]
    )


def _build_welcome_html(chat_title: str, user, members_count) -> str:
    safe_title = html.escape(str(chat_title or "Group"))
    raw_name = (user.first_name or "User").strip()
    safe_name = html.escape(raw_name)
    username = getattr(user, "username", None)
    user_display = (
        f'<a href="https://t.me/{html.escape(username, quote=True)}"><i>{safe_name}</i></a>'
        if username
        else f"<i>{safe_name}</i>"
    )
    uname_display = f"@{html.escape(username)}" if username else "No Username"

    middle_box = center_quote_box(
        f"❝ 🎉 WELCOME, {raw_name} ❞",
        f"❝ 🎉 <b>ᴡᴇʟᴄᴏᴍᴇ, {user_display}</b> ❞",
    )
    return (
        f"<b>✨ Welcome To <i>{safe_title}</i> !!</b>"
        f"{middle_box}"
        f"<blockquote>👤 <b>Nᴀᴍᴇ:</b> {user_display}<br>"
        f"🆔 <b>Iᴅ:</b> <code>{user.id}</code><br>"
        f"🔗 <b>Usᴇʀɴᴀᴍᴇ:</b> {uname_display}<br>"
        f"🌐 <b>Tᴏᴛᴀʟ Mᴇᴍʙᴇʀs:</b> <code>{members_count}</code></blockquote>"
    )


def _build_welcome_rows(user, shift: int) -> list[list[dict]]:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"
    channel_url = getattr(config, "SUPPORT_CHANNEL", None) or "https://t.me/MGB_SUPPROT_GROUP"
    uname = bot_username()
    user_url = (
        f"https://t.me/{user.username}"
        if getattr(user, "username", None)
        else f"tg://openmessage?user_id={user.id}"
    )

    c0 = STYLE_NAMES[(0 + shift) % 3]
    c1 = STYLE_NAMES[(1 + shift) % 3]
    c2 = STYLE_NAMES[(2 + shift) % 3]

    return [
        [{"text": BTN_VIEW, "url": user_url, "style": c0}],
        [{"text": BTN_ADD, "url": f"https://t.me/{uname}?startgroup=true", "style": c1}],
        [
            {"text": BTN_UPDATES, "url": channel_url, "style": c2},
            {"text": BTN_SUPPORT, "url": support_url, "style": c2},
        ],
    ]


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
NAME_GRAD = ((255, 250, 220), (255, 215, 95), (255, 250, 220))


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

    cx, cy = int(W * 0.264), int(H * 0.495)
    av_r = int(H * 0.282)
    d = av_r * 2
    src_av = av if (av and os.path.isfile(av)) else FALLBACK_PIC
    card.alpha_composite(_circle(Image.open(src_av), d), (cx - av_r, cy - av_r))

    card.paste(base, (0, 0), _badge_mask(card.size))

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
        else "<blockquote>✅  ᴡєʟᴄσϻє ϻєssᴧɢєs ᴅɪsᴧʙʟєᴅ.</blockquote>"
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

        body_html = _build_welcome_html(update.chat.title, user, members)
        rows = _build_welcome_rows(user, next(_WELCOME_SHIFT))

        try:
            sent = await send_rich_html_card(
                cid,
                img,
                body_html,
                rows,
                cover_id="welcome_cover",
                is_local_file=True,
                pulses=12,
                interval=5.5,
            )
            if sent and isinstance(sent, dict) and sent.get("message_id"):
                sent_ref = {"chat_id": cid, "message_id": sent["message_id"]}
            else:
                markup = _to_markup(rows)
                msg_obj = await client.send_photo(
                    cid,
                    img,
                    caption=body_html.replace("<br>", "\n").replace('<blockquote align="center">', "<blockquote>"),
                    reply_markup=markup,
                )
                sent_ref = msg_obj
                if msg_obj:
                    pulse_colors(cid, msg_obj.id, markup, pulses=12, interval=3.5)
        except TopicClosed:
            return

        asyncio.create_task(play_vc_member_welcome(cid))

        last_messages.setdefault(cid, []).append(sent_ref)
        if len(last_messages[cid]) > WELCOME_LIMIT:
            old_msg = last_messages[cid].pop(0)
            try:
                if isinstance(old_msg, dict):
                    stop_color_pulse(old_msg["chat_id"], old_msg["message_id"])
                    await client.delete_messages(old_msg["chat_id"], old_msg["message_id"])
                elif old_msg:
                    stop_color_pulse(cid, old_msg.id)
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
