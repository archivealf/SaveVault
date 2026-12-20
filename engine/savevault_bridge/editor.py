"""Offline, byte-preserving editor for *plaintext* JSAV v3 story documents.

No container decoding, account reassignment, cloud or console operations.
Format notes: README.md. Unknown framing fails closed.
"""
from __future__ import annotations

import json
import math
import re
import struct
from dataclasses import dataclass
from .vault import VaultError

MAX_JSAV = 16 * 1024 * 1024
MAX_NODES = 850_000
MAX_FIELDS = 1500
MAX_EDITS = 256
MONEY = "0x7c407083"
CASH_CATEGORY = "0xf8248dc6"
OWNERS = {"0xc0000003": "Jason", "0xc0000002": "Lucia"}
BLOCKS = {
    0xd3f59a5e: ("Inventory", "inventory"),
    0x9653b39d: ("Player appearance", "appearance"),
    0xe20d2759: ("Accessory wheel", "wheel"),
    0x46f14889: ("Character physique", "advanced"),
    0x22a87829: ("Character attributes & relationship", "advanced"),
    0x765fb4e3: ("Clock & calendar", "advanced"),
    0xfdc1a7e8: ("Faction standing", "advanced"),
    0x3000010d: ("Challenge progress", "advanced"),
}
HEX = re.compile(r"0x(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{16})\Z")
KEY = re.compile(r"\$0x[0-9a-fA-F]{8}\Z")
TOKEN = re.compile(rb'"(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9A-Fa-f]{4}))*"|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|true|false|null|[{}\[\],:]')
WS = re.compile(rb"[ \t\r\n]*")


def fail(message):
    raise VaultError(message, 422)


def joaat(s):
    h = 0
    for c in s.encode("ascii"):
        h = (h + c) & 0xffffffff
        h = (h + (h << 10)) & 0xffffffff
        h ^= h >> 6
    h = (h + (h << 3)) & 0xffffffff
    h ^= h >> 11
    return (h + (h << 15)) & 0xffffffff


def key(s):
    return "$0x%08x" % joaat(s)


@dataclass
class Node:
    start: int
    end: int
    kind: str
    value: object = None
    children: tuple = ()

    def get(self, name):
        if self.kind != "object":
            return None
        found = [n for k, n in self.children if k == name]
        return found[0] if len(found) == 1 else None


class Parser:
    def __init__(self, raw, start, end):
        self.raw, self.pos, self.end, self.count = raw, start, end, 0

    def skip(self):
        self.pos = WS.match(self.raw, self.pos, self.end).end()

    def take(self):
        self.skip()
        m = TOKEN.match(self.raw, self.pos, self.end)
        if not m:
            fail("Malformed JSAV JSON.")
        self.pos = m.end()
        return m.start(), m.group()

    def parse(self, depth=0):
        self.count += 1
        if depth > 90 or self.count > MAX_NODES:
            fail("JSAV exceeds the editor's structural limits.")
        start, t = self.take()
        if t in (b"{", b"["):
            obj = t == b"{"
            closing = b"}" if obj else b"]"
            children = []
            self.skip()
            if self.raw[self.pos:self.pos+1] == closing:
                self.pos += 1
            else:
                while True:
                    if obj:
                        _, s = self.take()
                        if not s.startswith(b'"'):
                            fail("Invalid object key.")
                        name = self.decode(s)
                        if self.take()[1] != b":":
                            fail("Missing object colon.")
                    else:
                        name = len(children)
                    child = self.parse(depth+1)
                    children.append((name, child))
                    end_token = self.take()[1]
                    if end_token == closing:
                        break
                    if end_token != b",":
                        fail("Invalid JSON separator.")
            return Node(start, self.pos, "object" if obj else "array", children=tuple(children))
        if t in (b"}", b"]", b",", b":"):
            fail("Unexpected JSON punctuation.")
        value = self.decode(t)
        if isinstance(value, float) and not math.isfinite(value):
            fail("Nonfinite JSON number.")
        return Node(start, self.pos, type(value).__name__, value)

    @staticmethod
    def decode(t):
        if not t.startswith(b'"') and len(t)>128:
            fail("Oversized JSON number.")
        try:
            value = json.loads(t)
            # Reject a lone surrogate, which cannot round-trip to UTF-8.
            if isinstance(value, str):
                value.encode("utf-8")
            return value
        except (ValueError, UnicodeError, OverflowError):
            fail("Invalid JSON value.")


