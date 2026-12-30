"""Lifted functions as text: fewer variables first, then where each is declared, then the classes, natives and numbers they need."""
import os
import re
import sys

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUR_FILES = [os.path.join(HERE, f) for f in ("vicecity.scr", "game/start.scr", "game/respawn.scr", "stdlib/money.scr", "stdlib/wardrobe.scr", "stdlib/shop.scr", "stdlib/buttons.scr", "stdlib/bed.scr", "game/fees.scr", "game/story.scr", "stdlib/common.scr", "stdlib/scenes.scr", "stdlib/world.scr")]
WORD = re.compile(r"\b(?:l\d+|t\d+|p[0-9a-f]+_\d+)\b")
SET = re.compile(r"((?:l|t)\d+|p[0-9a-f]+_\d+) = (.*);$", re.S)
ATOM = re.compile(r"(-?\w+|&f_\w+|&\w+::func_\w+)$")


def statements(items):
    """Every (list, index) in the order of the text"""
    for k, i in enumerate(items):
        yield items, k
        if i[0] == "if":
            yield from statements(i[2])
            yield from statements(i[3])
        elif i[0] == "while":
            yield from statements(i[2])


def own_text(item):
    return {"s": lambda: item[1], "if": lambda: item[1], "while": lambda: item[1]}.get(item[0], lambda: "")()


def all_text(items):
    out = []
    for i in items:
        out.append(own_text(i))
        if i[0] in ("if", "while"):
            out.append(all_text(i[2]))
        if i[0] == "if":
            out.append(all_text(i[3]))
    return "\n".join(out)


def with_text(item, text):
    return (item[0], text) + tuple(item[2:])


def opposite(test):
    from lift import Lifter
    if test.startswith("!") and re.match(r"!(\w+|[\w:]+\(.*\))$", test) and Tidy.balanced(test[1:]):
        return test[1:]
    if re.search(r" [=!<>]=? ", test):
        return Lifter.negated(test)
    return "!" + test if re.match(r"[\w:]+(\(.*\))?(\.\w+)*$", test) and Tidy.balanced(test) else "!(%s)" % test


