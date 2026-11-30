# ==========================================================
# Copyright (c) 2026 MGBKINGS
# All Rights Reserved.
#
# Project      : MGBKINGS API Telegram Music Bot
# Powered By   : MGB NOT FREE CODER (@MGB_NOT_FREE)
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
from ._admins import admin_check, can_manage_vc, is_admin, reload_admins, can_manage_vc_channel
from ._dataclass import Media, Track
from ._exec import format_exception, meval
from ._inline import Inline
from ._queue import Queue
from ._thumbnails import Thumbnail
from ._utilities import Utilities

buttons = Inline()
thumb = Thumbnail()
utils = Utilities()
