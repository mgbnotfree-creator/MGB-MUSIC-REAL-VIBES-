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
import html
import itertools
import os
import random
import re

import aiohttp
from pyrogram import errors, types
from pyrogram.enums import ButtonStyle

from MGBKINGS import app, config, lang

AUTO_STYLES = (
    ButtonStyle.PRIMARY,
    ButtonStyle.SUCCESS,
    ButtonStyle.DANGER,
)

STYLE_NAMES = ("primary", "success", "danger")

_COLOR_COUNTER = itertools.count(0)
_PULSE_TASKS: dict[tuple[int, int], asyncio.Task] = {}


def next_color(offset: int = 0) -> ButtonStyle:
    """Return a rotating ButtonStyle (Blue / Green / Red) for auto color change."""
    idx = (next(_COLOR_COUNTER) + offset) % len(AUTO_STYLES)
    return AUTO_STYLES[idx]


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


def markup_to_tg_html(markup) -> str:
    """Convert InlineKeyboardMarkup into <tg-button-row><tg-button style=...> HTML."""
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
        btns_html = []
        for btn in row:
            if isinstance(btn, dict):
                text = html.escape(str(btn.get("text", "")))
                url = btn.get("url")
                cb = btn.get("callback_data")
                style = _style_str(btn.get("style"))
            else:
                text = html.escape(str(getattr(btn, "text", "")))
                url = getattr(btn, "url", None)
                cb = getattr(btn, "callback_data", None)
                style = _style_str(getattr(btn, "style", None))

            if url:
                btns_html.append(
                    f'<tg-button type="url" style="{style}" url="{html.escape(str(url))}">{text}</tg-button>'
                )
            elif cb:
                btns_html.append(
                    f'<tg-button type="callback" style="{style}" data="{html.escape(str(cb))}">{text}</tg-button>'
                )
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
    for r_idx, row in enumerate(rows):
        new_row = []
        for c_idx, btn in enumerate(row):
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
    pulses: int = 8,
    interval: float = 3.0,
) -> None:
    """Live background auto-color changer for interactive cards & player controls."""
    if not chat_id or not message_id or not markup:
        return
    stop_color_pulse(chat_id, message_id)

    async def _runner():
        current = markup
        try:
            for _ in range(pulses):
                await asyncio.sleep(interval)
                current = recolor_markup(current, step=1)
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
    # Page 1 (9 categories matching video_1)
    ("admins", "Admin", [("promote", None, ()), ("admins", ("reload",), ())]),
    ("auth", "Auth", [("auth", None, ())]),
    ("broadcast", "G-Cast", [("broadcast", None, ())]),
    ("blacklist", "BL-Chat", [("blchat", None, ())]),
    ("ban", "BL-Users", [("bluser", None, ()), ("ban", None, ()), ("mute", None, ()), ("mass", None, ("unpinall",))]),
    ("play", "C-Play", [("play", None, ())]),
    ("extra", "G-Ban", [("gban", None, ()), ("info", None, ()), ("link", None, ()), ("assistant", None, ()), ("autoleave", None, ())]),
    ("loop", "Loop", [("loop", None, ())]),
    ("active", "Log", [("active", None, ()), ("logs", None, ())]),
    # Page 2 (remaining categories)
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
        """Compact [ Commands ] [ Close ] action row with auto-changing colors."""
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
        """Now Playing player controls matching video_2 with live Auto Colour Change."""
        keyboard = []
        shift = next(_COLOR_COUNTER) % len(AUTO_STYLES)
        row_styles = [
            AUTO_STYLES[(1 + shift) % 3],  # Timer bar: Green -> Red -> Blue
            AUTO_STYLES[(0 + shift) % 3],  # Playback 4 buttons: Blue -> Green -> Red
            AUTO_STYLES[(1 + shift) % 3],  # Autoplay row: Green -> Red -> Blue
            AUTO_STYLES[(2 + shift) % 3],  # Close row: Red -> Blue -> Green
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
        """Paginated Help Menu matching video_1 with Support™/Updates™, < • / • >, and Exit."""
        if back:
            c1, c2 = random_color_ring(2)
            rows = [
                [
                    self.ikb(
                        text="Commands",
                        callback_data="help_main",
                        style=c1,
                    ),
                    self.ikb(
                        text="Close",
                        callback_data=f"controls close {chat_id}",
                        style=c2,
                    ),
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
                self.ikb(
                    text="Support™",
                    url=config.SUPPORT_CHAT,
                    style=AUTO_STYLES[(0 + shift) % 3],
                ),
                self.ikb(
                    text="Updates™",
                    url=config.SUPPORT_CHANNEL,
                    style=AUTO_STYLES[(1 + shift) % 3],
                ),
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
                    self.ikb(
                        text="🌐 Langs",
                        callback_data="help_langs",
                        style=AUTO_STYLES[(2 + shift) % 3],
                    ),
                    self.ikb(
                        text="Home",
                        callback_data="start",
                        style=AUTO_STYLES[(0 + shift) % 3],
                    ),
                ]
            )

        prev_page = (page - 1) % total_pages
        next_page = (page + 1) % total_pages
        rows.append(
            [
                self.ikb(
                    text="< •",
                    callback_data=f"help_page_{prev_page}",
                    style=AUTO_STYLES[(0 + shift) % 3],
                ),
                self.ikb(
                    text="• >",
                    callback_data=f"help_page_{next_page}",
                    style=AUTO_STYLES[(1 + shift) % 3],
                ),
            ]
        )
        rows.append(
            [
                self.ikb(
                    text="Exit",
                    callback_data=f"controls close {chat_id}",
                    style=AUTO_STYLES[(2 + shift) % 3],
                )
            ]
        )
        return self.ikm(rows)

    def help_text(self, _lang: dict, category: str):
        """Merged text for a group; every command is listed under one group only."""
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
                    self.ikb(
                        text="Refresh Ping",
                        callback_data="ping_refresh",
                        style=AUTO_STYLES[(0 + shift) % 3],
                    ),
                    self.ikb(
                        text="Live Stats",
                        callback_data="ping_stats",
                        style=AUTO_STYLES[(1 + shift) % 3],
                    ),
                ],
                [
                    self.ikb(
                        text="Commands",
                        callback_data="help",
                        style=AUTO_STYLES[(0 + shift) % 3],
                    ),
                    self.ikb(
                        text="Close",
                        callback_data=f"controls close {chat_id}",
                        style=AUTO_STYLES[(2 + shift) % 3],
                    ),
                ],
            ]
        )

    def play_queued(
        self, chat_id: int, item_id: str, _text: str
    ) -> types.InlineKeyboardMarkup:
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

    def queue_markup(
        self, chat_id: int, _text: str, playing: bool
    ) -> types.InlineKeyboardMarkup:
        _action = "pause" if playing else "resume"
        c1, c2 = random_color_ring(2)
        return self.ikm(
            [
                [
                    self.ikb(
                        text=_text,
                        callback_data=f"controls {_action} {chat_id} q",
                        style=c1,
                    ),
                    self.ikb(
                        text="Close",
                        callback_data=f"controls close {chat_id}",
                        style=c2,
                    ),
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

    def start_key(
        self, lang: dict, private: bool = False
    ) -> types.InlineKeyboardMarkup:
        """Start buttons matching video_1: Add Me, Join Today, Updates/Support, Developer/Website, Help & Commands."""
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
