# ==========================================================
# Copyright (C) 2026 MGB NOT FREE CODER (@MGB_NOT_FREE)
# Project : MGBKINGS
# Group   : https://t.me/mgb_not_free_coder
# Channel : https://t.me/MGB_SUPPROT_GROUP
# GitHub  : https://github.com/mgbnotfree-creator/MGBMusic
# All rights reserved.
# ==========================================================
import html
import itertools
import platform
import random
import sys

import psutil
from pyrogram import __version__, filters, types
from pytgcalls import __version__ as pytgver

from MGBKINGS import app, config, db, lang, userbot
from MGBKINGS.helpers import buttons, utils
from MGBKINGS.helpers._inline import (
    STYLE_NAMES,
    bot_username,
    center_quote_box,
    pulse_colors,
    send_rich_html_card,
)
from MGBKINGS.plugins import all_modules

_STATS_SHIFT = itertools.count(0)


def _get_stats_img() -> str:
    raw = getattr(config, "PING_IMG", None) or getattr(config, "START_IMG", None)
    if not raw:
        return "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"
    imgs = str(raw).split()
    return random.choice(imgs) if imgs else "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"


def _build_stats_rows(shift: int) -> list[list[dict]]:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"
    channel_url = getattr(config, "SUPPORT_CHANNEL", None) or "https://t.me/MGB_SUPPROT_GROUP"
    uname = bot_username()

    c0 = STYLE_NAMES[(0 + shift) % 3]
    c1 = STYLE_NAMES[(1 + shift) % 3]
    c2 = STYLE_NAMES[(2 + shift) % 3]

    return [
        [
            {"text": "Updates", "url": channel_url, "style": c0},
            {"text": "Support", "url": support_url, "style": c1},
        ],
        [{"text": "Help & Commands", "url": f"https://t.me/{uname}?start=help", "style": c2}],
    ]


@app.on_message(filters.command(["stats"]) & ~app.bl_users)
@lang.language()
async def _stats(_, m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass

    if not m.from_user or m.from_user.id not in app.sudoers:
        return

    fetching = await m.reply_text("⏳ <i>Fetching live system stats...</i>")

    cpu_percent = psutil.cpu_percent(interval=0.4)
    cpu_count = psutil.cpu_count()

    mem = psutil.virtual_memory()
    used_mem = round(mem.used / (1024 ** 3), 2)
    total_mem = round(mem.total / (1024 ** 3), 2)

    disk = psutil.disk_usage("/")
    used_disk = round(disk.used / (1024 ** 3), 2)
    total_disk = round(disk.total / (1024 ** 3), 2)

    total_chats = len(await db.get_chats())
    total_users = len(await db.get_users())
    bot_title = html.escape(app.name or "MGBKINGS")

    header_box = center_quote_box(
        f"📊 {bot_title} SYSTEM STATS",
        f"📊 <b>{bot_title} SYSTEM STATS</b>",
    )

    body_html = (
        f"<b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」 • STATS</b>"
        f"{header_box}"
        f"<blockquote><b>Bot Overview</b><br>"
        f"🤖 <b>Assistants:</b> <code>{len(userbot.clients)}</code><br>"
        f"🚪 <b>Auto Leave:</b> <code>{config.AUTO_LEAVE}</code><br>"
        f"🚫 <b>Blocked Chats / Users:</b> <code>{len(db.blacklisted)} / {len(app.bl_users)}</code><br>"
        f"👑 <b>Sudoers:</b> <code>{len(app.sudoers)}</code><br>"
        f"👥 <b>Chats / Users:</b> <code>{total_chats} / {total_users}</code></blockquote>"
        f"<blockquote><b>Server & Engine</b><br>"
        f"📦 <b>Modules:</b> <code>{len(all_modules)}</code><br>"
        f"🖥 <b>OS:</b> <code>{platform.system()}</code><br>"
        f"💾 <b>RAM:</b> <code>{used_mem}GB / {total_mem}GB</code><br>"
        f"⚙️ <b>CPU:</b> <code>{cpu_percent}% ({cpu_count} cores)</code><br>"
        f"💽 <b>Disk:</b> <code>{used_disk}GB / {total_disk}GB</code><br>"
        f"🐍 <b>Python:</b> <code>{sys.version.split()[0]}</code> | <b>Pyro:</b> <code>{__version__}</code> | <b>PyTg:</b> <code>{pytgver}</code></blockquote>"
    )

    rows = _build_stats_rows(next(_STATS_SHIFT))
    pic = _get_stats_img()

    try:
        await fetching.delete()
    except Exception:
        pass

    sent = await send_rich_html_card(
        m.chat.id,
        pic,
        body_html,
        rows,
        cover_id="stats_cover",
        pulses=12,
        interval=5.5,
    )
    if not sent:
        markup = buttons.action_markup(m.chat.id)
        try:
            fallback_msg = await utils.send_media(
                chat_id=m.chat.id,
                media=pic,
                caption=body_html.replace("<br>", "\n").replace('<blockquote align="center">', "<blockquote>"),
                reply_markup=markup,
            )
            if fallback_msg:
                pulse_colors(m.chat.id, fallback_msg.id, markup, pulses=12, interval=3.5)
        except Exception:
            pass