def walk(node, path=""):
    yield node, path
    if node.kind == "object":
        seen = {}
        for k, child in node.children:
            seen[k] = seen.get(k, 0) + 1
            yield from walk(child, path + "/" + k.replace("~", "~0").replace("/", "~1")
                            + ("#%d" % seen[k] if seen[k] > 1 else ""))
    elif node.kind == "array":
        for i, child in node.children:
            yield from walk(child, path + "/" + str(i))


def scalar(n):
    if n is None:
        return None
    if n.kind == "object":
        n = n.get("$data")
    return n.value if n is not None else None


def array(n):
    if n.kind == "object":
        n = n.get("$data")
    return [c for _, c in n.children] if n and n.kind == "array" else None


def owner_value(n):
    v = scalar(n)
    if type(v) is int and -2**31 <= v <= 2**32-1:
        return "0x%08x" % (v & 0xffffffff)
    return hval(n)


def hval(n):
    v = scalar(n)
    if isinstance(v, str) and HEX.fullmatch(v):
        return v.lower()
    if type(v) is int and -2**31 <= v <= 2**32-1:
        return "0x%08x" % (v & 0xffffffff)
    return None


class JSAV:
    def __init__(self, raw):
        if not isinstance(raw, bytes) or len(raw) < 32 or raw[:4] != b"JSAV":
            fail("Select an already-decrypted standalone JSAV v3 story payload.")
        if len(raw) > MAX_JSAV:
            fail("Plaintext JSAV must be at most 16 MiB.")
        version, nc, ns = struct.unpack_from("<III", raw, 4)
        if version != 3 or not 1 <= nc+ns <= 512 or len(raw) % 16:
            fail("Unsupported JSAV version, block count or alignment.")
        count = nc + ns
        index_end = 16 + 20*count
        start = (index_end+15) & ~15
        if start >= len(raw) or any(raw[index_end:start]):
            fail("Invalid JSAV index padding.")
        end = len(raw.rstrip(b"\0"))
        if len(raw)-end > 15 or start >= end:
            fail("Unknown JSAV trailing padding.")
        p = Parser(raw, start, end)
        root = p.parse()
        p.skip()
        if root.kind != "object" or p.pos != end:
            fail("Unexpected JSAV JSON body.")
        code, script = root.get("CodeSaveBlocks"), root.get("ScriptSaveBlocks")
        if not code or not script or code.kind != "array" or script.kind != "array" or len(code.children) != nc or len(script.children) != ns:
            fail("JSAV index and JSON block counts disagree.")
        self.raw, self.end, self.blocks = raw, end, []
        previous = start
        seen = set()
        for i, (_, entry) in enumerate(code.children+script.children):
            h, flags, reserved, off, size = struct.unpack_from("<IIIII", raw, 16+20*i)
            if flags != 1 or reserved != 0 or h in seen or not size or off < previous or off+size > end:
                fail("Unknown or inconsistent JSAV index entry.")
            seen.add(h)
            group = entry.get("$0x7a47cb05" if i < nc else "$0x24d043f2")
            inner = group.get("$0x%08x" % h) if group else None
            if inner is None and group:
                wrapper = group.get("$0x45a134ec")
                inner = wrapper.get("$0x%08x" % h) if wrapper else None
            if not inner or inner.kind != "object":
                fail("Indexed block hash does not match its JSON wrapper.")
            # Accept wrapper spans (including whitespace) and the exact payload
            # span; never accept an offset referencing a different block.
            trimmed_start = WS.match(raw, off, off+size).end()
            trimmed_end = off+size
            while trimmed_end > trimmed_start and raw[trimmed_end-1] in b" \t\r\n":
                trimmed_end -= 1
            if (trimmed_start, trimmed_end) not in {(entry.start, entry.end), (group.start, group.end), (inner.start, inner.end)}:
                fail("JSAV block offsets do not match indexed JSON.")
            if not off <= inner.start <= inner.end <= off+size:
                fail("JSAV index does not cover editable block.")
            self.blocks.append((h, off, size, inner))
            previous = off+size
        self.fields = {}
        self.groups = []
        self._collect()

    def add_field(self, group, n, path, kind, name, lower=None, upper=None):
        if n.start in self.fields:
            return
        if len(self.fields) >= MAX_FIELDS:
            return
        value = n.value
        field = {"id":str(n.start), "path":path, "kind":kind, "name":name,
                 # Strings preserve exact large integer values in browsers.
                 "value": str(value).lower() if isinstance(value, bool) else str(value)}
        if lower is not None:
            field.update(min=str(lower), max=str(upper))
        group["fields"].append(field)
        self.fields[n.start] = (field, n)

    def _inventory(self, node, group):
        wallet_records = []
        other_records = []
        for obj, path in walk(node):
            if obj.kind != "object":
                continue
            q = obj.get(key("Quantity"))
            qty = array(q) if q else None
            qtype = scalar(q.get("$content")) if q and q.kind == "object" else None
            if not qty or qtype not in ("int_array", "short_array", "int64_array") or not all(n.kind == "int" and 0 <= n.value <= 2**63-1 for n in qty):
                continue
            owners = {owner_value(c) for _, c in obj.children if c.kind not in ("array",)} & OWNERS.keys()
            if len(owners) != 1:
                continue
            owner = owners.pop()
            # Find aligned hash lists by the documented cash item/category
            # pair, rather than guessing the meaning of arbitrary numbers.
            arrays = [a for k,c in obj.children if k != key("Quantity") and (a:=array(c)) is not None
                      and len(a)==len(qty) and all(hval(v) is not None for v in a)]
            item = [a for a in arrays if any(hval(v)==MONEY for v in a)]
            cats = [a for a in arrays if any(hval(v)==CASH_CATEGORY for v in a)]
            if len(item)!=1 or len(cats)!=1 or item[0] is cats[0]:
                continue
            indices = [i for i in range(len(qty)) if hval(item[0][i])==MONEY and hval(cats[0][i])==CASH_CATEGORY]
            if len(indices)!=1:
                continue
            i = indices[0]
            wallet_records.append((owner, qty[i], path+"/"+key("Quantity")+"/$data/"+str(i)))
            for j in range(len(qty)):
                if j != i and hval(item[0][j]) != MONEY and hval(cats[0][j]) != CASH_CATEGORY:
                    # Existing items only; conservative type bound.
                    cap = min(9999, 32767 if qtype=="short_array" else 2**31-1)
                    other_records.append((qty[j], path+"/"+key("Quantity")+"/$data/"+str(j),
                                          OWNERS[owner]+" · "+hval(item[0][j]),cap))
        for owner, n, path in wallet_records:
            if sum(1 for record in wallet_records if record[0]==owner)==1:
                self.add_field(group,n,path,"int",OWNERS[owner]+" cash",0,20000)
        for n,path,name,cap in other_records:
            self.add_field(group,n,path,"int",name+" quantity",0,cap)

    def _wheel(self,node,group):
        # Documented ScriptOutfits wheel rows. Only modify the item,
        # never the owner, category, or row count.
        categories = {0x851ebbd3:"Hat",0x3d13303b:"Glasses",0x04d4c7f4:"Face covering"}
        catalog = {
            "0xc0000003": {0xa5897208:"Blue surgical mask",0x6fa0a94b:"Black surgical mask"},
            "0xc0000002": {0x4746ac23:"Blue surgical mask"},
        }
        rows=[]
        for container,path in walk(node):
            if container.kind!="object": continue
            wheel = container.get("$0x49c1a68a")
            if not wheel or wheel.kind!="array": continue
            for i,row in wheel.children:
                own,cat,item = [row.get(k) for k in ("$0x3e226822","$0x91e5dfe8","$0x063fa3f2")]
                if not own or not cat or not item or cat.kind!="int" or item.kind!="int":
                    continue
                owner=owner_value(own); category=cat.value & 0xffffffff
                if owner not in OWNERS or category not in categories or not -2**31<=item.value<=2**31-1:
                    continue
                rows.append((owner,category,item,path+"/$0x49c1a68a/"+str(i)+"/$0x063fa3f2"))
        for owner,category,item,path in rows:
            matching=[r for r in rows if r[0]==owner and r[1]==category]
            if len(matching)!=3:
                continue
            self.add_field(group,item,path,"wheel",OWNERS[owner]+" · "+categories[category]+" slot "+str(matching.index((owner,category,item,path))+1))
            if item.start not in self.fields: continue
            f,_=self.fields[item.start]
            f["value"]="0x%08x"%(item.value & 0xffffffff)
            opts={0:"Empty"}
            opts.update({r[2].value & 0xffffffff:"Existing item" for r in matching if r[2].value})
            if category==0x04d4c7f4:
                opts.update(catalog.get(owner,{}))
            f["options"]=[{"value":"0x%08x"%v,"label":label+" · 0x%08x"%v} for v,label in opts.items()]

    def _collect(self):
        for h, _, _, node in self.blocks:
            if h not in BLOCKS:
                continue
            title, category = BLOCKS[h]
            group = {"id":"%08x"%h,"name":title,"category":category,"fields":[]}
            self.groups.append(group)
            if category == "inventory":
                self._inventory(node, group)
                continue
            if category == "wheel":
                self._wheel(node,group)
                continue
            for n, path in walk(node):
                if len(group["fields"]) >= 450:
                    group["limited"] = True
                    break
                if any(x in path.split("/") for x in ("$key","$type","$bits","$content")):
                    continue
                if n.kind == "str" and category == "appearance" and path.endswith("/$data") and HEX.fullmatch(n.value):
                    if n.value.lower() in OWNERS or n.value.lower() in ("0x00000000", "0x0000000000000000"):
                        continue
                    self.add_field(group,n,path,"hash","Appearance ID")
                elif n.kind in ("int","float","bool"):
                    # Advanced: inferred type, not a decoded gameplay meaning.
                    # Reject hex IDs, structural edits and unbounded numbers.
                    bound = 2**31-1 if n.kind == "int" else 1e7
                    if n.kind != "bool" and abs(n.value)>bound:
                        continue
                    self.add_field(group,n,path,n.kind,"Raw "+n.kind+" field",
                                   -bound if n.kind!="bool" else None,bound if n.kind!="bool" else None)

    def describe(self):
        return {"format":"JSAV v3","blocks":len(self.blocks),"groups":self.groups,
                "limited":len(self.fields)>=MAX_FIELDS}

    def edit(self, changes):
        if not isinstance(changes,list) or not 1<=len(changes)<=MAX_EDITS:
            fail("Choose 1–256 fields to edit.")
        replacements = []
        seen = set()
        for change in changes:
            if not isinstance(change,dict):
                fail("Invalid field change.")
            fid, value = change.get("id"), change.get("value")
            if not isinstance(fid,str) or not re.fullmatch(r"[0-9]{1,9}",fid) or not isinstance(value,str) or len(value)>80:
                fail("Invalid field value.")
            found = self.fields.get(int(fid))
            if not found or int(fid) in seen:
                fail("Unknown or repeated field. Refresh the editor.")
            seen.add(int(fid))
            f,n = found
            if f["value"] == value:
                continue
            kind = f["kind"]
            if kind=="wheel":
                if value not in {o["value"] for o in f["options"]}:
                    fail("Choose an available item for this character and wheel category.")
                v=int(value[2:],16)
                new=str(v if v<2**31 else v-2**32).encode("ascii")
            elif kind=="hash":
                if not HEX.fullmatch(value) or len(value)!=len(n.value) or value.lower() in OWNERS:
                    fail("Enter a same-width appearance ID (0x followed by 8 or 16 hex digits).")
                new = json.dumps(value.lower()).encode("ascii")
            elif kind=="bool":
                if value not in ("true","false"):
                    fail("Boolean must be true or false.")
                new = value.encode("ascii")
            else:
                if kind=="int":
                    if not re.fullmatch(r"-?(?:0|[1-9][0-9]*)",value):
                        fail("Enter a whole number.")
                    v = int(value)
                else:
                    if not re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]{1,6})?",value):
                        fail("Enter a decimal with up to six fractional digits.")
                    v = float(value)
                lo,hi = (int(f["min"]),int(f["max"])) if kind=="int" else (float(f["min"]),float(f["max"]))
                if not lo<=v<=hi:
                    fail("Value outside supported bounds for "+f["name"]+".")
                new = (str(v) if kind=="int" else format(v,".6f")).encode("ascii")
            if new != self.raw[n.start:n.end]:
                replacements.append((n.start,n.end,new))
        if not replacements:
            fail("No changes to apply.")
        replacements.sort()
        chunks, cursor = [], 0
        for start,end,new in replacements:
            chunks += [self.raw[cursor:start],new]
            cursor=end
        chunks.append(self.raw[cursor:self.end])
        rebuilt=bytearray(b"".join(chunks))
        for i, (_,off,size,_) in enumerate(self.blocks):
            before=sum(len(v)-(e-s) for s,e,v in replacements if e<=off)
            inside=sum(len(v)-(e-s) for s,e,v in replacements if off<=s and e<=off+size)
            struct.pack_into("<II",rebuilt,16+20*i+12,off+before,size+inside)
        rebuilt.extend(b"\0"*((-len(rebuilt))%16))
        result=bytes(rebuilt)
        checked=JSAV(result)
        if [b[0] for b in checked.blocks]!=[b[0] for b in self.blocks]:
            fail("Rebuilt block index differs.")
        return result, len(replacements)
