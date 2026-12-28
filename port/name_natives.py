#!/usr/bin/env python3
"""Gives every native in our scripts the name that PengVIn has for its address.

usage: name_natives.py native_catalog.rs script.scr...
Only names change: the scripts must compile to the same bytes as before.
"""
import re
import sys

ENTRY = re.compile(r'\("([^"]+)",\s*0x[0-9A-Fa-f]+,\s*0x([0-9A-Fa-f]+)\)')
DECLARED = re.compile(r"^native \S+ (\w+)\(.*\)\s*= 0x([0-9a-fA-F]+)", re.M)

# Where Rockstar's own scripts show that PengVIn's name is wrong
OURS = {
    0x044C78B0: "TASK_FOLLOW_ENTITY",  # theirs places a carried one on a mount; Rockstar's scripts walk up to somebody with it
}


def catalog_names(path):
    """The name for each address, without its group (PED:: and so on)"""
    names = {int(address, 16): name.split("::")[-1] for name, address in ENTRY.findall(open(path).read())}
    if not names:
        sys.exit("%s: no natives in it" % path)
    return {**names, **OURS}


def renames(texts, names):
    """What each name of ours becomes. A name for two addresses cannot be replaced by its text alone."""
    new = {}
    for path, text in texts.items():
        for ours, address in DECLARED.findall(text):
            theirs = names.get(int(address, 16))
            if theirs is None:
                sys.exit("%s: 0x%s (%s) is not in the catalog" % (path, address, ours))
            if new.setdefault(ours, theirs) != theirs:
                sys.exit("%s: %s is declared for two natives, %s and %s" % (path, ours, new[ours], theirs))
    return {ours: theirs for ours, theirs in new.items() if ours != theirs}


def main(catalog, *paths):
    texts = {path: open(path).read() for path in paths}
    new = renames(texts, catalog_names(catalog))
    changed = 0
    for path, text in texts.items():
        renamed = re.sub(r"\b\w+\b", lambda word: new.get(word[0], word[0]), text)
        if renamed == text:
            continue
        changed += 1
        with open(path, "w") as out:
            out.write(renamed)
    print("%d natives renamed in %d of %d scripts" % (len(new), changed, len(paths)))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