class Tidy:
    def __init__(self, function):
        self.f, self.l, self.body = function, function.l, function.body

    def count(self):
        self.sets, self.uses = {}, {}
        for items, k in statements(self.body):
            text = own_text(items[k])
            m = SET.match(text) if items[k][0] == "s" else None
            if m:
                self.sets.setdefault(m[1], []).append(m[2])
                text = m[2]
            for name in WORD.findall(text):
                self.uses[name] = self.uses.get(name, 0) + 1
            for name in re.findall(r"^(\w+) [+-]= ", text):
                self.sets.setdefault(name, []).append(None)
            for name in re.findall(r"&(\w+)|^clear (\w+)", text):
                self.sets.setdefault(name[0] or name[1], []).append(None)
            for name in re.findall(r"^(\w+)\.\w+ = ", text):
                self.sets.setdefault(name, []).append(None)

    def replace(self, name, value):
        for flags in (self.l.tests32, self.l.tests64):
            if name in flags and re.match(r"[a-z]\w*$", value):
                flags.add(value)
        pattern = re.compile(r"\b%s\b" % name)
        for items, k in statements(self.body):
            text = own_text(items[k])
            if name in text:
                items[k] = with_text(items[k], pattern.sub(lambda m: value, text))

    def once(self, name):
        return len(self.sets.get(name, [])) == 1 and self.sets[name][0] is not None

    def fixed(self, value):
        """An atom that is the same wherever it is read"""
        if re.match(r"a\d+$", value):
            return not re.search(r"(^|\n)%s [+-]?= |&%s\b" % (value, value), self.text)
        return not WORD.match(value) or self.once(value) and value not in self.l.arrays

    def atoms(self):
        self.count()
        self.text = all_text(self.body)
        for items, k in list(statements(self.body)):
            m = SET.match(own_text(items[k])) if items[k][0] == "s" else None
            sets = self.sets.get(m[1], []) if m else []
            if m and None not in sets and len(set(sets)) == 1 and ATOM.match(m[2]) and self.fixed(m[2]):
                for others, n in statements(self.body):
                    if others[n] == ("s", m[0]):
                        others[n] = ("s", "")
                self.replace(m[1], m[2])
                self.count()
                return True
        return False

    def inline(self):
        """A value that is made just before the one statement that reads it, and that is the first thing read there, goes into it"""
        self.count()
        for items, k in list(statements(self.body)):
            if k + 1 >= len(items) or items[k][0] != "s":
                continue
            m = SET.match(items[k][1])
            if not m or not self.once(m[1]) or self.uses.get(m[1], 0) != 1 or m[1] in self.l.arrays or items[k + 1][0] == "while":
                continue
            text = own_text(items[k + 1])
            at = re.search(r"\b%s\b" % m[1], text)
            if not at or not self.first_read(text, at.start()):
                continue
            before, after = text[:at.start()], text[at.end():]
            simple = re.match(r"[\w:]+(\(.*\))?(\.\w+)*$", m[2]) and self.balanced(m[2])
            alone = (before == "" or before[-1] in "(" or before.endswith((", ", "= "))) and (after == "" or after[0] in "),;")
            if after.startswith(".") and not simple or not simple and not alone or before.endswith("&"):
                continue
            value = m[2]
            if items[k + 1][0] == "if" and before == "" and after == "" and m[1] in self.l.tests32 and self.l.kinds.get(m[1]) != "int":
                value = "int(%s)" % value
            if len(text) + len(value) > 220:
                continue
            items[k + 1] = with_text(items[k + 1], before + value + after)
            del items[k]
            return True
        return False

    @staticmethod
    def balanced(text):
        depth = 0
        for k, c in enumerate(text):
            depth += (c == "(") - (c == ")")
            if depth == 0 and c == ")" and k + 1 < len(text) and text[k + 1] not in ".":
                return False
        return depth == 0

    @staticmethod
    def first_read(text, at):
        """Nothing before it in the statement reads memory or calls anything (the calls it is an argument of come later)"""
        before = text[:at]
        target = re.match(r"([\w&()]+)\.\w+ = |\w+ = ", before)
        if target:
            before = before[target.end():]
        return not re.search(r"\)|\.\w", before)

    def unused(self):
        """Values that nothing reads: the call stays, a plain number goes"""
        self.count()
        for items, k in list(statements(self.body)):
            m = SET.match(own_text(items[k])) if items[k][0] == "s" else None
            if m and not self.uses.get(m[1]) and None not in self.sets[m[1]]:
                calls = re.match(r"[\w:]+\(.*\)$", m[2])
                items[k] = ("s", m[2] + ";" if calls and self.balanced(m[2]) else "" if not re.search(r"\(", m[2]) else items[k][1])
                if items[k][1] != m[0]:
                    return True
        return False

    def drop_empty(self, items):
        for i in items:
            if i[0] in ("if", "while"):
                self.drop_empty(i[2])
            if i[0] == "if":
                self.drop_empty(i[3])
        for k, i in enumerate(items):
            if i[0] == "if" and not i[2] and i[3]:
                items[k] = ("if", opposite(i[1]), i[3], [])
        items[:] = [i for i in items if i != ("s", "") and not (i[0] == "if" and not i[2] and not i[3] and "(" not in i[1])]

    def numbers(self):
        """A cleared struct of one slot that gets a number is that number"""
        for items, k in list(statements(self.body)):
            m = re.match(r"clear (\w+) 1$", own_text(items[k]))
            if not m:
                continue
            for n in range(k + 1, min(k + 4, len(items))):
                put = re.match(r"\(&%s\)\.u32_0 = ([A-Z_][A-Z_0-9]*|0x[0-9a-f]+|\d+);$" % m[1], own_text(items[n]))
                if put:
                    items[k], items[n] = ("s", ""), ("s", "%s = %s;" % (m[1], put[1]))
                    break
                if m[1] in own_text(items[n]):
                    break

    def edit(self, changes):
        """The places where Vice City's story takes the place of Rockstar's: {pattern: text}, each found once"""
        for pattern, text in changes.items():
            found = [(items, k) for items, k in statements(self.body) if re.search(pattern, own_text(items[k]))]
            if len(found) != 1:
                raise ValueError("%r is at %d places" % (pattern, len(found)))
            items, k = found[0]
            items[k] = with_text(items[k], re.sub(pattern, text, own_text(items[k])))

    def run(self):
        self.numbers()
        while self.atoms():
            pass
        self.drop_empty(self.body)
        while self.inline() or self.unused():
            self.drop_empty(self.body)
        while self.atoms():
            self.drop_empty(self.body)


