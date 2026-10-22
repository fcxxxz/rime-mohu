#!/usr/bin/env python3

import sys
from pathlib import Path

from tiger_aux import (
    build_auxiliary_map,
    load_root_counts,
    write_auxiliary_tsv,
)


def load_characters(path: Path) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        if not raw_line or raw_line.startswith("#"):
            continue
        char = raw_line.split("\t", 1)[0]
        if len(char) == 1 and char not in seen:
            seen.add(char)
            result.append(char)
    return result


def main() -> None:
    characters = load_characters(Path("tools/data/chars.txt"))
    seen = set(characters)
    for char in load_characters(Path("tools/data/chars.dict.yaml")):
        if char not in seen:
            seen.add(char)
            characters.append(char)
    mapping = build_auxiliary_map(
        Path("tiger.dict.yaml"),
        characters,
        root_counts=load_root_counts(Path("tools/data/tiger_chaifen.txt")),
    )
    # 无虎码的必需字（扩展 G/H 区极生僻字）在 build_auxiliary_map 中跳过，
    # 这里同步跳过，不产生辅码行。
    write_auxiliary_tsv(
        {char: mapping[char] for char in characters if char in mapping}, sys.stdout
    )


if __name__ == "__main__":
    main()
