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
import base64
import html
import itertools
import os
import random
import re
from typing import Optional

import aiohttp
from pyrogram import StopPropagation, enums, filters, types

from MGBKINGS import app, config, db, lang, logger, queue, tune
from MGBKINGS.helpers import buttons, utils
from MGBKINGS.helpers._inline import stop_color_pulse as _stop_inline_pulse

try:
    from MGBKINGS.helpers._voice import send_start_voice
except Exception:
    send_start_voice = None

LIVE_COLOR_PULSE_MODE = False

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

_STYLE_CYCLE = ("primary", "success", "danger")
_COLOR_SHIFT = itertools.count(0)
_PULSE_TASKS: dict[tuple[int, int], asyncio.Task] = {}
_LAST_MENU_MSG: dict[int, int] = {}
_WORKING_RICH_EDIT: Optional[tuple[str, str]] = None
_SAFE_CB_RE = re.compile(r"^[A-Za-z0-9_-]{1,50}$")
_CTRL_DEEPLINK_RE = re.compile(
    r"^controls[_\s]+(pause|resume|skip|replay|stop|autoplay|close|status)[_\s]+(-?\d+)$",
    re.IGNORECASE,
)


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


async def _delete_msg_ids(chat_id: int, msg_ids: list[int]) -> None:
    clean_ids = [mid for mid in msg_ids if mid]
    if not clean_ids:
        return
    for mid in clean_ids:
        _stop_pulse(chat_id, mid)
    try:
        await app.delete_messages(chat_id, clean_ids)
    except Exception:
        for mid in clean_ids:
            try:
                await app.delete_messages(chat_id, mid)
            except Exception:
                pass


def _encode_cb(cb: str) -> str:
    cb = str(cb or "").strip()
    if cb == "start":
        return "home"
    if cb == "help":
        return "help"
    if _SAFE_CB_RE.match(cb):
        return f"cb_{cb}"
    b64 = base64.urlsafe_b64encode(cb.encode("utf-8")).decode("ascii").rstrip("=")
    return f"b64_{b64}"


def _decode_cb(arg: str) -> Optional[str]:
    arg = str(arg or "").strip()
    if not arg:
        return None
    if arg == "help":
        return "help"
    if arg == "home":
        return "start"
    if arg.startswith("cb_"):
        return arg[3:]
    if arg.startswith("b64_"):
        raw = arg[4:]
        pad = "=" * (-len(raw) % 4)
        try:
            return base64.urlsafe_b64decode((raw + pad).encode("ascii")).decode("utf-8")
        except Exception:
            return None
    if arg.startswith("help_") or arg.startswith("controls_"):
        return arg
    return None


def _to_url(url=None, callback_data=None) -> str:
    if url:
        u = str(url).strip()
        if u.startswith("tg://openmessage"):
            return "https://t.me/MGB_NOT_FREE_1"
        return u
    bot_uname = _bot_username()
    cb = str(callback_data or "").strip()
    if cb:
        return f"https://t.me/{bot_uname}?start={_encode_cb(cb)}"
    return getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"