class Printer:
    def __init__(self, function, name):
        self.f, self.l, self.name = function, function.l, name
        self.out = []

    def kind(self, name):
        if name in self.l.tests32 and name not in self.l.tests64:
            return "int"
        return "int" if self.l.kinds.get(name) == "int" and name not in self.l.tests64 else "var"

    def declare(self):
        """Puts each declaration at the first place that sees all uses of the variable"""
        body = self.f.body
        order, seen = [], set()
        for items, k in statements(body):
            for name in WORD.findall(own_text(items[k])):
                if name not in seen:
                    seen.add(name)
                    order.append(name)
        top = []
        for name in order:
            self.place(body, name, top)
        body[:0] = top

    def place(self, items, name, top):
        pattern = re.compile(r"\b%s\b" % name)
        while True:
            holders = [k for k, i in enumerate(items) if pattern.search(all_text([i]))]
            k = holders[0]
            i = items[k]
            gotos = any(x[0] == "label" for x in items)
            if len(holders) == 1 and i[0] == "if" and not pattern.search(i[1]):
                sides = [side for side in (i[2], i[3]) if pattern.search(all_text(side))]
                if len(sides) == 1:
                    items = sides[0]
                    continue
            break
        size = self.l.arrays.get(name)
        m = SET.match(i[1]) if i[0] == "s" else None
        if m and m[1] == name and not gotos and not pattern.search(m[2]):
            items[k] = ("s", "%s %s%s = %s;" % ("var" if size else self.kind(name), name, "[%d]" % size if size else "", m[2]))
            return
        if i[0] == "s" and i[1] == "clear %s %d" % (name, size or 1) and not gotos:
            items[k:k + 1] = [("s", "var %s = 0;" % name)] if not size else [("s", "var %s[%d];" % (name, size)),
                                                                            ("s", "memset(&%s, 0, %d);" % (name, 8 * size))]
            return
        top.append(("s", "%s %s%s;" % ("var" if size else self.kind(name), name, "[%d]" % size if size else "")))

    def lines(self, items, depth):
        pad = "    " * depth
        for i in items:
            if i[0] == "s":
                m = re.match(r"clear (\w+) (\d+)$", i[1])
                text = i[1] if not m else "%s = 0;" % m[1] if m[2] == "1" else "memset(&%s, 0, %d);" % (m[1], 8 * int(m[2]))
                self.out.append(pad + text)
            elif i[0] == "label":
                self.out.append(pad + "at_%x:" % i[1])
            elif i[0] == "goto":
                self.out.append(pad + "goto at_%x;" % i[1])
            elif i[0] == "while":
                self.loop(i, depth)
            else:
                self.branch(i, depth)

    def loop(self, i, depth):
        pad, body, test = "    " * depth, i[2], "1"
        if body and body[0][0] == "if" and body[0][3] and body[0][3] == [("s", "break;")]:
            test, body = body[0][1], body[0][2] + body[1:]
        elif body and body[0][0] == "if" and body[0][2] == [("s", "break;")]:
            test = self.l.negated(body[0][1]) if not body[0][1].startswith("!") else body[0][1][1:]
            body = body[0][3] + body[1:]
        self.out.append(pad + "while (%s) {" % test)
        self.lines(body, depth + 1)
        self.out.append(pad + "}")

    def branch(self, i, depth, chained=False):
        pad = "    " * depth
        self.out.append(pad + "if (%s) {" % i[1])
        self.lines(i[2], depth + 1)
        ends = i[2] and (i[2][-1][0] == "goto" or i[2][-1][0] == "s" and re.match(r"return|break;|continue;", i[2][-1][1]))
        if i[3] and ends and not chained:             # after an else, the rest belongs to this branch alone
            self.out.append(pad + "}")
            self.lines(i[3], depth)
            return
        if len(i[3]) == 1 and i[3][0][0] == "if":
            at = len(self.out)
            self.branch(i[3][0], depth, True)
            self.out[at] = pad + "} else " + self.out[at].lstrip()
            return
        if i[3]:
            self.out.append(pad + "} else {")
            self.lines(i[3], depth + 1)
        self.out.append(pad + "}")

    def text(self):
        self.declare()
        ret = {0: "void", 1: "var"}.get(self.l.nret, "var[%d]" % self.l.nret)
        kinds = ", ".join("%s a%d" % (self.kind("a%d" % k), k) for k in range(self.l.nargs))
        self.out.append("func %s %s(%s) {" % (ret, self.name, kinds))
        self.lines(self.f.body, 1)
        self.out.append("}")
        return "\n".join(self.out)


