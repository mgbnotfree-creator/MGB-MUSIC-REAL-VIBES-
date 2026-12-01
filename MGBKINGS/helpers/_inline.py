# ==========================================================
# Copyright (c) 2026 MGB NOT FREE CODER
# All Rights Reserved.
#
# Project      : MGB API Telegram Music Bot
# Powered By   : MGB NOT FREE (@MGB_NOT_FREE_1)
# Type         : API Based Telegram Music Bot
#
# Bot          : @Yasmeen_api_bot
# Channel      : https://t.me/MGB_SUPPROT_GROUP
# Group        : https://t.me/mgb_not_free_coder
# GitHub       : https://github.com/mgbnotfree-creator/MGBMusic
#
# Unauthorized copying, modification, or redistribution
# of this source code without permission is prohibited.
# ==========================================================
import asyncio
import base64
import html
import itertools
import json
import os
import random
import re
from typing import Optional

import aiohttp
from pyrogram import errors, types
from pyrogram.enums import ButtonStyle

from MGBKINGS import app, config, lang, logger

AUTO_STYLES = (
    ButtonStyle.PRIMARY,
    ButtonStyle.SUCCESS,
    ButtonStyle.DANGER,
)

STYLE_NAMES = ("primary", "success", "danger")

_COLOR_COUNTER = itertools.count(0)
_PULSE_TASKS: dict[tuple[int, int], asyncio.Task] = {}
_WORKING_RICH_EDIT: Optional[tuple[str, str]] = None
_SAFE_CB_RE = re.compile(r"^[A-Za-z0-9_-]{1,50}$")

# False = Rich HTML Pill Buttons inside bubble (sendRichMessage) + Smart Auto Colour Pulse
LIVE_COLOR_PULSE_MODE = False


def bot_token() -> str:
    return getattr(config, "BOT_TOKEN", None) or os.getenv("BOT_TOKEN", "")


def bot_username() -> str:
    return getattr(app, "username", None) or "Yasmeen_api_bot"


def next_color(offset: int = 0) -> ButtonStyle:
    """Return a rotating ButtonStyle (Blue / Green / Red) for auto color change."""
    idx = (next(_COLOR_COUNTER) + offset) % len(AUTO_STYLES)
    return AUTO_STYLES[idx]


def next_style_name(offset: int = 0) -> str:
    idx = (next(_COLOR_COUNTER) + offset) % len(STYLE_NAMES)
    return STYLE_NAMES[idx]


def random_color_ring(count: int) -> list[ButtonStyle]:
    """Generate a vibrant non-repeating color ring of length `count`."""
    if count <= 0:
        return []
    start = random.randrange(len(AUTO_STYLES))
    ring = []
    prev = None
    for i in range(count):
        choices = [s for s in AUTO_STYLES if s != prev] or list(AUTO_STYLES)
        style = choices[(start + i + random.randint(0, 1)) % len(choices)]
        ring.append(style)
        prev = style
    return ring


def _style_str(raw_st) -> str:
    if not raw_st:
        return "primary"
    val = str(getattr(raw_st, "value", None) or getattr(raw_st, "name", None) or raw_st).lower()
    if "danger" in val:
        return "danger"
    if "success" in val:
        return "success"
    return "primary"


