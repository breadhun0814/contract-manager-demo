"""Compare pinned OCR evidence with later corrections without changing published data."""


def review_context(item, blocks):
    by_id = blocks if isinstance(blocks, dict) else {block["id"]: block for block in blocks}
    changed = {}
    for ref in item["data"]["refs"]:
        block = by_id.get(ref["id"])
        if not block or block.get("source") != "ocr" or not block.get("corrections"):
            continue
        history = block["corrections"]
        latest = history[-1]
        cited_id = ref.get("correction_id", 0)
        cited = next((record["text"] for record in history if record["id"] == cited_id), block["text"])
        if cited == latest["text"]:
            continue
        entry = changed.setdefault(block["id"], {"id": block["id"], "cited_correction_ids": [],
                                                 "latest_correction_id": latest["id"]})
        entry["cited_correction_ids"].append(cited_id)
    approved = next((event for event in reversed(item.get("history", [])) if event.get("action") == "approved"), {})
    acknowledged = ({int(key): value for key, value in approved.get("ocr_review_versions", {}).items()}
                    if item["state"] == "approved" else {})
    updates = []
    for identifier, entry in sorted(changed.items()):
        entry["cited_correction_ids"] = sorted(set(entry["cited_correction_ids"]))
        if acknowledged.get(identifier) != entry["latest_correction_id"]:
            updates.append(entry)
    # Carry earlier acknowledgments forward when another referenced block is reviewed later.
    versions = {identifier: entry["latest_correction_id"] for identifier, entry in changed.items()}
    return updates, versions
