#!/usr/bin/env python3
"""Print a PE file's subsystem and its resource types (icon, version, manifest), without third-party modules."""
import struct, sys

TYPES = {1: 'CURSOR', 3: 'ICON', 14: 'GROUP_ICON', 16: 'VERSION', 24: 'MANIFEST', 6: 'STRING', 5: 'DIALOG', 10: 'RCDATA'}

def main(path):
    b = open(path, 'rb').read()
    pe = struct.unpack_from('<I', b, 0x3c)[0]
    assert b[pe:pe + 4] == b'PE\0\0', 'not a PE file'
    nsec = struct.unpack_from('<H', b, pe + 6)[0]
    optsz = struct.unpack_from('<H', b, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from('<H', b, opt)[0]
    subsystem = struct.unpack_from('<H', b, opt + 68)[0]
    print('machine %#x  %s  subsystem %d (%s)' % (struct.unpack_from('<H', b, pe + 4)[0], 'PE32+' if magic == 0x20b else 'PE32',
          subsystem, {2: 'GUI', 3: 'console'}.get(subsystem, '?')))
    ddir = opt + (112 if magic == 0x20b else 96)
    rva, size = struct.unpack_from('<II', b, ddir + 2 * 8)
    secs = []
    for i in range(nsec):
        s = pe + 24 + optsz + 40 * i
        name = b[s:s + 8].rstrip(b'\0').decode()
        vsize, vaddr, rsize, raddr = struct.unpack_from('<IIII', b, s + 8)
        secs.append((name, vaddr, max(vsize, rsize), raddr))
    print('sections:', ', '.join(n for n, *_ in secs), ' file size', len(b))
    if not rva:
        print('no resources'); return
    def off(r):
        for n, va, sz, ra in secs:
            if va <= r < va + sz:
                return r - va + ra
        raise ValueError(hex(r))
    base = off(rva)
    def entries(o):
        named, ids = struct.unpack_from('<HH', b, o + 12)
        for i in range(named + ids):
            name, data = struct.unpack_from('<II', b, o + 16 + 8 * i)
            yield name, data
    for tname, tdata in entries(base):
        t = TYPES.get(tname, tname) if not tname & 0x80000000 else 'named'
        count = 0
        sub = base + (tdata & 0x7fffffff)
        for _ in entries(sub):
            count += 1
        print('  resource %-10s x%d' % (t, count))
        if t == 'VERSION':
            # dump the strings in the version block
            for _, d1 in entries(sub):
                for _, d2 in entries(base + (d1 & 0x7fffffff)):
                    drva, dsz = struct.unpack_from('<II', b, base + d2)
                    blob = b[off(drva):off(drva) + dsz]
                    txt = blob.decode('utf-16-le', 'replace')
                    import re
                    print('   ', [s for s in re.split('\x00+', txt) if len(s) > 1][:24])

if __name__ == '__main__':
    main(sys.argv[1])