def _wide_label(text: str, row_len: int = 1) -> str:
    clean = str(text or "").strip()
    if row_len == 1:
        pad = max(4, min(11, (28 - len(clean)) // 2))
        return f"{'ㅤ' * pad}{clean}{'ㅤ' * pad}"
    if row_len == 2:
        pad = max(2, min(5, (14 - len(clean)) // 2))
        return f"{'ㅤ' * pad}{clean}{'ㅤ' * pad}"
    return f"ㅤ{clean}ㅤ"


async def _can_control_vc(target_chat_id: int, user_id: int) -> bool:
    if user_id in app.sudoers:
        return True
    try:
        admins = await db.get_admins(target_chat_id)
        if user_id in admins:
            return True
    except Exception:
        pass
    try:
        is_auth_fn = getattr(db, "is_auth", None)
        if callable(is_auth_fn) and await is_auth_fn(target_chat_id, user_id):
            return True
    except Exception:
        pass
    try:
        member = await app.get_chat_member(target_chat_id, user_id)
        if member.status in (enums.ChatMemberStatus.OWNER, enums.ChatMemberStatus.ADMINISTRATOR):
            return True
    except Exception:
        pass
    try:
        cur = queue.get_current(target_chat_id)
        if cur and getattr(cur, "user_id", None) == user_id:
            return True
    except Exception:
        pass
    return False


async def _handle_vc_control_deeplink(
    pm_chat_id: int,
    user,
    action: str,
    target_chat_id: int,
) -> None:
    """Execute Now Playing Rich HTML button actions (Pause, Resume, Skip, Replay, Stop, Autoplay, Close)."""
    action = action.lower().strip()
    who = html.escape(user.first_name or "User") if user else "User"
    uid = getattr(user, "id", 0)

    async def _reply(msg_html: str) -> None:
        try:
            sent = await app.send_message(pm_chat_id, msg_html, parse_mode=enums.ParseMode.HTML)
            async def _auto_clean():
                await asyncio.sleep(6)
                try:
                    await sent.delete()
                except Exception:
                    pass
            asyncio.create_task(_auto_clean())
        except Exception:
            pass

    if action == "status":
        cur = queue.get_current(target_chat_id)
        if not cur:
            return await _reply("<blockquote>⏹ <b>No active playback in that group.</b></blockquote>")
        title = html.escape(str(getattr(cur, "title", "Unknown") or "Unknown")[:60])
        dur = html.escape(str(getattr(cur, "duration", "N/A") or "N/A"))
        return await _reply(f"<blockquote>🎵 <b>Now Playing:</b> {title}\n⏱ <b>Duration:</b> <code>{dur}</code></blockquote>")

    if not await _can_control_vc(target_chat_id, uid):
        return await _reply("<blockquote>❌ <b>Only group admins or the track requester can use player controls.</b></blockquote>")

    if action == "close":
        cur = queue.get_current(target_chat_id)
        if cur and getattr(cur, "message_id", None):
            _stop_inline_pulse(target_chat_id, cur.message_id)
            try:
                await app.delete_messages(target_chat_id, cur.message_id)
                cur.message_id = 0
            except Exception:
                pass
        return await _reply("<blockquote>✅ <b>Player card closed.</b></blockquote>")

    if action == "autoplay":
        cur_ap = await db.get_autoplay(target_chat_id)
        new_ap = not bool(cur_ap)
        await db.set_autoplay(target_chat_id, new_ap)
        state = "ON" if new_ap else "OFF"
        try:
            await app.send_message(
                target_chat_id,
                f"<blockquote>✨ <b>Autoplay: {state}</b> (by {who})</blockquote>",
                parse_mode=enums.ParseMode.HTML,
            )
        except Exception:
            pass
        return await _reply(f"<blockquote>✨ <b>Autoplay turned {state}.</b></blockquote>")

    if not await db.get_call(target_chat_id):
        return await _reply("<blockquote>⏹ <b>No active voice chat stream in that group.</b></blockquote>")

    if action == "pause":
        if db.active_calls.get(target_chat_id) == 0:
            ok = await tune.resume(target_chat_id)
            label = "▶️ Resumed" if ok else "❌ Failed to resume"
        else:
            ok = await tune.pause(target_chat_id)
            label = "⏸ Paused" if ok else "❌ Failed to pause"
        try:
            await app.send_message(target_chat_id, f"<blockquote>{label} by <b>{who}</b></blockquote>", parse_mode=enums.ParseMode.HTML)
        except Exception:
            pass
        return await _reply(f"<blockquote>{label}</blockquote>")

    if action == "resume":
        ok = await tune.resume(target_chat_id)
        label = "▶️ Resumed" if ok else "❌ Failed to resume"
        try:
            await app.send_message(target_chat_id, f"<blockquote>{label} by <b>{who}</b></blockquote>", parse_mode=enums.ParseMode.HTML)
        except Exception:
            pass
        return await _reply(f"<blockquote>{label}</blockquote>")

    if action == "skip":
        await tune.play_next(target_chat_id)
        try:
            await app.send_message(target_chat_id, f"<blockquote>⏭ <b>Skipped</b> by <b>{who}</b></blockquote>", parse_mode=enums.ParseMode.HTML)
        except Exception:
            pass
        return await _reply("<blockquote>⏭ <b>Skipped to next track.</b></blockquote>")

    if action == "replay":
        await tune.replay(target_chat_id)
        try:
            await app.send_message(target_chat_id, f"<blockquote>🔁 <b>Replaying</b> (by <b>{who}</b>)</blockquote>", parse_mode=enums.ParseMode.HTML)
        except Exception:
            pass
        return await _reply("<blockquote>🔁 <b>Replaying current track.</b></blockquote>")

    if action == "stop":
        cur = queue.get_current(target_chat_id)
        if cur and getattr(cur, "message_id", None):
            _stop_inline_pulse(target_chat_id, cur.message_id)
        await tune.stop(target_chat_id)
        try:
            await app.send_message(target_chat_id, f"<blockquote>⏹ <b>Stream stopped</b> by <b>{who}</b></blockquote>", parse_mode=enums.ParseMode.HTML)
        except Exception:
            pass
        return await _reply("<blockquote>⏹ <b>Playback stopped & queue cleared.</b></blockquote>")


async def _fast_text_intro(chat_id: int) -> None:
    token = _bot_token()
    if not token:
        return

    timeout = aiohttp.ClientTimeout(total=10, connect=5)
    draft_id = random.randint(1000, 999999)
    used_draft = False

    async with aiohttp.ClientSession(timeout=timeout) as session:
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
                await asyncio.sleep(0.28)
            if used_draft:
                await asyncio.sleep(0.25)
                return
        except Exception:
            used_draft = False

        msg_id = None
        try:
            async with session.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": _INTRO_CHUNKS[0],
                    "message_effect_id": random.choice(EFFECT_IDS),
                },
            ) as resp:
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
                    await asyncio.sleep(0.26)
                    await session.post(
                        f"https://api.telegram.org/bot{token}/editMessageText",
                        json={"chat_id": chat_id, "message_id": msg_id, "text": chunk},
                    )
                await asyncio.sleep(0.25)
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
    out = []
    for row in rows:
        rlen = len(row)
        btns = []
        for b in row:
            padded = _wide_label(str(b.get("text", "")), rlen)
            text = html.escape(padded)
            style = b.get("style") if b.get("style") in _STYLE_CYCLE else "primary"
            u = html.escape(_to_url(url=b.get("url"), callback_data=b.get("callback_data")), quote=True)
            btns.append(f'<tg-button type="url" style="{style}" url="{u}">{text}</tg-button>')
        if btns:
            out.append(f'<tg-button-row align="center">{"".join(btns)}</tg-button-row>')
    return "".join(out)


def _rows_to_botapi_kb(rows: list[list[dict]]) -> dict:
    kb = []
    for row in rows:
        r = []
        for b in row:
            r.append({
                "text": str(b.get("text", "")).strip(),
                "url": _to_url(url=b.get("url"), callback_data=b.get("callback_data")),
                "style": b.get("style") if b.get("style") in _STYLE_CYCLE else "primary",
            })
        if r:
            kb.append(r)
    return {"inline_keyboard": kb}


def _rich_to_caption_html(body_html: str) -> str:
    txt = body_html.replace("<br>", "\n")
    txt = txt.replace('<blockquote align="center">', "<blockquote>")
    txt = txt.replace("</blockquote><blockquote>", "</blockquote>\n<blockquote>")
    txt = txt.replace("</b><blockquote>", "</b>\n\n<blockquote>")
    return txt


def _compose_rich_payload(photo_ref: str, body_html: str, rows: list[list[dict]], cover_id: str) -> dict:
    btn_html = _rows_to_tg_html(rows) if rows else ""
    rich_body = f"{body_html}<br>{btn_html}" if btn_html else body_html
    return {
        "html": f'<img src="tg://photo?id={cover_id}"/><br>{rich_body}',
        "media": [{"id": cover_id, "media": {"type": "photo", "media": photo_ref}}],
    }


def _extract_photo_file_id(res_data: dict) -> Optional[str]:
    photos = res_data.get("photo")
    if isinstance(photos, list) and photos:
        fid = photos[-1].get("file_id")
        if fid:
            return fid
    return None


def _build_rich_edit_payload(
    mode: str,
    chat_id: int,
    message_id: int,
    rich_message: dict,
) -> dict:
    if mode == "nested_full":
        return {"chat_id": chat_id, "message_id": message_id, "rich_message": rich_message}
    if mode == "nested_html":
        return {"chat_id": chat_id, "message_id": message_id, "rich_message": {"html": rich_message["html"]}}
    if mode == "flat_full":
        return {
            "chat_id": chat_id,
            "message_id": message_id,
            "html": rich_message["html"],
            "media": rich_message["media"],
        }
    return {"chat_id": chat_id, "message_id": message_id, "html": rich_message["html"]}


async def _edit_rich_smart(
    session: aiohttp.ClientSession,
    token: str,
    chat_id: int,
    message_id: int,
    rich_message: dict,
) -> tuple[bool, list[str]]:
    global _WORKING_RICH_EDIT
    errors: list[str] = []

    candidates: list[tuple[str, str]] = [
        ("editMessageRichMessage", "nested_full"),
        ("editMessageRichMessage", "nested_html"),
        ("editRichMessage", "nested_full"),
        ("editRichMessage", "nested_html"),
        ("editMessageRich", "nested_full"),
        ("editMessageRich", "nested_html"),
        ("editMessageRichContent", "nested_full"),
        ("editMessageText", "nested_full"),
        ("editMessageCaption", "nested_full"),
        ("editMessageRichMessage", "flat_full"),
        ("editRichMessage", "flat_full"),
        ("editMessageRichMessage", "flat_html"),
        ("editRichMessage", "flat_html"),
    ]

    if _WORKING_RICH_EDIT:
        candidates = [_WORKING_RICH_EDIT] + [c for c in candidates if c != _WORKING_RICH_EDIT]

    for method, mode in candidates:
        payload = _build_rich_edit_payload(mode, chat_id, message_id, rich_message)
        try:
            async with session.post(
                f"https://api.telegram.org/bot{token}/{method}",
                json=payload,
            ) as resp:
                res = await resp.json(content_type=None)
                if res.get("ok"):
                    _WORKING_RICH_EDIT = (method, mode)
                    return True, errors
                desc = str(res.get("description") or res)
                if "message is not modified" in desc.lower():
                    _WORKING_RICH_EDIT = (method, mode)
                    return True, errors
                errors.append(f"{method}({mode}): {desc}")
        except Exception as e:
            errors.append(f"{method}({mode}): {e}")

    return False, errors


def _start_color_pulse(
    chat_id: int,
    message_id: int,
    photo_ref: str,
    body_html: str,
    rows: list[list[dict]],
    *,
    is_rich: bool,
    cover_id: str,
    pulses: int = 15,
    interval: float = 5.5,
) -> None:
    if not chat_id or not message_id or not rows:
        return
    _stop_pulse(chat_id, message_id)
    token = _bot_token()
    if not token:
        return

    async def _runner():
        cur_rows = rows
        wait_sec = max(interval, 5.5) if is_rich else interval
        timeout = aiohttp.ClientTimeout(total=15, connect=6)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for _ in range(pulses):
                    await asyncio.sleep(wait_sec)
                    cur_rows = _shift_rows(cur_rows, step=1)

                    if is_rich:
                        rich_message = _compose_rich_payload(photo_ref, body_html, cur_rows, cover_id)
                        ok, errs = await _edit_rich_smart(session, token, chat_id, message_id, rich_message)
                        if not ok:
                            logger.warning("[AUTO-COLOR] Rich edit failed: " + " | ".join(errs[:4]))
                            break
                    else:
                        async with session.post(
                            f"https://api.telegram.org/bot{token}/editMessageReplyMarkup",
                            json={
                                "chat_id": chat_id,
                                "message_id": message_id,
                                "reply_markup": _rows_to_botapi_kb(cur_rows),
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


async def _send_card(
    chat_id: int,
    photo_url: str,
    body_html: str,
    rows: list[list[dict]],
    *,
    cover_id: str = "player_cover",
    track_menu: bool = True,
    pulses: int = 15,
    interval: float = 5.5,
) -> Optional[dict]:
    token = _bot_token()
    if not token:
        return None

    timeout = aiohttp.ClientTimeout(total=20, connect=8)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        if not LIVE_COLOR_PULSE_MODE:
            rich_message = _compose_rich_payload(photo_url, body_html, rows, cover_id)
            try:
                async with session.post(
                    f"https://api.telegram.org/bot{token}/sendRichMessage",
                    json={"chat_id": chat_id, "rich_message": rich_message},
                ) as resp:
                    result = await resp.json(content_type=None)
                    if result.get("ok") and isinstance(result.get("result"), dict):
                        res_data = result["result"]
                        msg_id = res_data.get("message_id")
                        if msg_id:
                            if track_menu:
                                _LAST_MENU_MSG[chat_id] = msg_id
                            photo_ref = _extract_photo_file_id(res_data) or photo_url
                            _start_color_pulse(
                                chat_id,
                                msg_id,
                                photo_ref,
                                body_html,
                                rows,
                                is_rich=True,
                                cover_id=cover_id,
                                pulses=pulses,
                                interval=interval,
                            )
                        return res_data
                    logger.warning(f"sendRichMessage failed: {result.get('description')}")
            except Exception as e:
                logger.warning(f"sendRichMessage error: {e}")

        try:
            async with session.post(
                f"https://api.telegram.org/bot{token}/sendPhoto",
                json={
                    "chat_id": chat_id,
                    "photo": photo_url,
                    "caption": _rich_to_caption_html(body_html),
                    "parse_mode": "HTML",
                    "reply_markup": _rows_to_botapi_kb(rows),
                },
            ) as resp:
                result = await resp.json(content_type=None)
                if result.get("ok") and isinstance(result.get("result"), dict):
                    res_data = result["result"]
                    msg_id = res_data.get("message_id")
                    if msg_id:
                        if track_menu:
                            _LAST_MENU_MSG[chat_id] = msg_id
                        _start_color_pulse(
                            chat_id,
                            msg_id,
                            photo_url,
                            body_html,
                            rows,
                            is_rich=False,
                            cover_id=cover_id,
                            pulses=pulses,
                            interval=3.0,
                        )
                    return res_data
                logger.warning(f"sendPhoto failed: {result.get('description')}")
        except Exception as e:
            logger.warning(f"sendPhoto error: {e}")

    return None


def _center_quote_box(plain_text: str, html_text: str) -> str:
    pad_count = max(2, min(8, (30 - len(plain_text)) // 2))
    pad = "ㅤ" * pad_count
    return f'<blockquote align="center">{pad}{html_text}{pad}</blockquote>'


def _build_start_html(user, private: bool) -> str:
    bot_title = html.escape(app.name or "MGB_KINGS_MUSIC")
    if private and user:
        raw_name = (user.first_name or "User").strip()
        uname = html.escape(raw_name)
        username = getattr(user, "username", None)
        user_display = (
            f'<a href="https://t.me/{html.escape(username, quote=True)}"><i>{uname}</i></a>'
            if username
            else f"<i>{uname}</i>"
        )
        middle_box = _center_quote_box(
            f"❝ 🎧 HEY, {raw_name} ❞",
            f"❝ 🎧 <b>ʜᴇʏ, {user_display}</b> ❞",
        )
        return (
            f"<b>Welcome To <i>{bot_title}</i>!!</b>"
            f"<blockquote><b><i>˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼</i> • ᴍᴜsɪᴄ</b><br>"
            f"⚡ ᴀ ɴᴇᴡ sᴏᴜɴᴅ ᴇxᴘᴇʀɪᴇɴᴄᴇ<br>"
            f"ʙᴏʀɴ ᴛᴏ ᴘʟᴀʏ ᴍᴜsɪᴄ</blockquote>"
            f"{middle_box}"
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


def _lookup_help_category_text(lang_dict, category: str) -> str:
    raw = None
    for key in (category, category.lower()):
        try:
            raw = buttons.help_text(lang_dict, key)
        except Exception:
            raw = None
        if raw:
            break
    if not raw and isinstance(lang_dict, dict):
        for k in (f"help_{category}", f"help_{category.lower()}", category, category.lower()):
            if lang_dict.get(k):
                raw = lang_dict[k]
                break
    return str(raw or "Help content not found for this category.")


def _fallback_back_rows(shift: int) -> list[list[dict]]:
    bot_uname = _bot_username()
    c0 = _STYLE_CYCLE[(0 + shift) % 3]
    c1 = _STYLE_CYCLE[(1 + shift) % 3]
    return [[
        {"text": "Commands", "url": f"https://t.me/{bot_uname}?start=help", "style": c0},
        {"text": "Close", "url": f"https://t.me/{bot_uname}?start=cb_close", "style": c1},
    ]]


async def _dispatch_menu_action(chat_id: int, user, lang_dict, data: str, private: bool) -> None:
    data = str(data or "").strip()
    low = data.lower()

    # 1) Handle Now Playing VC control deep-links FIRST (before menu close/help logic)
    ctrl_match = _CTRL_DEEPLINK_RE.match(low)
    if ctrl_match:
        action = ctrl_match.group(1)
        target_chat_id = int(ctrl_match.group(2))
        await _handle_vc_control_deeplink(chat_id, user, action, target_chat_id)
        return

    tokens = set(re.split(r"[\s:_-]+", low))
    shift = next(_COLOR_SHIFT)

    old_menu_id = _LAST_MENU_MSG.pop(chat_id, None)

    if (
        low in ("close", "help_close", "exit", "help_exit", "delete", "help_delete", "cancel")
        or low.startswith("controls close")
        or "close" in tokens
        or "exit" in tokens
    ):
        await _delete_msg_ids(chat_id, [old_menu_id])
        return

    if low in ("start", "home", "back_start", "help_home"):
        body_html = _build_start_html(user, private)
        rows = _build_start_rows(shift)
        pic = get_random_start_img()
        await _send_card(chat_id, pic, body_html, rows, cover_id="player_cover")
        await _delete_msg_ids(chat_id, [old_menu_id])
        return

    category = data[5:] if low.startswith("help_") else data
    cat_low = category.lower().strip()

    page_match = re.match(r"^(?:page|p)[_\s]+(\d+)$", cat_low)
    if page_match:
        page = int(page_match.group(1))
        help_html = _build_help_html()
        try:
            mk = buttons.help_markup(lang_dict, back=False, chat_id=chat_id, page=page)
        except TypeError:
            mk = buttons.help_markup(lang_dict)
        rows = _markup_to_rows(mk, shift)
        pic = get_random_start_img()
        await _send_card(chat_id, pic, help_html, rows, cover_id="help_cover")
        await _delete_msg_ids(chat_id, [old_menu_id])
        return

    if (
        low in ("help", "help_main", "help_man", "help_back", "help_menu", "help_commands", "back", "commands")
        or cat_low in ("main", "man", "back", "menu", "commands")
    ):
        help_html = _build_help_html()
        try:
            mk = buttons.help_markup(lang_dict, back=False, chat_id=chat_id, page=0)
        except TypeError:
            mk = buttons.help_markup(lang_dict)
        rows = _markup_to_rows(mk, shift)
        pic = get_random_start_img()
        await _send_card(chat_id, pic, help_html, rows, cover_id="help_cover")
        await _delete_msg_ids(chat_id, [old_menu_id])
        return

    raw_text = _lookup_help_category_text(lang_dict, category)
    safe_raw = raw_text.replace("\n", "<br>")
    help_html = (
        f"<blockquote><b>「 ˹ ᴍɢʙ ꭙ ᴋɪɴɢs ˼ 」</b><br>"
        f"/{html.escape(category)}</blockquote>{safe_raw}"
    )
    try:
        mk = buttons.help_markup(lang_dict, back=True, chat_id=chat_id)
    except TypeError:
        mk = buttons.help_markup(lang_dict, back=True)
    rows = _markup_to_rows(mk, shift) or _fallback_back_rows(shift)
    pic = get_random_start_img()
    await _send_card(chat_id, pic, help_html, rows, cover_id="help_cover")
    await _delete_msg_ids(chat_id, [old_menu_id])


@app.on_callback_query(filters.regex(r"^(start|close|controls close|help|help_.*)$") & ~app.bl_users, group=-1)
@lang.language()
async def rich_menu_cb(_, query: types.CallbackQuery):
    data = query.data
    if data == "help_langs":
        return

    await query.answer()
    chat_id = query.message.chat.id
    _stop_pulse(chat_id, query.message.id)
    try:
        await query.message.delete()
    except Exception:
        pass

    private = query.message.chat.type == enums.ChatType.PRIVATE
    await _dispatch_menu_action(chat_id, query.from_user, query.lang, data, private)
    raise StopPropagation


@app.on_message(filters.command(["help"]) & ~app.bl_users)
@lang.language()
async def _help(_, m: types.Message):
    try:
        await m.delete()
    except Exception:
        pass
    private = m.chat.type == enums.ChatType.PRIVATE
    await _dispatch_menu_action(m.chat.id, m.from_user, m.lang, "help", private)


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

    private = message.chat.type == enums.ChatType.PRIVATE

    if len(message.command) > 1:
        decoded = _decode_cb(message.command[1])
        if decoded:
            try:
                await message.delete()
            except Exception:
                pass
            return await _dispatch_menu_action(
                message.chat.id, message.from_user, message.lang, decoded, private
            )

    if private:
        await _fast_text_intro(message.chat.id)

    body_html = _build_start_html(message.from_user, private)
    rows = _build_start_rows(next(_COLOR_SHIFT))
    pic = get_random_start_img()

    await _send_card(
        message.chat.id,
        pic,
        body_html,
        rows,
        cover_id="player_cover",
    )

    if private:
        if send_start_voice:
            asyncio.create_task(send_start_voice(message.chat.id))
        await asyncio.sleep(0.4)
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