def wide_label(text: str, row_len: int = 1) -> str:
    clean = str(text or "").strip()
    if row_len == 1:
        pad = max(4, min(11, (28 - len(clean)) // 2))
        return f"{'ㅤ' * pad}{clean}{'ㅤ' * pad}"
    if row_len == 2:
        pad = max(2, min(5, (14 - len(clean)) // 2))
        return f"{'ㅤ' * pad}{clean}{'ㅤ' * pad}"
    return f"ㅤ{clean}ㅤ"


def center_quote_box(plain_text: str, html_text: str) -> str:
    pad_count = max(2, min(8, (30 - len(plain_text)) // 2))
    pad = "ㅤ" * pad_count
    return f'<blockquote align="center">{pad}{html_text}{pad}</blockquote>'


def encode_cb(cb: str) -> str:
    cb = str(cb or "").strip()
    if cb == "start":
        return "home"
    if cb == "help":
        return "help"
    if _SAFE_CB_RE.match(cb):
        return f"cb_{cb}"
    b64 = base64.urlsafe_b64encode(cb.encode("utf-8")).decode("ascii").rstrip("=")
    return f"b64_{b64}"


def decode_cb(arg: str) -> Optional[str]:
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
    if arg.startswith("help_"):
        return arg
    return None


def to_button_url(url=None, callback_data=None) -> str:
    if url:
        u = str(url).strip()
        if u.startswith("tg://openmessage"):
            return u
        return u
    uname = bot_username()
    cb = str(callback_data or "").strip()
    if cb:
        return f"https://t.me/{uname}?start={encode_cb(cb)}"
    return getattr(config, "SUPPORT_CHAT", None) or "https://t.me/BOT_TESTING_MGB"


def shift_rows(rows: list[list[dict]], step: int = 1) -> list[list[dict]]:
    out = []
    for row in rows:
        nr = []
        for b in row:
            nb = dict(b)
            cur = _style_str(nb.get("style"))
            nb["style"] = STYLE_NAMES[(STYLE_NAMES.index(cur) + step) % len(STYLE_NAMES)]
            nr.append(nb)
        out.append(nr)
    return out


_WORKING_CB_MODE: Optional[str] = None


def rows_to_tg_html(rows: list[list[dict]], cb_mode: Optional[str] = None) -> str:
    """Render wide colored <tg-button> rows. Supports native callback modes or url fallback."""
    mode = cb_mode or _WORKING_CB_MODE or "url"
    out = []
    for row in rows:
        rlen = len(row)
        btns = []
        for b in row:
            raw_text = str(b.get("text", "")).strip()
            if not raw_text:
                continue
            padded = wide_label(raw_text, rlen)
            text = html.escape(padded)
            style = _style_str(b.get("style"))
            cb = b.get("callback_data")
            url = b.get("url")
            if cb and not url and mode != "url":
                cb_esc = html.escape(str(cb), quote=True)
                if mode == "cb_attr":
                    btns.append(f'<tg-button type="callback" style="{style}" callback_data="{cb_esc}">{text}</tg-button>')
                elif mode == "cb_plain":
                    btns.append(f'<tg-button style="{style}" callback_data="{cb_esc}">{text}</tg-button>')
                else:
                    btns.append(f'<tg-button type="callback" style="{style}" data="{cb_esc}">{text}</tg-button>')
            else:
                u = html.escape(to_button_url(url=url, callback_data=cb), quote=True)
                btns.append(f'<tg-button type="url" style="{style}" url="{u}">{text}</tg-button>')
        if btns:
            out.append(f'<tg-button-row align="center">{"".join(btns)}</tg-button-row>')
    return "".join(out)


def rows_to_botapi_kb(rows: list[list[dict]]) -> dict:
    kb = []
    for row in rows:
        r = []
        for b in row:
            item = {
                "text": str(b.get("text", "")).strip(),
                "style": _style_str(b.get("style")),
            }
            if b.get("url"):
                item["url"] = str(b["url"])
            elif b.get("callback_data"):
                item["callback_data"] = str(b["callback_data"])
            else:
                item["url"] = to_button_url()
            r.append(item)
        if r:
            kb.append(r)
    return {"inline_keyboard": kb}


def rich_to_caption_html(body_html: str) -> str:
    txt = body_html.replace("<br>", "\n")
    txt = txt.replace('<blockquote align="center">', "<blockquote>")
    txt = txt.replace("</blockquote><blockquote>", "</blockquote>\n<blockquote>")
    txt = txt.replace("</b><blockquote>", "</b>\n\n<blockquote>")
    return txt


def compose_rich_payload(
    photo_ref: str,
    body_html: str,
    rows: list[list[dict]],
    cover_id: str,
    spoiler: bool = False,
    cb_mode: Optional[str] = None,
) -> dict:
    btn_html = rows_to_tg_html(rows, cb_mode=cb_mode) if rows else ""
    rich_body = f"{body_html}<br>{btn_html}" if btn_html else body_html
    img_tag = (
        f'<img src="tg://photo?id={cover_id}" spoiler="true"/>'
        if spoiler
        else f'<img src="tg://photo?id={cover_id}"/>'
    )
    media_obj = {"type": "photo", "media": photo_ref}
    if spoiler:
        media_obj["has_spoiler"] = True
    return {
        "html": f"{img_tag}<br>{rich_body}",
        "media": [{"id": cover_id, "media": media_obj}],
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


async def edit_rich_smart(
    session: aiohttp.ClientSession,
    token: str,
    chat_id: int,
    message_id: int,
    rich_message: dict,
) -> tuple[bool, list[str]]:
    global _WORKING_RICH_EDIT
    errors_list: list[str] = []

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
                    return True, errors_list
                desc = str(res.get("description") or res)
                if "message is not modified" in desc.lower():
                    _WORKING_RICH_EDIT = (method, mode)
                    return True, errors_list
                errors_list.append(f"{method}({mode}): {desc}")
        except Exception as e:
            errors_list.append(f"{method}({mode}): {e}")

    return False, errors_list


def start_rich_color_pulse(
    chat_id: int,
    message_id: int,
    photo_ref: str,
    body_html: str,
    rows: list[list[dict]],
    *,
    is_rich: bool,
    cover_id: str = "card_cover",
    spoiler: bool = False,
    pulses: int = 12,
    interval: float = 5.5,
) -> None:
    if not chat_id or not message_id or not rows:
        return
    stop_color_pulse(chat_id, message_id)
    token = bot_token()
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
                    cur_rows = shift_rows(cur_rows, step=1)
                    if is_rich:
                        rich_message = compose_rich_payload(
                            photo_ref, body_html, cur_rows, cover_id, spoiler=spoiler
                        )
                        ok, errs = await edit_rich_smart(session, token, chat_id, message_id, rich_message)
                        if not ok:
                            logger.debug("[AUTO-COLOR] Rich edit skipped: " + " | ".join(errs[:2]))
                            break
                    else:
                        async with session.post(
                            f"https://api.telegram.org/bot{token}/editMessageReplyMarkup",
                            json={
                                "chat_id": chat_id,
                                "message_id": message_id,
                                "reply_markup": rows_to_botapi_kb(cur_rows),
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


async def send_rich_html_card(
    chat_id: int,
    photo: str,
    body_html: str,
    rows: list[list[dict]],
    *,
    cover_id: str = "card_cover",
    is_local_file: bool = False,
    spoiler: bool = False,
    pulses: int = 12,
    interval: float = 5.5,
    live_mode: Optional[bool] = None,
) -> Optional[dict]:
    """
    Universal Rich HTML Card sender:
    1) Primary: sendRichMessage with wide <tg-button type="url" style="primary|success|danger">
    2) Fallback: Bot API sendPhoto with has_spoiler & colored inline_keyboard
    """
    token = bot_token()
    if not token:
        return None

    use_live_photo = LIVE_COLOR_PULSE_MODE if live_mode is None else live_mode
    timeout = aiohttp.ClientTimeout(total=30, connect=10)
    local_bytes = None
    if is_local_file and photo and os.path.isfile(photo):
        try:
            with open(photo, "rb") as f:
                local_bytes = f.read()
        except Exception:
            local_bytes = None

    async with aiohttp.ClientSession(timeout=timeout) as session:
        # 1) Rich HTML Pill Card (auto-detects native callback syntax; falls back to url pill buttons, NEVER drops Rich HTML)
        if not use_live_photo:
            global _WORKING_CB_MODE
            has_cb = any(b.get("callback_data") and not b.get("url") for r in (rows or []) for b in r)
            if has_cb:
                modes = [_WORKING_CB_MODE] if _WORKING_CB_MODE else ["cb_attr", "cb_plain", "cb_data", "url"]
                if "url" not in modes:
                    modes.append("url")
            else:
                modes = ["url"]

            for mode in modes:
                try:
                    if is_local_file and local_bytes:
                        rich_message = compose_rich_payload(
                            f"attach://{cover_id}", body_html, rows, cover_id, spoiler=spoiler, cb_mode=mode
                        )
                        form = aiohttp.FormData()
                        form.add_field("chat_id", str(chat_id))
                        form.add_field("rich_message", json.dumps(rich_message, ensure_ascii=False))
                        form.add_field(cover_id, local_bytes, filename=f"{cover_id}.png", content_type="image/png")
                        post_kwargs = {"data": form}
                    else:
                        rich_message = compose_rich_payload(
                            photo, body_html, rows, cover_id, spoiler=spoiler, cb_mode=mode
                        )
                        post_kwargs = {"json": {"chat_id": chat_id, "rich_message": rich_message}}

                    async with session.post(
                        f"https://api.telegram.org/bot{token}/sendRichMessage",
                        **post_kwargs,
                    ) as resp:
                        result = await resp.json(content_type=None)
                        if result.get("ok") and isinstance(result.get("result"), dict):
                            if has_cb:
                                _WORKING_CB_MODE = mode
                            res_data = result["result"]
                            msg_id = res_data.get("message_id")
                            if msg_id and rows:
                                photo_ref = _extract_photo_file_id(res_data) or ("" if is_local_file else photo)
                                if photo_ref:
                                    start_rich_color_pulse(
                                        chat_id,
                                        msg_id,
                                        photo_ref,
                                        body_html,
                                        rows,
                                        is_rich=True,
                                        cover_id=cover_id,
                                        spoiler=spoiler,
                                        pulses=pulses,
                                        interval=interval,
                                    )
                            return res_data
                        logger.warning(f"sendRichMessage ({mode}) failed: {result.get('description')}")
                except Exception as e:
                    logger.warning(f"sendRichMessage ({mode}) error: {e}")

        # 2) Fallback / Live Photo Card with Blurred Spoiler & Colored Inline Keyboard
        try:
            caption_html = rich_to_caption_html(body_html)
            kb_dict = rows_to_botapi_kb(rows)
            if is_local_file and local_bytes:
                form = aiohttp.FormData()
                form.add_field("chat_id", str(chat_id))
                form.add_field("caption", caption_html)
                form.add_field("parse_mode", "HTML")
                if spoiler:
                    form.add_field("has_spoiler", "true")
                form.add_field("reply_markup", json.dumps(kb_dict, ensure_ascii=False))
                form.add_field("photo", local_bytes, filename=f"{cover_id}.png", content_type="image/png")
                post_kwargs = {"data": form}
            else:
                body_json = {
                    "chat_id": chat_id,
                    "photo": photo,
                    "caption": caption_html,
                    "parse_mode": "HTML",
                    "reply_markup": kb_dict,
                }
                if spoiler:
                    body_json["has_spoiler"] = True
                post_kwargs = {"json": body_json}

            async with session.post(
                f"https://api.telegram.org/bot{token}/sendPhoto",
                **post_kwargs,
            ) as resp:
                result = await resp.json(content_type=None)
                if result.get("ok") and isinstance(result.get("result"), dict):
                    res_data = result["result"]
                    msg_id = res_data.get("message_id")
                    if msg_id and rows:
                        start_rich_color_pulse(
                            chat_id,
                            msg_id,
                            photo,
                            body_html,
                            rows,
                            is_rich=False,
                            cover_id=cover_id,
                            spoiler=spoiler,
                            pulses=pulses,
                            interval=3.0,
                        )
                    return res_data
                logger.warning(f"sendPhoto failed: {result.get('description')}")
        except Exception as e:
            logger.warning(f"sendPhoto error: {e}")

    return None


def markup_to_tg_html(markup) -> str:
    """Convert InlineKeyboardMarkup into wide <tg-button-row><tg-button type="url" style=...> HTML."""
    if not markup:
        return ""
    if isinstance(markup, str):
        return markup

    rows = (
        markup.get("inline_keyboard", [])
        if isinstance(markup, dict)
        else getattr(markup, "inline_keyboard", [])
    )
    if not isinstance(rows, list):
        return ""

    out = []
    for row in rows:
        rlen = len(row)
        btns_html = []
        for btn in row:
            if isinstance(btn, dict):
                raw_text = str(btn.get("text", "")).strip()
                url = btn.get("url")
                cb = btn.get("callback_data")
                style = _style_str(btn.get("style"))
            else:
                raw_text = str(getattr(btn, "text", "") or "").strip()
                url = getattr(btn, "url", None)
                cb = getattr(btn, "callback_data", None)
                style = _style_str(getattr(btn, "style", None))

            if not raw_text or (not url and not cb):
                continue
            text = html.escape(wide_label(raw_text, rlen))
            target_url = html.escape(to_button_url(url=url, callback_data=cb), quote=True)
            btns_html.append(f'<tg-button type="url" style="{style}" url="{target_url}">{text}</tg-button>')
        if btns_html:
            out.append(f'<tg-button-row align="center">{"".join(btns_html)}</tg-button-row>')
    return "".join(out)


def markup_to_botapi_dict(markup, shift: int = 0) -> dict:
    """Convert InlineKeyboardMarkup to Bot API JSON dict with optional color shift."""
    rows = (
        markup.get("inline_keyboard", [])
        if isinstance(markup, dict)
        else getattr(markup, "inline_keyboard", [])
    )
    kb_rows = []
    for r_idx, row in enumerate(rows or []):
        r = []
        for c_idx, btn in enumerate(row):
            if isinstance(btn, dict):
                item = dict(btn)
                base_st = _style_str(item.get("style"))
            else:
                item = {"text": getattr(btn, "text", "")}
                if getattr(btn, "url", None):
                    item["url"] = btn.url
                if getattr(btn, "callback_data", None):
                    item["callback_data"] = btn.callback_data
                if getattr(btn, "copy_text", None):
                    item["copy_text"] = {"text": getattr(btn.copy_text, "text", btn.copy_text)}
                base_st = _style_str(getattr(btn, "style", None))

            if shift:
                base_idx = STYLE_NAMES.index(base_st)
                item["style"] = STYLE_NAMES[(base_idx + shift + r_idx) % len(STYLE_NAMES)]
            else:
                item["style"] = base_st
            r.append(item)
        if r:
            kb_rows.append(r)
    return {"inline_keyboard": kb_rows}


def _clone_button(btn: types.InlineKeyboardButton, style: ButtonStyle) -> types.InlineKeyboardButton:
    kwargs = {"text": btn.text, "style": style}
    if getattr(btn, "url", None):
        kwargs["url"] = btn.url
    if getattr(btn, "callback_data", None):
        kwargs["callback_data"] = btn.callback_data
    if getattr(btn, "copy_text", None):
        kwargs["copy_text"] = btn.copy_text
    if getattr(btn, "web_app", None):
        kwargs["web_app"] = btn.web_app
    if getattr(btn, "switch_inline_query", None) is not None:
        kwargs["switch_inline_query"] = btn.switch_inline_query
    if getattr(btn, "switch_inline_query_current_chat", None) is not None:
        kwargs["switch_inline_query_current_chat"] = btn.switch_inline_query_current_chat
    return types.InlineKeyboardButton(**kwargs)


def recolor_markup(
    markup: types.InlineKeyboardMarkup,
    step: int = 1,
) -> types.InlineKeyboardMarkup:
    """Shift every button's ButtonStyle forward in the (primary -> success -> danger) cycle."""
    rows = getattr(markup, "inline_keyboard", None) or []
    new_rows = []
    for row in rows:
        new_row = []
        for btn in row:
            cur_st = _style_str(getattr(btn, "style", None))
            cur_idx = STYLE_NAMES.index(cur_st)
            next_style = AUTO_STYLES[(cur_idx + step) % len(AUTO_STYLES)]
            new_row.append(_clone_button(btn, next_style))
        new_rows.append(new_row)
    return types.InlineKeyboardMarkup(new_rows)


def stop_color_pulse(chat_id: int, message_id: int) -> None:
    task = _PULSE_TASKS.pop((chat_id, message_id), None)
    if task and not task.done():
        task.cancel()


def pulse_colors(
    chat_id: int,
    message_id: int,
    markup: types.InlineKeyboardMarkup,
    pulses: int = 12,
    interval: float = 3.5,
) -> None:
    """Live background auto-color changer for interactive cards & player controls."""
    if not chat_id or not message_id or not markup:
        return
    stop_color_pulse(chat_id, message_id)
    token = bot_token()

    async def _runner():
        current = markup
        try:
            for _ in range(pulses):
                await asyncio.sleep(interval)
                current = recolor_markup(current, step=1)
                edited = False
                if token:
                    try:
                        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                            async with session.post(
                                f"https://api.telegram.org/bot{token}/editMessageReplyMarkup",
                                json={
                                    "chat_id": chat_id,
                                    "message_id": message_id,
                                    "reply_markup": markup_to_botapi_dict(current),
                                },
                            ) as resp:
                                res = await resp.json(content_type=None)
                                if res.get("ok"):
                                    edited = True
                                elif "message is not modified" in str(res.get("description", "")).lower():
                                    edited = True
                    except Exception:
                        edited = False
                if not edited:
                    try:
                        await app.edit_message_reply_markup(
                            chat_id=chat_id,
                            message_id=message_id,
                            reply_markup=current,
                        )
                    except errors.FloodWait as fw:
                        await asyncio.sleep(fw.value + 1)
                    except errors.MessageNotModified:
                        continue
                    except Exception:
                        break
        except asyncio.CancelledError:
            pass
        finally:
            _PULSE_TASKS.pop((chat_id, message_id), None)

    try:
        loop = asyncio.get_running_loop()
        _PULSE_TASKS[(chat_id, message_id)] = loop.create_task(_runner())
    except RuntimeError:
        pass


HELP_GROUPS = [
    ("admins", "Admin", [("promote", None, ()), ("admins", ("reload",), ())]),
    ("auth", "Auth", [("auth", None, ())]),
    ("broadcast", "G-Cast", [("broadcast", None, ())]),
    ("blacklist", "BL-Chat", [("blchat", None, ())]),
    ("ban", "BL-Users", [("bluser", None, ()), ("ban", None, ()), ("mute", None, ()), ("mass", None, ("unpinall",))]),
    ("play", "C-Play", [("play", None, ())]),
    ("extra", "G-Ban", [("gban", None, ()), ("info", None, ()), ("link", None, ()), ("assistant", None, ()), ("autoleave", None, ())]),
    ("loop", "Loop", [("loop", None, ())]),
    ("active", "Log", [("active", None, ()), ("logs", None, ())]),
    (
        "control",
        "Control",
        [
            ("pause", None, ()),
            ("resume", None, ()),
            ("skip", None, ()),
            ("stop", None, ()),
            ("autoplay", None, ()),
            ("playmode", None, ()),
        ],
    ),
    ("seek", "Seek", [("seek", None, ())]),
    ("shuffle", "Shuffle", [("shuffle", None, ())]),
    ("queue", "Queue", [("queue", ("queue",), ())]),
    (
        "group",
        "Group",
        [
            ("group", None, ("admins",)),
            ("pin", ("unpinall",), ()),
            ("welcome", None, ()),
            ("bots", None, ()),
        ],
    ),
    ("clean", "Clean", [("clean", None, ())]),
    ("sticker", "Sticker", [("sticker", None, ())]),
    ("tag", "Tag", [("tag", None, ())]),
    ("ping", "Ping", [("ping", None, ("sudolist",)), ("stats", None, ()), ("misc", ("alive",), ())]),
    (
        "sudo",
        "Sudo",
        [
            ("sudo", ("addsudo", "rmsudo"), ()),
            ("ping", ("sudolist",), ()),
            ("maintenance", None, ()),
            ("eval", None, ()),
        ],
    ),
    ("restart", "Restart", [("restart", None, ()), ("leave", None, ())]),
]


def _html_btn(text: str, **kwargs):
    """HTML & Custom Emoji Button Helper with Auto Colour Styling for MGBKINGS."""
    clean_text = re.sub(r"<[^>]+>", "", str(text))
    if "style" not in kwargs or kwargs["style"] is None:
        kwargs["style"] = next_color()
    return types.InlineKeyboardButton(text=clean_text, **kwargs)


class Inline:
    def __init__(self):
        self.ikm = types.InlineKeyboardMarkup
        self.ikb = _html_btn

    def cancel_dl(self, text) -> types.InlineKeyboardMarkup:
        return self.ikm(
            [
                [
                    self.ikb(
                        text=f"✕  {text}",
                        callback_data="cancel_dl",
                        style=ButtonStyle.DANGER,
                    )
                ]
            ]
        )

    def action_markup(self, chat_id: int = 0) -> types.InlineKeyboardMarkup:
        c1, c2 = random_color_ring(2)
        return self.ikm(
            [
                [
                    self.ikb(text="Commands", callback_data="help", style=c1),
                    self.ikb(text="Close", callback_data=f"controls close {chat_id}", style=c2),
                ]
            ]
        )

    def controls(
        self,
        chat_id: int,
        status: str = None,
        timer: str = None,
        remove: bool = False,
    ) -> types.InlineKeyboardMarkup:
        keyboard = []
        shift = next(_COLOR_COUNTER) % len(AUTO_STYLES)
        row_styles = [
            AUTO_STYLES[(1 + shift) % 3],
            AUTO_STYLES[(0 + shift) % 3],
            AUTO_STYLES[(1 + shift) % 3],
            AUTO_STYLES[(2 + shift) % 3],
        ]

        if status:
            keyboard.append(
                [
                    self.ikb(
                        text=f"{status}",
                        callback_data=f"controls status {chat_id}",
                        style=row_styles[0],
                    )
                ]
            )
        elif timer:
            keyboard.append(
                [
                    self.ikb(
                        text=f"{timer}",
                        callback_data=f"controls status {chat_id}",
                        style=row_styles[0],
                    )
                ]
            )

        if not remove:
            from MGBKINGS import db as _db

            paused = _db.active_calls.get(chat_id) == 0
            ctrl_style = row_styles[1]
            keyboard.append(
                [
                    self.ikb(text="▷", callback_data=f"controls resume {chat_id}", style=ctrl_style)
                    if paused
                    else self.ikb(text="II", callback_data=f"controls pause {chat_id}", style=ctrl_style),
                    self.ikb(text="‣‣I", callback_data=f"controls skip {chat_id}", style=ctrl_style),
                    self.ikb(text="↻", callback_data=f"controls replay {chat_id}", style=ctrl_style),
                    self.ikb(text="▢", callback_data=f"controls stop {chat_id}", style=ctrl_style),
                ]
            )
            ap_on = chat_id in _db.autoplay_on
            keyboard.append(
                [
                    self.ikb(
                        text="Autoplay: On" if ap_on else "Autoplay: Off",
                        callback_data=f"controls autoplay {chat_id}",
                        style=row_styles[2],
                    ),
                ]
            )
            keyboard.append(
                [
                    self.ikb(
                        text="Close",
                        callback_data=f"controls close {chat_id}",
                        style=row_styles[3],
                    ),
                ]
            )

        return self.ikm(keyboard)

    def help_markup(
        self, _lang: dict, back: bool = False, chat_id: int = 0, page: int = 0
    ) -> types.InlineKeyboardMarkup:
        if back:
            c1, c2 = random_color_ring(2)
            rows = [
                [
                    self.ikb(text="Commands", callback_data="help_main", style=c1),
                    self.ikb(text="Close", callback_data=f"controls close {chat_id}", style=c2),
                ]
            ]
            return self.ikm(rows)

        page_size = 9
        total_pages = max(1, (len(HELP_GROUPS) + page_size - 1) // page_size)
        page = page % total_pages
        chunk = HELP_GROUPS[page * page_size : (page + 1) * page_size]

        shift = next(_COLOR_COUNTER) % len(AUTO_STYLES)
        rows = [
            [
                self.ikb(text="Support™", url=config.SUPPORT_CHAT, style=AUTO_STYLES[(0 + shift) % 3]),
                self.ikb(text="Updates™", url=config.SUPPORT_CHANNEL, style=AUTO_STYLES[(1 + shift) % 3]),
            ]
        ]

        grid_btns = [
            self.ikb(
                text=_label,
                callback_data=f"help_{_key}",
                style=AUTO_STYLES[(idx + shift) % 3],
            )
            for idx, (_key, _label, _) in enumerate(chunk)
        ]
        rows.extend([grid_btns[n : n + 3] for n in range(0, len(grid_btns), 3)])

        if page == 1:
            rows.append(
                [
                    self.ikb(text="🌐 Langs", callback_data="help_langs", style=AUTO_STYLES[(2 + shift) % 3]),
                    self.ikb(text="Home", callback_data="start", style=AUTO_STYLES[(0 + shift) % 3]),
                ]
            )

        prev_page = (page - 1) % total_pages
        next_page = (page + 1) % total_pages
        rows.append(
            [
                self.ikb(text="< •", callback_data=f"help_page_{prev_page}", style=AUTO_STYLES[(0 + shift) % 3]),
                self.ikb(text="• >", callback_data=f"help_page_{next_page}", style=AUTO_STYLES[(1 + shift) % 3]),
            ]
        )
        rows.append(
            [
                self.ikb(text="Exit", callback_data=f"controls close {chat_id}", style=AUTO_STYLES[(2 + shift) % 3])
            ]
        )
        return self.ikm(rows)

    def help_text(self, _lang: dict, category: str):
        cmd = re.compile(r"▸\s*/(\w+)")
        for _key, _label, _srcs in HELP_GROUPS:
            if _key != category:
                continue
            parts, extra = [], []
            for src, only, skip in _srcs:
                lines = (_lang.get(f"help_{src}") or "").replace("<time>", "&lt;time&gt;").split("\n")
                if only:
                    for line in lines:
                        found = cmd.search(line)
                        if found and found.group(1) in only:
                            extra.append(re.sub(r"</?blockquote>", "", line))
                    continue
                kept = []
                for line in lines:
                    found = cmd.search(line)
                    if found and found.group(1) in skip:
                        line = "".join(re.findall(r"</?blockquote>", line))
                        if line == "</blockquote>" and kept:
                            kept[-1] += line
                        continue
                    kept.append(line)
                parts.append("\n".join(kept))
            if extra:
                parts.append("<blockquote>" + "\n".join(extra) + "</blockquote>")
            seen, out = set(), []
            for line in "\n\n".join(p for p in parts if p).split("\n"):
                bare = re.sub(r"</?blockquote>", "", line).strip()
                if bare and "▸" not in bare and "•" not in bare and bare in seen:
                    if line.endswith("</blockquote>") and out:
                        out[-1] += "</blockquote>"
                    continue
                seen.add(bare)
                out.append(line)
            return "\n".join(out) or None
        return None

    def langs_markup(self) -> types.InlineKeyboardMarkup:
        langs = [
            ("🇺🇸 English", "en"),
            ("🇮🇳 हिन्दी", "hi"),
            ("🇮🇳 తెలుగు", "te"),
            ("🇮🇳 भोजपुरी", "bho"),
            ("🇳🇵 नेपाली", "ne"),
            ("🇰🇷 한국어", "ko"),
            ("🇲🇲 မြန်မာ", "my"),
            ("🇮🇩 Bahasa Indonesia", "id"),
            ("🇵🇹 Português", "pt"),
            ("🇸🇦 العربية", "ar"),
            ("🇪🇸 Español", "es"),
            ("🇫🇷 Français", "fr"),
            ("🇷🇺 Русский", "ru"),
            ("🇩🇪 Deutsch", "de"),
            ("🇹🇷 Türkçe", "tr"),
            ("🇧🇩 বাংলা", "bn"),
            ("🇹🇭 ไทย", "th"),
            ("🇻🇳 Tiếng Việt", "vi"),
            ("🇯🇵 日本語", "ja"),
            ("🇨🇳 中文", "zh"),
            ("🇵🇰 اردو", "ur"),
            ("🇮🇷 فارسی", "fa"),
        ]
        palette = random_color_ring(len(langs) + 1)
        rows = []
        for i in range(0, len(langs), 2):
            row = [self.ikb(text=langs[i][0], callback_data=f"setlang_{langs[i][1]}", style=palette[i])]
            if i + 1 < len(langs):
                row.append(self.ikb(text=langs[i + 1][0], callback_data=f"setlang_{langs[i + 1][1]}", style=palette[i + 1]))
            rows.append(row)
        rows.append([self.ikb(text="Commands", callback_data="help_main", style=palette[-1])])
        return self.ikm(rows)

    def ping_markup(self, chat_id: int = 0) -> types.InlineKeyboardMarkup:
        shift = next(_COLOR_COUNTER) % len(AUTO_STYLES)
        return self.ikm(
            [
                [
                    self.ikb(text="Refresh Ping", callback_data="ping_refresh", style=AUTO_STYLES[(0 + shift) % 3]),
                    self.ikb(text="Live Stats", callback_data="ping_stats", style=AUTO_STYLES[(1 + shift) % 3]),
                ],
                [
                    self.ikb(text="Commands", callback_data="help", style=AUTO_STYLES[(0 + shift) % 3]),
                    self.ikb(text="Close", callback_data=f"controls close {chat_id}", style=AUTO_STYLES[(2 + shift) % 3]),
                ],
            ]
        )

    def play_queued(self, chat_id: int, item_id: str, _text: str) -> types.InlineKeyboardMarkup:
        c1, c2, c3, c4, c5 = random_color_ring(5)
        return self.ikm(
            [
                [
                    self.ikb(text="▷", callback_data=f"controls resume {chat_id} {item_id}", style=c1),
                    self.ikb(text="II", callback_data=f"controls pause {chat_id} {item_id}", style=c2),
                    self.ikb(text="↻", callback_data=f"controls replay {chat_id} {item_id}", style=c3),
                    self.ikb(text="‣‣I", callback_data=f"controls skip {chat_id} {item_id}", style=c4),
                    self.ikb(text="▢", callback_data=f"controls stop {chat_id} {item_id}", style=c5),
                ],
            ]
        )

    def queue_markup(self, chat_id: int, _text: str, playing: bool) -> types.InlineKeyboardMarkup:
        _action = "pause" if playing else "resume"
        c1, c2 = random_color_ring(2)
        return self.ikm(
            [
                [
                    self.ikb(text=_text, callback_data=f"controls {_action} {chat_id} q", style=c1),
                    self.ikb(text="Close", callback_data=f"controls close {chat_id}", style=c2),
                ]
            ]
        )

    def settings_markup(
        self, lang: dict, admin_only: bool, force_admin: bool, language: str, chat_id: int
    ) -> types.InlineKeyboardMarkup:
        play_mode_txt = lang["admin_only_txt"] if admin_only else lang["everyone"]
        force_mode_txt = lang["admin_only_txt"] if force_admin else lang["everyone"]
        c1, c2, c3, c4, c5, c6 = random_color_ring(6)
        return self.ikm(
            [
                [
                    self.ikb(text=lang["play_mode"], callback_data=f"controls status {chat_id}", style=c1),
                    self.ikb(text=play_mode_txt, callback_data="playmode", style=c2),
                ],
                [
                    self.ikb(text=lang["force_mode"], callback_data=f"controls status {chat_id}", style=c3),
                    self.ikb(text=force_mode_txt, callback_data="forcemode", style=c4),
                ],
                [
                    self.ikb(text=f"🌐 {language.upper()}", callback_data="help_langs", style=c5),
                    self.ikb(text="Close", callback_data=f"controls close {chat_id}", style=c6),
                ],
            ]
        )

    def start_key(self, lang: dict, private: bool = False) -> types.InlineKeyboardMarkup:
        owner_url = (
            f"tg://openmessage?user_id={config.OWNER_ID}"
            if getattr(config, "OWNER_ID", None)
            else "https://t.me/MGB_NOT_FREE_1"
        )
        shift = next(_COLOR_COUNTER) % len(AUTO_STYLES)
        rows = [
            [
                self.ikb(
                    text="Add Me in your Group",
                    url=f"https://t.me/{app.username}?startgroup=true",
                    style=AUTO_STYLES[(0 + shift) % 3],
                )
            ],
            [
                self.ikb(
                    text="Join Today",
                    url=config.SUPPORT_CHANNEL,
                    style=AUTO_STYLES[(1 + shift) % 3],
                )
            ],
            [
                self.ikb(text="Updates", url=config.SUPPORT_CHANNEL, style=AUTO_STYLES[(2 + shift) % 3]),
                self.ikb(text="Support", url=config.SUPPORT_CHAT, style=AUTO_STYLES[(2 + shift) % 3]),
            ],
            [
                self.ikb(text="Developer", url=owner_url, style=AUTO_STYLES[(0 + shift) % 3]),
                self.ikb(text="Website", url="https://github.com/mgbnotfree-creator/MGBMusic", style=AUTO_STYLES[(0 + shift) % 3]),
            ],
            [
                self.ikb(
                    text="Help & Commands",
                    callback_data="help",
                    style=AUTO_STYLES[(1 + shift) % 3],
                )
            ],
        ]
        return self.ikm(rows)

    def yt_key(self, link: str) -> types.InlineKeyboardMarkup:
        c1, c2 = random_color_ring(2)
        return self.ikm(
            [
                [
                    self.ikb(text="Copy Link", copy_text=link, style=c1),
                    self.ikb(text="Open Link", url=link, style=c2),
                ],
            ]
        )
