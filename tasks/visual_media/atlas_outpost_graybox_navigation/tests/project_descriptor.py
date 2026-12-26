"""Read Godot 4 project settings as data, without applying settings or creating objects."""

import re


TOKEN = re.compile(r'\s+|;[^\n]*|[&^]?"(?:[^"\\]|\\.)*"|'
                   r'[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|'
                   r'[A-Za-z_]\w*|[][(){},:]', re.DOTALL)
ARITY = {'Vector2': 2, 'Vector2i': 2, 'Vector3': 3, 'Vector3i': 3, 'Vector4': 4,
         'Vector4i': 4, 'Color': 4, 'Rect2': 4, 'Rect2i': 4, 'Plane': 4, 'Quaternion': 4,
         'Transform2D': 6, 'AABB': 6, 'Basis': 9, 'Transform3D': 12, 'Projection': 16}
PACKED = {'Byte', 'Int32', 'Int64', 'Float32', 'Float64', 'Vector2', 'Vector3', 'Vector4', 'Color', 'String'}


class Settings:
    def __init__(self, text):
        self.text = text
        self.offset = 0

    def token(self, expected=None):
        while match := TOKEN.match(self.text, self.offset):
            self.offset = match.end()
            word = match.group()
            if word.isspace() or word.startswith(';'):
                continue
            if expected is not None and word != expected:
                raise ValueError(f'expected {expected}')
            return word
        raise ValueError('invalid or missing setting value')

    def values(self, end, pairs=False):
        items = []
        while (word := self.token()) != end:
            items.append(self.value(word))
            if pairs:
                self.token(':')
                self.value(self.token())
            separator = self.token()
            if separator == end:
                break
            if separator != ',':
                raise ValueError('expected comma')
        return items

    def value(self, word):
        if word.startswith(('"', '&"', '^"')):
            return word[word.index('"') + 1:-1]
        if word in ('true', 'false', 'null'):
            return {'true': True, 'false': False, 'null': None}[word]
        if word[0] in '+-.0123456789':
            return int(word) if re.fullmatch(r'[+-]?\d+', word) else float(word)
        if word == '[':
            return self.values(']')
        if word == '{':
            self.values('}', pairs=True)
            return {}
        self.token('(')
        if word == 'Object':
            if not re.fullmatch(r'InputEvent\w+', self.token()):
                raise ValueError('unsupported object setting')
            self.token(',')
            self.values(')', pairs=True)
            return None
        items = self.values(')')
        if word in ARITY and len(items) == ARITY[word] and all(type(v) in (int, float) for v in items):
            return tuple(items)
        if word in ('NodePath', 'StringName') and len(items) == 1 and isinstance(items[0], str):
            return items[0]
        packed = re.fullmatch(r'Packed(\w+)Array', word)
        if packed and packed[1] in PACKED:
            types = (str,) if packed[1] == 'String' else (int, float)
            if all(type(item) in types for item in items) and len(items) % ARITY.get(packed[1], 1) == 0:
                return items
        raise ValueError('invalid or unsupported variant constructor')

    def read(self):
        section = ''
        settings = {}
        while self.offset < len(self.text):
            line_end = self.text.find('\n', self.offset)
            line = self.text[self.offset:line_end].strip()
            if line and not line.startswith(';'):
                header = re.fullmatch(r'\[([^\[\]]+)\]\s*(?:;.*)?', line)
                if header:
                    section = header[1] + '/'
                else:
                    key, assignment, _ = line.partition('=')
                    if not assignment or not re.fullmatch(r'[^\s;"\[\]]+|"[^"]+"', key.strip()):
                        raise ValueError('expected a section or setting')
                    self.offset = self.text.index('=', self.offset) + 1
                    settings[section + key.strip().strip('"')] = self.value(self.token())
                    line_end = self.text.find('\n', self.offset)
                    trailing = self.text[self.offset:line_end].strip()
                    if trailing and not trailing.startswith(';'):
                        raise ValueError('trailing characters after value')
            self.offset = line_end + 1
        return settings


def validate_project(path):
    try:
        text = path.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError):
        return False, 'project.godot is not readable UTF-8'
    if '\0' in text:
        return False, 'NUL in project.godot'
    parser = Settings(text + '\n')
    try:
        settings = parser.read()
    except (ValueError, RecursionError) as exc:
        line = text.count('\n', 0, parser.offset) + 1
        return False, f'project.godot near line {line}: {exc}'
    version = settings.get('config_version')
    if type(version) is not int or version != 5:
        return False, 'expected Godot 4 config_version=5'
    features = settings.get('application/config/features', [])
    if not isinstance(features, list) or not all(isinstance(item, str) for item in features):
        return False, 'invalid application/config/features'
    for feature in features:
        if re.fullmatch(r'\d+\.\d+', feature) and tuple(map(int, feature.split('.'))) > (4, 6):
            return False, 'project requests a newer engine than Godot 4.6'
    for key in ('application/config/name', 'application/run/main_scene'):
        if key in settings and not isinstance(settings[key], str):
            return False, f'expected a string for {key}'
    return True, 'Godot 4 settings parsed without applying them'
