# ==========================================================
# Copyright (C) 2026 MGB NOT FREE CODER (@MGB_NOT_FREE)
# Project : MGBKINGS
# Group   : https://t.me/mgb_not_free_coder
# Channel : https://t.me/MGB_SUPPROT_GROUP
# GitHub  : https://github.com/mgbnotfree-creator/MGBMusic
# All rights reserved.
# ==========================================================
import time
import psutil

from pyrogram import filters, types
from MGBKINGS import app, tune, boot, config, db, lang
from MGBKINGS.helpers import buttons, utils
from MGBKINGS.helpers._inline import pulse_colors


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

    return (
        f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b>\n"
        f"/ping</blockquote>\n\n"
        f"🏓 <b>MGBKINGS Pong!</b>\n\n"
        f"<blockquote><b>Live Service Health</b>\n\n"
        f"<pre>Component      | Status / Metric\n"
        f"---------------+-------------------\n"
        f"⚡ Telegram API | {latency}ms\n"
        f"🍃 MongoDB      | {mongo_status}\n"
        f"🎵 Music Engine | ✅ Online ({pytg_ping}ms)\n"
        f"🎙 Voice Engine | ✅ Ready ({active_vcs} VC)\n"
        f"⏱ Uptime       | {uptime}\n"
        f"👥 Connections  | {active_chats} Chats\n"
        f"💾 RAM / CPU    | {ram_usage} | {cpu_percent}%</pre></blockquote>\n\n"
        f"<b>˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼</b>"
    )


@app.on_message(filters.command(["alive", "ping"]) & ~app.bl_users)
@lang.language()
async def _ping(_, m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass

    sent = await m.reply_text("⏳ <i>Checking live service health...</i>")
    caption_text = await build_ping_card()
    markup = buttons.ping_markup(m.chat.id)

    try:
        await sent.edit_text(text=caption_text, reply_markup=markup)
        pulse_colors(m.chat.id, sent.id, markup, pulses=5, interval=3.0)
    except Exception:
        try:
            await sent.edit_media(
                media=utils.input_media(config.PING_IMG, caption_text),
                reply_markup=markup,
            )
            pulse_colors(m.chat.id, sent.id, markup, pulses=5, interval=3.0)
        except Exception:
            pass
