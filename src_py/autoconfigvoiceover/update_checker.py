# coding=utf-8
"""检查新版本：GitHub release / wotbox 页面。"""

import json
import re
import sys

import BigWorld

from ._metadata import MOD_VERSION
from .logger import Logger

if sys.version_info[0] >= 3:
    basestring = str
    unicode = str

logger = Logger('UpdateChecker')

_GITHUB_API = ('https://api.github.com/repos/25304-Oxygen/wot-autoconfig-voiceover/releases/latest')
_WOTBOX_URL = 'http://wotbox.ouj.com/pluginDetail2021.php?vId=0&pId=578'
_TIMEOUT = 4.0
_TOTAL_TIMEOUT = 9.0
_VERSION_RE = re.compile(r'(\d+(?:\.\d+)*)')
_WOTBOX_RE = re.compile(u'语音包管理插件\\s*v\\s*([0-9]+(?:\\.[0-9]+)*)')

_pending = False
_finished = False
_timer = None
_session = None


def _version(text):
    found = _VERSION_RE.search(text or '')
    if not found:
        return None
    return tuple(int(part) for part in found.group(1).split('.'))


def _current_version():
    return _version(MOD_VERSION) or ()


def _is_newer(remote, current):
    size = max(len(remote), len(current))
    return (remote + (0,) * (size - len(remote)) >
            current + (0,) * (size - len(current)))


def _fetch(url, callback):
    headers = {'User-Agent': 'ACV-UpdateChecker', 'Accept': 'application/vnd.github+json'}
    try:
        BigWorld.fetchURL(url, callback, headers, _TIMEOUT)
    except Exception:
        logger.exception('请求失败: %s', url)
        callback(None)


def _parse_github(response):
    if response is None or response.responseCode != 200:
        return None
    try:
        data = json.loads(response.body)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    version = _version(data.get('tag_name'))
    url = data.get('html_url')
    if version is None or not url:
        return None
    return version, url


def _parse_wotbox(response):
    if response is None or response.responseCode != 200:
        return None
    body = response.body
    if not isinstance(body, (basestring, bytes)):
        return None
    if not isinstance(body, unicode):
        body = body.decode('utf-8', 'ignore')
    found = _WOTBOX_RE.search(body)
    if not found:
        return None
    version = _version(found.group(1))
    if version is None:
        return None
    return version, _WOTBOX_URL


def _build_update_line(info):
    version, url = info
    from . import l10n
    link = '<a href="event:CUSTOM_EVENT_OPEN_URL:%s">v%s</a>' % (
        url, '.'.join(str(x) for x in version))
    return l10n.text('notify/update_available', link)


def _finish(info, args):
    global _finished, _pending, _timer
    if _finished:
        return
    _finished = True
    _pending = False
    if _timer is not None:
        try:
            BigWorld.cancelCallback(_timer)
        except Exception:
            pass
        _timer = None
    # 账号已切换：放弃旧会话结果，允许新会话重新检查
    if _session is not None and BigWorld.player() is not _session:
        _finished = False
        return
    try:
        from .notifier import send_welcome
        send_welcome(*args, update_line=_build_update_line(info) if info else None)
    except Exception:
        logger.exception('发送欢迎消息失败')


def _finish_if_newer(info, args):
    if info and _is_newer(info[0], _current_version()):
        _finish(info, args)
    else:
        _finish(None, args)


def _on_github(response, args):
    if _finished:
        return
    info = _parse_github(response)
    if info is not None:
        _finish_if_newer(info, args)
        return
    _fetch(_WOTBOX_URL, lambda r: _on_wotbox(r, args))


def _on_wotbox(response, args):
    if _finished:
        return
    _finish_if_newer(_parse_wotbox(response), args)


def check_and_welcome(mods_list_available, hotkey, hotkey_enabled):
    """检查更新后发送登录欢迎消息；结果只影响消息末尾的更新提示。"""
    global _pending, _timer, _session
    if _pending or _finished:
        return
    _pending = True
    _session = BigWorld.player()
    args = (mods_list_available, hotkey, hotkey_enabled)
    _timer = BigWorld.callback(_TOTAL_TIMEOUT, lambda: _finish(None, args))
    _fetch(_GITHUB_API, lambda r: _on_github(r, args))
