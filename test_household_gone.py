"""A household id that Sonos no longer knows (410) is found again by its speaker.

16 Dec 2026: West Harlem's stored household answered 410 ERROR_RESOURCE_GONE from 12 Dec.
"""
import re

import alerts
import run
import sonos

failures = []


def check(label, ok):
    print(('  PASS  ' if ok else '  FAIL  ') + label)
    if not ok:
        failures.append(label)


GONE = sonos.SonosError('GET https://x/households/OLD/groups -> 410 {"errorCode":"ERROR_RESOURCE_GONE"}')
SPK = 'RINCON_347E5C15456601400'
HOUSEHOLDS = [{'id': 'Sonos_other'}, {'id': 'Sonos_new'}]
GROUPS = {'Sonos_other': {'groups': [{'id': 'g_o', 'playerIds': ['RINCON_X']}]},
          'Sonos_new': {'groups': [{'id': 'g_n', 'playerIds': [SPK]}]}}

orig = (sonos.groups, sonos.households)


def fake(houses, groups_map):
    def g(sid, hid):
        if hid == 'OLD':
            raise GONE
        return groups_map[hid]
    sonos.groups, sonos.households = g, lambda sid: houses


try:
    print('--- 410: rediscovered by speaker ---')
    fake(HOUSEHOLDS, GROUPS)
    store = {'id': 'west', 'name': 'West Harlem', 'household': 'OLD', 'group': 'old_g', 'speaker': SPK}
    note = run.point_at_the_live_group(store)
    check('household replaced', store['household'] == 'Sonos_new')
    check('group replaced', store['group'] == 'g_n')
    check('plain words', 'new id; found it by its speaker' in note and '2 households' in note)
    check('no ids or serials printed', not re.search(r'RINCON|Sonos_|OLD', note))
    check('is not a problem line', 'HOUSEHOLD GONE' not in note)

    print('--- 404 counts the same ---')
    check('404 is gone', sonos.is_gone(sonos.SonosError('GET x -> 404 {}')))
    check('500 is not', not sonos.is_gone(sonos.SonosError('GET x -> 500 {}')))

    print('--- no household holds the speaker ---')
    fake([{'id': 'Sonos_other'}], GROUPS)
    store = {'id': 'west', 'name': 'West Harlem', 'household': 'OLD', 'group': 'old_g', 'speaker': SPK}
    note = run.point_at_the_live_group(store)
    check('household untouched', store['household'] == 'OLD')
    check('says HOUSEHOLD GONE with the count', 'HOUSEHOLD GONE' in note and 'none of the 1' in note)
    check('no ids printed', not re.search(r'RINCON|Sonos_', note))

    print('--- no households at all ---')
    fake([], GROUPS)
    check('still HOUSEHOLD GONE', 'HOUSEHOLD GONE' in run.point_at_the_live_group(dict(store)))

    print('--- normal path unchanged ---')
    sonos.groups = lambda sid, hid: {'groups': [{'id': 'g_same', 'playerIds': [SPK]}]}
    store = {'id': 'west', 'household': 'Sonos_ok', 'group': 'g_same', 'speaker': SPK}
    check('nothing to say', run.point_at_the_live_group(store) is None)
    store['group'] = 'stale'
    check('group change still reported', 'found it again by its speaker' in run.point_at_the_live_group(store))
    def boom(sid, hid):
        raise sonos.SonosError('GET x -> 500 {}')
    sonos.groups = boom
    check('other errors fall back as before',
          'Falling back to the stored group' in run.point_at_the_live_group(dict(store)))
finally:
    sonos.groups, sonos.households = orig

print('--- the alert ---')
status = {'ok': False, 'stores_switched_on_but_unreachable': [],
          'problems': ['West Harlem, 3600 Broadway: HOUSEHOLD GONE',
                       'West Harlem, 3600 Broadway: COULD NOT REACH SONOS']}
faults = alerts.build_faults('FAULT', status)
check('one fault, not two', len(faults) == 1 and faults[0]['key'].endswith('--household-gone'))
text = alerts.message(faults, 1797000000)
check('plain sentence', 'The speaker is online but no longer in the Sonos account the music job uses' in text)
check('names the one thing needed', 'one Sonos sign-in for that shop to reconnect' in text)
check('no codes or ids', not re.search(r'\b\d{3}\b|ERROR_|GONE|RINCON|http', text))

print()
print('all cases correct' if not failures else '%d FAILING' % len(failures))
raise SystemExit(1 if failures else 0)
