"""Ordered version comparison. Every changed item keeps its original block coordinates."""
from difflib import SequenceMatcher


def compare_blocks(before, after):
    first = [block["text"].strip() for block in before]
    second = [block["text"].strip() for block in after]
    matcher = SequenceMatcher(None, first, second, autojunk=len(first) + len(second) > 1000)
    kinds = {"insert": "added", "delete": "removed", "replace": "changed"}
    return [{"kind": kinds[tag], "before": before[start:stop], "after": after[next_start:next_stop]}
            for tag, start, stop, next_start, next_stop in matcher.get_opcodes() if tag != "equal"]