def class_text(program, cid):
    from classes import ENGINE_ROOT, u32
    c = program.cls(cid)[0]
    base_slots, taken = 0, 4
    if c.base == ENGINE_ROOT:
        base = "object"
    else:
        base = program.class_name(c.base)
        if not c.base & ENGINE_ROOT:
            b = program.cls(c.base)[0]
            base_slots, taken = (b.size + 7) // 8, len(b.methods)
            inherited = {p for p in b.pairs if p[1]}
    faces = [(i, at) for i, at in c.pairs if at]
    if c.base != ENGINE_ROOT and not c.base & ENGINE_ROOT and inherited:
        page = program.page_of_class(c.base)
        faces = faces[len(inherited):]
    head = ", ".join([base] + ["%s at %d" % (program.class_name(i), at) for i, at in faces])
    lines = ["class %s : %s {" % (program.names.cls(cid), head)]
    lines.append("    flags = 0x%x;" % u32(c.data, c.rec + 0x6C))
    for k in range(base_slots, (c.size + 7) // 8):
        lines.append("    %s_%x;" % ("var ref" if k in c.ref_slots else "int u64", 8 * k + 8))
    for k, (page, at) in enumerate(c.methods):
        if page == 0:
            program.used_functions.add(at)
            lines.append("    method %s = %s;" % ("new" if k >= taken else k, program.names.func(at)))
        elif k >= taken and page != 0xFF:
            lines.append("    method new = %s::func_%05x;" % (program.alias(page), at))
        elif page != 0xFF and program.method_signature(c.base, k) is None:
            lines.append("    method %d = %s::func_%05x;" % (k, program.alias(page), at))
    return "\n".join(lines + ["}"])


def write(out, program, functions, edits):
    texts = {}
    for at, f in functions.items():
        tidy = Tidy(f)
        tidy.edit(edits.get(at, {}))
        tidy.run()
        texts[at] = Printer(f, program.names.func(at)).text()
    done = {}
    while program.used_classes - set(done):
        for cid in sorted(program.used_classes - set(done)):
            done[cid] = class_text(program, cid)
    code = "\n\n".join(texts[at] for at in sorted(texts))
    natives = []
    ours = "\n".join(open(f).read() for f in OUR_FILES)
    for rva, (name, nargs, nret) in sorted(program.used_natives.items(), key=lambda x: x[1]):
        if re.search(r"^native \S+ %s\(" % name, ours, re.M) and "--vice-city" in sys.argv:
            continue                               # declared there already
        ret = {0: "void", 1: "var"}.get(nret, "var[%d]" % nret)
        natives.append("native %s %s(%s) = 0x%08x;" % (ret, name, ", ".join(["var"] * nargs), rva))
    if "--vice-city" in sys.argv:
        program.names.used = {n: v for n, v in program.names.used.items() if not re.search(r"^const \w+ %s = " % n, ours, re.M)}
    consts = ["const int %s = 0x%08x;" % (n, v) for n, v in sorted(program.names.used.items()) if re.search(r"\b%s\b" % n, code)]
    statics = "\n".join("static %s %s;" % (kind, name) for name, kind in sorted(program.used_statics.items()))
    with open(out, "w") as file:
        file.write("\n\n".join([statics, "\n".join(natives), "\n".join(consts), "\n\n".join(done[c] for c in sorted(done)), code]) + "\n")
    print(len(code.split("\n")), "lines of code;", len(natives), "natives;", len(done), "classes;", len(consts), "names;",
          "gotos", code.count("goto "))
    print("missing functions:", sorted(hex(x) for x in program.used_functions - set(functions)))
