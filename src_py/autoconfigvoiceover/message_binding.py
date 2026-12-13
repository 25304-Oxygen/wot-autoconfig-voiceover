# coding=utf-8
"""战斗消息声音绑定：加载面板 XML 时记录代码名→i18n key，文本显示时匹配 cmd 规则。"""

import re

from .logger import Logger
from .utils import override, to_utf8

logger = Logger('MessageBinding')

_I18N_REF = re.compile(r'_\(([^)]+)\)')
_BINDABLE = ('player_messages', 'vehicle_messages', 'player_errors')

_maps = {}
_reader = None
_fading = None
_originals = {}
_installed = False


def _extract_key(text):
    if not text:
        return None
    found = _I18N_REF.search(text)
    if found is None:
        return None
    key = found.group(1)
    if not key.startswith('#'):
        return None
    if key[1:].split(':', 1)[-1].split('/', 1)[0] not in _BINDABLE:
        return None
    return to_utf8(key)


def _load_panel(path):
    if path in _maps:
        return
    _maps[path] = {}
    try:
        import resource_helper
        ctx, root = resource_helper.getRoot(path)
        if root is None:
            return
        ctx, section = resource_helper.getSubSection(ctx, root, 'messages', safe=True)
        if section is None:
            return
        panel = _maps[path]
        for xmlCtx, sub in resource_helper.getIterator(ctx, section):
            try:
                item = resource_helper.readItem(xmlCtx, sub, 'message')
                value = item.value
                key = _extract_key(value[0] if isinstance(value, (list, tuple)) else value)
            except Exception:
                continue
            if key:
                panel[to_utf8(item.name)] = key
        logger.debug('消息映射已加载: %s (%d 条)', path, len(panel))
    except Exception:
        logger.exception('加载消息映射失败: %s', path)


def _resolve_i18n_key(panel, key, postfix):
    messages = getattr(panel, '_messages', None)
    if not isinstance(messages, dict) or not key:
        return None
    if postfix:
        ext = '{0}_{1}'.format(key, postfix)
        if ext in messages:
            name = ext
        elif key in messages:
            name = key
        else:
            return None
    elif key in messages:
        name = key
    else:
        return None
    path = getattr(panel, '_FadingMessages__settingsFilePath', None)
    return _maps.get(path, {}).get(to_utf8(name))


def _new_readXML(original_func, path):
    result = original_func(path)
    _load_panel(path)
    return result


def _new_showMessage(original_func, self, key, args=None, extra=None, postfix=''):
    i18n_key = None
    try:
        i18n_key = _resolve_i18n_key(self, key, postfix)
    except Exception:
        logger.exception('解析消息 key 失败')

    result = original_func(self, key, args, extra, postfix)

    if i18n_key:
        try:
            from .sound import g_binding_engine
            g_binding_engine.on_message(i18n_key)
        except Exception:
            logger.exception('触发消息绑定失败')
    return result


def init():
    global _reader, _fading, _installed
    if _installed:
        return
    try:
        from gui.doc_loaders import messages_panel_reader
        from gui.Scaleform.daapi.view.battle.shared.messages.fading_messages import FadingMessages
    except ImportError:
        logger.info('消息绑定依赖不可用，跳过')
        return

    _originals['readXML'] = messages_panel_reader.readXML
    _originals['showMessage'] = FadingMessages.showMessage
    override(messages_panel_reader, 'readXML')(_new_readXML)
    override(FadingMessages, 'showMessage')(_new_showMessage)
    _reader = messages_panel_reader
    _fading = FadingMessages
    _installed = True
    logger.debug('消息绑定钩子已安装')


def fini():
    global _reader, _fading, _installed
    if not _installed:
        return
    try:
        if _reader is not None and 'readXML' in _originals:
            _reader.readXML = _originals.pop('readXML')
        if _fading is not None and 'showMessage' in _originals:
            _fading.showMessage = _originals.pop('showMessage')
    except Exception:
        logger.exception('卸载消息绑定钩子失败')
    _maps.clear()
    _reader = None
    _fading = None
    _installed = False
