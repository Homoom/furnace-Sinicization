#!/usr/bin/env python3
"""
Cross-platform GNU gettext .po -> .mo compiler (zero external dependencies).
Compatible with both GNU libintl and Furnace's built-in Momo libintl.

Usage:
  python scripts/compile-mo.py                # compile all EXPORT_LANGS in po/
  python scripts/compile-mo.py po/zh.po out.mo
"""

import os
import re
import struct
import sys

EXPORT_LANGS = [
    "de", "es", "fr", "fi", "hy", "id", "ko", "nl", "pl",
    "pt_BR", "ru", "sk", "sv", "th", "tr", "uk", "zh", "zh_HK",
]


def unescape_po(s: str) -> str:
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt == "n":
                out.append("\n")
            elif nxt == "t":
                out.append("\t")
            elif nxt == "r":
                out.append("\r")
            elif nxt == '"':
                out.append('"')
            elif nxt == "\\":
                out.append("\\")
            else:
                out.append(c)
                out.append(nxt)
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_po(po_path: str) -> dict:
    with open(po_path, "r", encoding="utf-8") as f:
        raw = f.read().replace("\r\n", "\n")

    messages = {}
    blocks = re.split(r"\n\n+", raw.strip())
    for b in blocks:
        lines = b.splitlines()
        if all(l.startswith("#") or not l.strip() for l in lines):
            continue
        fuzzy = any(l.startswith("#,") and "fuzzy" in l for l in lines)
        mid_p = []
        midpl_p = []
        mstrs = {}
        state = None
        cur_idx = -1

        for l in lines:
            if l.startswith("#"):
                continue
            if l.startswith("msgid "):
                state = "id"
                mid_p.append(l[6:].strip())
            elif l.startswith("msgid_plural "):
                state = "idp"
                midpl_p.append(l[13:].strip())
            elif l.startswith("msgstr["):
                state = "str"
                m = re.match(r"msgstr\[(\d+)\]\s+(.*)", l)
                if m:
                    cur_idx = int(m.group(1))
                    mstrs.setdefault(cur_idx, []).append(m.group(2).strip())
            elif l.startswith("msgstr "):
                state = "str"
                cur_idx = -1
                mstrs.setdefault(-1, []).append(l[7:].strip())
            elif l.startswith('"'):
                if state == "id":
                    mid_p.append(l.strip())
                elif state == "idp":
                    midpl_p.append(l.strip())
                elif state == "str":
                    mstrs.setdefault(cur_idx, []).append(l.strip())

        def join_q(parts):
            return unescape_po(
                "".join(p[1:-1] for p in parts if len(p) >= 2 and p[0] == '"' and p[-1] == '"')
            )

        msgid = join_q(mid_p)
        if fuzzy and msgid != "":
            continue

        if midpl_p:
            msgid_plural = join_q(midpl_p)
            forms = [join_q(mstrs[k]) for k in sorted(mstrs.keys())]
            if not any(forms):
                continue
            key = msgid.encode("utf-8") + b"\x00" + msgid_plural.encode("utf-8")
            val = b"\x00".join(f.encode("utf-8") for f in forms)
            messages[key] = val
        else:
            msgstr = join_q(mstrs.get(-1, []))
            if msgid != "" and msgstr == "":
                continue
            messages[msgid.encode("utf-8")] = msgstr.encode("utf-8")

    return messages


def write_mo(messages: dict, mo_path: str) -> int:
    keys = sorted(messages.keys())
    n = len(keys)
    header_size = 7 * 4
    orig_table_offset = header_size
    trans_table_offset = orig_table_offset + n * 8
    data_offset = trans_table_offset + n * 8

    orig_entries = []
    trans_entries = []
    orig_blob = bytearray()
    trans_blob = bytearray()

    for k in keys:
        orig_entries.append((len(k), len(orig_blob)))
        orig_blob.extend(k)
        orig_blob.append(0)

    for k in keys:
        v = messages[k]
        trans_entries.append((len(v), len(trans_blob)))
        trans_blob.extend(v)
        trans_blob.append(0)

    orig_data_base = data_offset
    trans_data_base = orig_data_base + len(orig_blob)

    os.makedirs(os.path.dirname(os.path.abspath(mo_path)), exist_ok=True)
    with open(mo_path, "wb") as f:
        # Little-endian GNU gettext MO header
        f.write(
            struct.pack(
                "<7I",
                0x950412DE,
                0,
                n,
                orig_table_offset,
                trans_table_offset,
                0,
                0,
            )
        )
        for length, rel_off in orig_entries:
            f.write(struct.pack("<2I", length, orig_data_base + rel_off))
        for length, rel_off in trans_entries:
            f.write(struct.pack("<2I", length, trans_data_base + rel_off))
        f.write(orig_blob)
        f.write(trans_blob)

    return n


def main():
    if len(sys.argv) == 3:
        po_path, mo_path = sys.argv[1], sys.argv[2]
        msgs = parse_po(po_path)
        cnt = write_mo(msgs, mo_path)
        print(f"Compiled {po_path} -> {mo_path} ({cnt} entries)")
        return

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for lang in EXPORT_LANGS:
        po_path = os.path.join(repo_root, "po", f"{lang}.po")
        if not os.path.isfile(po_path):
            continue
        mo_path = os.path.join(repo_root, "po", "locale", lang, "LC_MESSAGES", "furnace.mo")
        msgs = parse_po(po_path)
        cnt = write_mo(msgs, mo_path)
        print(f"Compiled {lang}.po -> {mo_path} ({cnt} entries)")


if __name__ == "__main__":
    main()
