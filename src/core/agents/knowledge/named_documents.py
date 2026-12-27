"""Which documents a question names, so a similar document cannot take their place in the search."""

import math
import re
import unicodedata

# A phrase shared by more documents than this names a kind of document, not a document.
MOST_NAMED = 3


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return re.findall(r"[a-z0-9]+", "".join(char for char in plain if not unicodedata.combining(char)))


def _is_code(word: str) -> bool:
    return len(word) >= 5 and word.isalnum() and not word.isalpha() and not word.isdigit()


def _found(title: list[str], question: list[str]) -> set[str]:
    """Title words the question contains; short words count only beside their neighbour ("can tho", not "can")."""
    pairs, initials = set(zip(question, question[1:])), "".join(word[0] for word in question)
    found = {word for word in title if word in question and (len(word) >= 4 or _is_code(word))}
    for pair in zip(title, title[1:]):
        if pair in pairs:
            found.update(pair)
    # "sct" in a file name is "Sở Công Thương" in a question.
    return found | {word for word in title if len(word) >= 3 and word.isalpha() and (word in question or word in initials)
                    and not set(word) & set("aeiou") - {word[0]}}


def named_documents(question: str, titles: dict[str, str]) -> list[str]:
    """IDs of the documents (id -> title) that the question names; empty when it names none clearly."""
    words = {key: [word for word in _words(title) if word != "test"] for key, title in titles.items()}
    asked = _words(question)
    named = []
    for key, title in words.items():
        found = _found(title, asked)
        same = [other for other in words.values() if found <= set(other)]
        if not found or len(same) > MOST_NAMED:
            continue
        weight = {word: math.log(1 + len(words) / sum(word in other for other in words.values())) for word in title}
        share = sum(weight[word] for word in found) / sum(weight.values())
        if any(map(_is_code, found)) or (len(found) >= 3 and share >= 0.55):
            named.append(key)
    return named if len(named) <= MOST_NAMED else []
