# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""Writes the same changes the game made when it gave the Snap Gun in a before/after pair of Xbox saves (GitHub #499).
Experimental: not yet tested on a console."""
from collections import namedtuple

import featurelib as fl
import guns
import money

FEATURE = 'giveTools'
SLOT_TOOL = money.joaat('slotid_tool')
STAT_ACQUIRED, STAT_UNIQUE = 'acquired', 'uniqueequipmentacquired'

Tool = namedtuple('Tool', 'name item award unlocks stat evidence')
TOOLS = {
    'snapgun': Tool('Snap Gun', money.joaat('tool_snap_gun'), 0x38da323f, ((money.joaat('tool_snap_gun'), 6),), 'snapgun', 'seen'),
    'keycloner': Tool('Key Cloner', money.joaat('tool_key_cloner'), 0x8970c92f,
                      ((money.joaat('tool_key_cloner'), 2), (0x05be160e, 6)), 'keycloner', 'seen'),   # 05be160e: unnamed, the game raised it with the Key Cloner
}


def _stats(b):
    """Prefers owner index 0 where a stat has several rows: the row the game changed for the Snap Gun."""
    import savedit
    groups, tables = savedit.stat_rows(fl.Save(b).text(money.SEC_STAT))
    where = {}
    for g, G in groups.items():
        for r in range(len(G['value'])):
            k = (tables['base'][G['base'][r]], tables['qual'][G['qual'][r]])
            if k not in where or G['owner'][r] == 0:
                where[k] = (g, r)
    return groups, tables, where


def _plan(b):
    import weaponunlocks
    s = fl.Save(b)
    _, invs = guns._inventories(s.text(money.SEC_INV))
    views, awards = {}, {}
    for who, _, nth in guns.CHARACTERS:
        try:
            views[who] = guns._view(invs[nth], who)
            aw = guns._award_ids(invs[nth], missing_ok=True)
        except (fl.FeatureError, IndexError) as e:
            raise fl.FeatureError('tools_layout', '%s: %s' % (who, e))
        awards[who] = set(aw[0]) if aw else None
    found, _ = weaponunlocks._lists(s)
    groups, _, where = _stats(b)
    out = {}
    for k, tool in TOOLS.items():
        have = {who: any(r['item'] == tool.item for r in v['rows']) for who, v in views.items()}
        got = {who: (tool.award in awards[who]) if tool.award and awards[who] is not None else None for who in views}
        loc = where.get((money.joaat(STAT_ACQUIRED), money.joaat(tool.stat)))
        acquired = bool(groups[loc[0]]['value'][loc[1]]) if loc else None
        unlocks = {u: found[u][2] for u, _ in tool.unlocks if u in found}
        out[k] = {'have': have, 'award': got, 'state': unlocks.get(tool.item), 'unlocks': unlocks, 'acquired': acquired}
    return out, views, invs


def read(b):
    base = {'feature': FEATURE, 'risk': 'experimental'}
    try:
        plan, _, _ = _plan(b)
    except fl.FeatureError as e:
        return dict(base, tools=[], problem=str(e))
    except (money.SaveError, ValueError, KeyError, TypeError, IndexError):
        return dict(base, tools=[], problem='tools_layout')
    tools = []
    for k, tool in TOOLS.items():
        p = plan[k]
        tools.append({'id': k, 'name': tool.name, 'item': fl.hexid(tool.item), 'award': fl.hexid(tool.award) if tool.award else None,
                      'evidence': tool.evidence, 'lucia': p['have']['lucia'], 'jason': p['have']['jason'],
                      'state': p['state'], 'acquired': p['acquired'], 'canGive': not all(p['have'].values())})
    return dict(base, tools=tools, problem=None)


def _give_rows_and_awards(b, todo, plan, views, invs, log):
    s = fl.Save(b)
    kits = {}
    for who in ('lucia', 'jason'):
        if any(TOOLS[k].award and plan[k]['award'][who] is None for k in todo):
            raise fl.FeatureError('tools_layout', '%s: no AwardIds' % who)
        rows = [(views[who]['root'], TOOLS[k].item, SLOT_TOOL, False) for k in todo if not plan[k]['have'][who]]
        awards = [TOOLS[k].award for k in todo if TOOLS[k].award and plan[k]['award'][who] is False]
        if rows or awards:
            kits[who] = {'rows': rows, 'off': [], 'awards': awards}
    if not kits:
        return b
    t2, _ = guns._write_kits(s.text(money.SEC_INV), invs, {w: views[w] for w in kits}, kits)
    s.set_text(money.SEC_INV, t2)
    for who, p in kits.items():
        log.append({'what': 'items', 'step': FEATURE, 'label': 'Tools given (%s, experimental)' % who.title(),
                    'from': '', 'to': len(p['rows']), 'owner': who, 'ids': [fl.hexid(r[1]) for r in p['rows']],
                    'awards': [fl.hexid(a) for a in p['awards']], 'experimental': True})
    return s.build()


def _mark_unlocked(b, todo, log):
    import weaponunlocks
    s = fl.Save(b)
    found, lists = weaponunlocks._lists(s)
    raised = {}
    for k in todo:
        for item, state in TOOLS[k].unlocks:
            if item in found and found[item][2] & state != state:
                n, pos, old = found[item]
                raised[item] = (n, pos, old, old | state)
    if not raised:
        return b
    log.append({'what': 'items', 'step': FEATURE + '_unlock', 'label': 'Tools marked given in the unlock lists',
                'from': '', 'to': len(raised), 'states': {fl.hexid(i): list(v[2:]) for i, v in raised.items()}})
    return weaponunlocks._write(b, s, raised, lists)


def _mark_acquired(b, todo, log):
    import savedit
    groups, _, where = _stats(b)
    changes, newly = [], 0
    for k in todo:
        loc = where.get((money.joaat(STAT_ACQUIRED), money.joaat(TOOLS[k].stat)))
        if loc is None:
            raise fl.FeatureError('tools_layout', 'no acquired / %s stat' % TOOLS[k].stat)
        g, r = loc
        G = groups[g]
        if not G['value'][r]:
            newly += 1
            changes.append({'group': g, 'row': r, 'base': G['base'][r], 'qual': G['qual'][r], 'owner': G['owner'][r],
                            'value': G['value'][r], 'newValue': True, 'label': '%s acquired' % TOOLS[k].name})
    if newly:
        loc = where.get((money.joaat(STAT_UNIQUE), 0))
        if loc is None:
            raise fl.FeatureError('tools_layout', 'no %s stat' % STAT_UNIQUE)
        g, r = loc
        G = groups[g]
        changes.append({'group': g, 'row': r, 'base': G['base'][r], 'qual': G['qual'][r], 'owner': G['owner'][r],
                        'value': G['value'][r], 'newValue': G['value'][r] + newly, 'label': 'Unique equipment acquired'})
    if not changes:
        return b
    b, stat_log = savedit._apply_section(b, money.SEC_STAT, savedit._apply_stats, changes, FEATURE)
    log += stat_log
    return b


def _check_given(b, todo):
    after, _, _ = _plan(b)
    for k in todo:
        p = after[k]
        if not all(p['have'].values()) or (TOOLS[k].award and not all(p['award'].values())) or p['acquired'] is not True \
                or any(p['unlocks'][u] & state != state for u, state in TOOLS[k].unlocks if u in p['unlocks']):
            raise fl.FeatureError('verify_failed')


def apply(b, choice):
    if not isinstance(choice, dict) or set(choice) - {'experimental', 'give'}:
        raise fl.FeatureError('bad_request')
    want = choice.get('give') or []
    if not isinstance(want, list) or any(k not in TOOLS for k in want):
        raise fl.FeatureError('bad_request')
    want = list(dict.fromkeys(want))
    if not want:
        return b, []
    if choice.get('experimental') is not True:
        raise fl.FeatureError('experimental_off', 'giving tools early is experimental')
    plan, views, invs = _plan(b)
    todo = [k for k in want if not all(plan[k]['have'].values())]
    if not todo:
        return b, []
    log = []
    out = _give_rows_and_awards(b, todo, plan, views, invs, log)
    out = _mark_unlocked(out, todo, log)
    out = _mark_acquired(out, todo, log)
    _check_given(out, todo)
    if log:
        log[0]['bytes'] = len(out) - len(b)
    return out, log
