"""Reads the texts that the game shows, such as "Killed by %s", and puts changed ones back.

A list of texts (a 'unic' tag) holds only places in the map's tables, one table per language. src/menus_and_screens/
text/localized_string_tables.cpp reads them: references of (word, offset) and the texts as UTF-8 after one another.
The globals tag ('matg') says where the tables stand in the file. Start at texts_of and put_texts.
"""
import struct

LANGUAGES = ['english', 'japanese', 'german', 'french', 'spanish', 'italian', 'korean', 'chinese', 'portuguese']
TABLES_AT = 0x188  # s_string_table_globals::tables in the globals tag
TABLE = struct.Struct('<8x4I4x')  # the count of references, the length of the texts, and the places of both
RANGES_AT = 0x10  # s_unicode_string_list::languages
LONGEST = 255  # k_localized_text_capacity without the zero at the end
SECTOR = 0x200


class TextError(Exception):
    """A text that cannot be read or written. The text says why."""


class Table:
    """The texts of one language: references [[word number, offset]] and the bytes of the texts."""

    def __init__(self, data, globals_tag, language):
        self.at = globals_tag.place + TABLES_AT + language * TABLE.size
        count, length, references_at, texts_at = TABLE.unpack_from(data, self.at)
        if references_at + 8 * count > len(data) or texts_at + length > len(data):
            raise TextError(f'the {LANGUAGES[language]} texts do not fit into the file')
        self.references = [list(struct.unpack_from('<Ii', data, references_at + 8 * i)) for i in range(count)]
        self.copies = [(references_at, 8 * count), (texts_at, length)]  # the places of both in the original map
        self.texts, self.changed = bytearray(data[texts_at:texts_at + length]), False

    def text(self, number):
        start = self.references[number][1]
        end = self.texts.find(b'\0', start) if 0 <= start < len(self.texts) else -1
        # A few of the game's own texts were cut in the middle of a character.
        return self.texts[start:end].decode('utf-8', 'backslashreplace') if end >= 0 else ''

    def change(self, number, text):
        self.references[number][1] = len(self.texts)
        self.texts += text.encode('utf-8') + b'\0'
        self.changed = True

    def put(self, data):
        """Add the table to the end of the map. The game reads whole sectors. Return the copies, as NewRoom.copies."""
        places = []
        for part in (b''.join(struct.pack('<Ii', *r) for r in self.references), bytes(self.texts)):
            data += bytes(-len(data) % SECTOR)
            places.append(len(data))
            data += part
        data += bytes(-len(data) % SECTOR)
        struct.pack_into('<4I', data, self.at + 8, len(self.references), len(self.texts), *places)
        return [(place, original, size) for place, (original, size) in zip(places, self.copies)]


def tables_of(data, found):
    """Return the table of each language, or an empty list if the map has no globals tag with them."""
    for tag in found.tags:
        if tag.group == 'matg' and tag.place is not None and \
                tag.size >= TABLES_AT + TABLE.size * len(LANGUAGES):
            return [Table(data, tag, i) for i in range(len(LANGUAGES))]
    return []


def _places(data, found, tables, tag):
    """Yield (word, language, number in the language's table) for every text of a list."""
    if tag.size < RANGES_AT + 4 * len(LANGUAGES):
        raise TextError(f'the list {tag.name} is too short')
    for language, table in enumerate(tables):
        first, count = struct.unpack_from('<2h', data, tag.place + RANGES_AT + 4 * language)
        for number in range(first, first + count):
            if 0 <= number < len(table.references):
                word = table.references[number][0]
                yield found.words.get(word, f'unknown word {word:#010x}'), LANGUAGES[language], number


def texts_of(data, found, tables, tag):
    """Return {word: {language: text}} for a list of texts."""
    texts = {}
    for word, language, number in _places(data, found, tables, tag):
        # The game takes the first text of a word.
        texts.setdefault(word, {}).setdefault(language, tables[LANGUAGES.index(language)].text(number))
    return texts


def change_texts(data, found, tables, tag, wanted):
    """Put the texts that differ into the tables. Return [(field, old text, new text)]."""
    old, changes = texts_of(data, found, tables, tag), []
    numbers = {}
    for word, language, number in _places(data, found, tables, tag):
        numbers.setdefault((word, language), number)
    if not isinstance(wanted, dict) or any(not isinstance(texts, dict) for texts in wanted.values()):
        raise TextError('expected a list of languages for each word')
    for word, texts in wanted.items():
        for language, text in texts.items():
            if (word, language) not in numbers:
                raise TextError(f'{word}.{language}: the map has no such text, and this tool cannot add texts yet')
            if text == old[word][language]:
                continue
            if not isinstance(text, str) or '\0' in text:
                raise TextError(f'{word}.{language}: {text!r} is no text')
            if len(text.encode('utf-16-le', 'replace')) // 2 > LONGEST:
                raise TextError(f'{word}.{language}: the game shows at most {LONGEST} characters')
            try:
                tables[LANGUAGES.index(language)].change(numbers[word, language], text)
            except UnicodeEncodeError:
                raise TextError(f'{word}.{language}: {text!r} is no text') from None
            changes.append((f'{word}.{language}', old[word][language], text))
    return changes


def put_texts(data, tables):
    """Put the changed tables into the map. Return the copies of original bytes in them, as NewRoom.copies."""
    return [copy for table in tables if table.changed for copy in table.put(data)]
