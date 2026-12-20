"""Small synthetic saves for the engine tests: a JSAV container and a stats section built from rows.

Nothing here comes from a real save. The layout is the one the engine reads (savedit.stat_rows, money._load): compact
JSON as the game writes it, floats with six decimals."""
import json
import pathlib
import struct
import sys

ENGINE = pathlib.Path(__file__).resolve().parents[1] / 'engine'
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

import featurelib as fl  # noqa: E402

GROUP_KEYS = {'int32': '$0x085ee24c', 'float': '$0x0d49085d', 'bool': '$0x77096582', 'u8': '$0x456ae73c',
              'int16': '$0xa17a2c2b', 'u32': '$0x40ee3695', 'int64': '$0x97232209'}


def container(sections):
    """JSAV bytes from [(section hash, section text)], in that order, padded to 16 bytes."""
    head = bytearray(b'JSAV' + struct.pack('<III', 3, len(sections), 0) + b'\0' * (20 * len(sections)))
    entries = []
    for h, text in sections:
        entries.append([h, 1, 0, len(head), len(text)])
        head += text
    out = bytearray(head)
    for i, e in enumerate(entries):
        struct.pack_into('<IIIII', out, 16 + 20 * i, *e)
    out += b'\0' * ((-len(out)) % 16)
    return bytes(out)


def code_section(sec_hash, payload):
    """A code-block section {"$0x7a47cb05": {"$0x<hash>": payload}} as compact JSON bytes."""
    return json.dumps({fl.CODE: {fl.key(sec_hash): payload}}, separators=(',', ':')).encode()


def _tok(kind, v):
    if kind == 'bool':
        return 'true' if v else 'false'
    if kind == 'float':
        return '%.6f' % v
    return '%d' % v


def stats_section(rows):
    """Stats section 0635cbd9 from [(kind, base, qualifier or 0, owner, value)]; names or hashes as in featurelib."""
    bases, quals, owners = [], [0], []
    idx = {}

    def index(table, x):
        h = fl.h(x) if x else 0
        if (id(table), h) not in idx:
            idx[(id(table), h)] = len(table)
            table.append(h)
        return idx[(id(table), h)]
    idx[(id(quals), 0)] = 0
    groups = {}
    for kind, base, qual, owner, value in rows:
        g = groups.setdefault(kind, ([], [], [], []))
        g[0].append(index(bases, base))
        g[1].append(index(quals, qual))
        g[2].append(index(owners, owner))
        g[3].append(_tok(kind, value))
    parts = []
    for kind, (b, q, o, v) in groups.items():
        parts.append('"%s":{"$0x92f37a48":[%s],"$0x4d20ff5b":[%s],"$0x46be9d78":[%s],"$0x450ce2f0":[%s]}' % (
            GROUP_KEYS[kind], ','.join(map(str, b)), ','.join(map(str, q)), ','.join(map(str, o)), ','.join(v)))
    parts.append('"$0x50983a95":[%s]' % ','.join(map(str, bases)))
    parts.append('"$0x592f1d24":[%s]' % ','.join(map(str, quals)))
    parts.append('"$0xe93457ea":[%s]' % ','.join(map(str, owners)))
    return ('{"%s":{"$0x0635cbd9":{%s}}}' % (fl.CODE, ','.join(parts))).encode()


def empty_challenges():
    """Challenges section 3000010d with no challenge sets (no tracker to mirror)."""
    return code_section(0x3000010d, {fl.key('savedChallengeSets'): []})


def stats_of(b):
    """featurelib.Stats of a container's stats section."""
    return fl.Stats(fl.Save(b).text(fl.STATS))


def stats_skeleton(txt):
    """A stats section with every group's value list emptied: unchanged by an edit that only moves values."""
    import savedit
    groups, _ = savedit.stat_rows(txt)
    spans = sorted((savedit._val_span(txt, g, len(G['value'])) for g, G in groups.items() if G['value']), reverse=True)
    for s, e in spans:
        txt = txt[:s] + txt[e:]
    return txt


def sections(b):
    """{section hash: text} of a container."""
    s = fl.Save(b)
    return {e[0]: t for e, t in zip(s.ents, s.secs)}
