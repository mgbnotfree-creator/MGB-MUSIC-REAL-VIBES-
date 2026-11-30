# ==========================================================
# Copyright (C) 2026 MGB NOT FREE CODER (@MGB_NOT_FREE)
# Project : MGBKINGS
# Group   : https://t.me/mgb_not_free_coder
# Channel : https://t.me/MGB_SUPPROT_GROUP
# GitHub  : https://github.com/mgbnotfree-creator/MGBMusic
# All rights reserved.
# ==========================================================
from pyrogram import filters
from pyrogram.errors import ChannelPrivate, ChatAdminRequired
from pyrogram.types import Message

from MGBKINGS import app


@app.on_message(filters.command("link") & filters.private & app.sudo_filter)
async def group_link(_, message: Message):
    if len(message.command) < 2:
        return await message.reply_text("⚠️ Usage:\n/link <group_id>")

    try:
        chat_id = int(message.command[1])
    except ValueError:
        return await message.reply_text("❌ Invalid group ID")

    try:
        chat = await app.get_chat(chat_id)
        if chat.username:
            link = f"https://t.me/{chat.username}"
        else:
            bot_member = await app.get_chat_member(chat_id, app.id)
            if bot_member.privileges and bot_member.privileges.can_invite_users:
                try:
                    invite = await app.create_chat_invite_link(chat_id)
                    link = invite.invite_link
                except Exception:
                    link = await app.export_chat_invite_link(chat_id)
            else:
                return await message.reply_text("❌ No invite permission")

        await message.reply_text(
            f"🔗 <b>Group Link:</b>\n{link}",
            disable_web_page_preview=True,
        )
    except ChannelPrivate:
        await message.reply_text("❌ Bot is not in that group")
    except ChatAdminRequired:
        await message.reply_text("❌ Bot is not admin")
    except Exception as e:
        await message.reply_text(f"❌ Error:\n{e}")
