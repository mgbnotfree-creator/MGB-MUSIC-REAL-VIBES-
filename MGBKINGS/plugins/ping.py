# ==========================================================
# Copyright (C) 2026 MGB NOT FREE CODER (@MGB_NOT_FREE)
# Project : MGBKINGS
# Group   : https://t.me/mgb_not_free_coder
# Channel : https://t.me/MGB_SUPPROT_GROUP
# GitHub  : https://github.com/mgbnotfree-creator/MGBMusic
# All rights reserved.
# ==========================================================
import itertools
import random
import time

import psutil
from pyrogram import filters, types

from MGBKINGS import app, boot, config, db, lang, tune
from MGBKINGS.helpers import buttons, utils
from MGBKINGS.helpers._inline import (
    STYLE_NAMES,
    bot_username,
    center_quote_box,
    pulse_colors,
    send_rich_html_card,
)

_PING_SHIFT = itertools.count(0)


def _get_ping_img() -> str:
    raw = getattr(config, "PING_IMG", None) or getattr(config, "START_IMG", None)
    if not raw:
        return "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"
    imgs = str(raw).split()
    return random.choice(imgs) if imgs else "https://i.ibb.co/8nyBbj1G/uploaded-image.jpg"


def _format_uptime(seconds: int) -> str:
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours:02d}h {minutes:02d}m {secs:02d}s"
    return f"{hours}h {minutes:02d}m {secs:02d}s"


async def build_ping_card() -> str:
    start = time.time()
    mongo_start = time.time()
    try:
        await db.mongo.admin.command("ping")
        mongo_ms = round((time.time() - mongo_start) * 1000, 1)
        mongo_status = f"✅ OK ({mongo_ms}ms)"
    except Exception:
        mongo_status = "⚠️ Degraded"

    latency = round((time.time() - start) * 1000, 1)
    uptime = _format_uptime(int(time.time() - boot))
    pytg_ping = await tune.ping()
    mem = psutil.virtual_memory()
    ram_usage = f"{round(mem.used / (1024 ** 3), 1)}/{round(mem.total / (1024 ** 3), 1)}GB"
    cpu_percent = psutil.cpu_percent(interval=0.2)
    active_chats = len(await db.get_chats())
    active_vcs = len(db.active_calls)

    middle_badge = center_quote_box(
        f"🏓 MGBKINGS PONG • {latency}ms",
        f"🏓 <b>MGBKINGS PONG • <code>{latency}ms</code></b>",
    )

    return (
        f"<b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」 • LIVE PING</b>"
        f"{middle_badge}"
        f"<blockquote><b>Live Service Health</b><br>"
        f"⚡ <b>Telegram API:</b> <code>{latency}ms</code><br>"
        f"🍃 <b>MongoDB:</b> <code>{mongo_status}</code><br>"
        f"🎵 <b>Music Engine:</b> <code>✅ Online ({pytg_ping}ms)</code><br>"
        f"🎙 <b>Voice Engine:</b> <code>✅ Ready ({active_vcs} VC)</code><br>"
        f"⏱ <b>Uptime:</b> <code>{uptime}</code><br>"
        f"👥 <b>Connections:</b> <code>{active_chats} Chats</code><br>"
        f"💾 <b>RAM / CPU:</b> <code>{ram_usage} | {cpu_percent}%</code></blockquote>"
    )


def _build_ping_rows(shift: int) -> list[list[dict]]:
    support_url = getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"
    channel_url = getattr(config, "SUPPORT_CHANNEL", None) or "https://t.me/MGB_SUPPROT_GROUP"
    uname = bot_username()

    c0 = STYLE_NAMES[(0 + shift) % 3]
    c1 = STYLE_NAMES[(1 + shift) % 3]
    c2 = STYLE_NAMES[(2 + shift) % 3]

    return [
        [{"text": "Add Me in your Group", "url": f"https://t.me/{uname}?startgroup=true", "style": c0}],
        [
            {"text": "Updates", "url": channel_url, "style": c1},
            {"text": "Support", "url": support_url, "style": c1},
        ],
        [{"text": "Help & Commands", "url": f"https://t.me/{uname}?start=help", "style": c2}],
    ]


@app.on_message(filters.command(["alive", "ping"]) & ~app.bl_users)
@lang.language()
async def _ping(_, m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass

    checking = await m.reply_text("⏳ <i>Checking live service health...</i>")
    body_html = await build_ping_card()
    rows = _build_ping_rows(next(_PING_SHIFT))
    pic = _get_ping_img()

    try:
        await checking.delete()
    except Exception:
        pass

    sent = await send_rich_html_card(
        m.chat.id,
        pic,
        body_html,
        rows,
        cover_id="ping_cover",
        pulses=12,
        interval=5.5,
    )
    if not sent:
        markup = buttons.ping_markup(m.chat.id)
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
