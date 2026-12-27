"""Tk keysyms to OpenHarmony API 23 oh_key_code.h values."""
KEY_CODES = {str(i): 2000 + i for i in range(10)}
KEY_CODES.update({chr(97 + i): 2017 + i for i in range(26)})
KEY_CODES.update({f'F{i}': 2089 + i for i in range(1, 13)})
KEY_CODES.update({
    'Up': 2012, 'Down': 2013, 'Left': 2014, 'Right': 2015,
    'comma': 2043, 'period': 2044, 'Alt_L': 2045, 'Alt_R': 2046,
    'Shift_L': 2047, 'Shift_R': 2048, 'Tab': 2049, 'space': 2050,
    'Return': 2054, 'KP_Enter': 2054, 'BackSpace': 2055,
    'grave': 2056, 'minus': 2057, 'equal': 2058, 'bracketleft': 2059,
    'bracketright': 2060, 'backslash': 2061, 'semicolon': 2062,
    'apostrophe': 2063, 'slash': 2064, 'Escape': 2070,
    'Delete': 2071, 'Control_L': 2072, 'Control_R': 2073,
    'Caps_Lock': 2074, 'Scroll_Lock': 2075, 'Super_L': 2076, 'Super_R': 2077,
    'Home': 2081, 'End': 2082, 'Insert': 2083,
    'Prior': 2068, 'Next': 2069,
})
SHIFTED = dict(zip('!@#$%^&*()_+{}|:"<>?~', '1234567890-=[]\\;\',./`'))
PUNCTUATION = {'-': 'minus', '=': 'equal', '[': 'bracketleft', ']': 'bracketright',
               '\\': 'backslash', ';': 'semicolon', "'": 'apostrophe', ',': 'comma',
               '.': 'period', '/': 'slash', '`': 'grave'}


def key_code(event):
    symbol = event.keysym
    code = KEY_CODES.get(symbol)
    if code is not None:
        return code
    if len(symbol) == 1:
        return KEY_CODES.get(symbol.lower())
    char = getattr(event, 'char', '')
    if char in SHIFTED:
        char = SHIFTED[char]
    if char:
        return KEY_CODES.get(PUNCTUATION.get(char, char.lower()))
    return None
