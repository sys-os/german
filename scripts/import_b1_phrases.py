#!/usr/bin/env python3
"""Convert the user-supplied B1 verb families Anki deck to vocabulary cards."""

import argparse
import html
import json
import re
import sqlite3
import tempfile
import zipfile
from pathlib import Path


FIELD_SEPARATOR = "\x1f"
BREAK_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
NUMBER_RE = re.compile(r"^\d+\.\s*")


def clean_line(value):
    return " ".join(html.unescape(TAG_RE.sub("", value)).replace("\xa0", " ").split())


def parse_back(raw_back):
    lines = [clean_line(line) for line in BREAK_RE.split(raw_back)]
    lines = [line for line in lines if line]
    if not lines or " - " not in lines[0]:
        raise ValueError(f"Cannot find the English gloss in: {lines[:1]}")

    meaning = lines[0].split(" - ", 1)[1]
    details = {"relatedForms": [], "collocations": [], "examples": []}
    section = "relatedForms"
    for line in lines[1:]:
        label = line.rstrip(":").casefold()
        if label == "grammar & collocations":
            section = "collocations"
        elif label == "examples":
            section = "examples"
        else:
            details[section].append(NUMBER_RE.sub("", line).removeprefix("• "))
    return meaning, details


def read_cards(database_path):
    connection = sqlite3.connect(database_path)
    try:
        rows = connection.execute("SELECT id, guid, flds FROM notes ORDER BY id").fetchall()
    finally:
        connection.close()

    cards = []
    for index, (note_id, _guid, raw_fields) in enumerate(rows):
        front, back = raw_fields.split(FIELD_SEPARATOR)
        question = clean_line(front)
        meaning, details = parse_back(back)
        if not question or not meaning:
            raise ValueError(f"Card {note_id} has an empty front or meaning")
        answers = list(dict.fromkeys(part.strip() for part in meaning.split(", ") if part.strip()))
        cards.append({
            "id": f"b1-phrase-{note_id}",
            "question": question,
            "answer": answers,
            "meaning": meaning,
            "b1PhraseDeck": True,
            "b1PhraseDetails": details,
            "sourceOrder": index,
        })
    return cards


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apkg", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/b1_phrases.json"))
    args = parser.parse_args()

    with zipfile.ZipFile(args.apkg) as archive, tempfile.TemporaryDirectory() as temp_dir:
        collection_name = next(
            (name for name in ("collection.anki21", "collection.anki2") if name in archive.namelist()),
            None,
        )
        if not collection_name:
            raise ValueError("The Anki package has no collection database")
        archive.extract(collection_name, temp_dir)
        cards = read_cards(Path(temp_dir) / collection_name)

    payload = {
        "name": "B1 phrases",
        "cardCount": len(cards),
        "source": {
            "title": "German B1 Verb Families & Collocations",
            "format": "User-supplied Anki package",
            "mediaCount": 0,
            "rights": "No redistribution license was included with the package.",
        },
        "cards": cards,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.output.name}: {len(cards)} cards")


if __name__ == "__main__":
    main()
