"""One plain push per fault, never twice, again after it clears; no log text on the phone."""
import os
import re
import tempfile

import alerts
import push_alert
import sonos

failures = []


def check(label, ok):
    print(('  PASS  ' if ok else '  FAIL  ') + label)
    if not ok:
        failures.append(label)


STATUS = {'ok': False, 'problems': ['West Harlem, 3600 Broadway: COULD NOT REACH SONOS'],
          'stores_switched_on_but_unreachable': [], 'run_url': 'https://github.com/x/y/actions/runs/1'}
RAW = ('West Harlem: could not ask Sonos (GET https://api.ws.sonos.com/control/api/v1/households/Sonos_Sz) '
       'groups/RINCON_347E5C15456601400:2474565580/playback -> 410 {"errorCode":"ERROR_RESOURCE_GONE"}')
SINCE = 1797000000

tmp = tempfile.mkdtemp()
state_path, detail_path = os.path.join(tmp, 's.json'), os.path.join(tmp, 'd.txt')
sent = []


def sender(title, text):
    sent.append(text)


def run_once(status=STATUS, state='FAULT'):
    faults = alerts.build_faults(state, status)
    return push_alert.tell(faults, SINCE, state_path, detail_path, RAW, sender)


print('--- the same fault, seven checks running: exactly one push ---')
results = [run_once() for _ in range(7)]
check('first check sends', results[0] is True)
check('the other six send nothing', results[1:] == [False] * 6)
check('exactly one push in total', len(sent) == 1)

print('--- cleared, then it comes back: one new push ---')
alerts.save(alerts.clear_gone([], alerts.load(state_path)), state_path)   # what a healthy check does
check('recurrence sends again', run_once() is True)
check('and only once more', run_once() is False and len(sent) == 2)

print('--- a different store failing is a new fault ---')
other = dict(STATUS, problems=STATUS['problems'] + ["Hell's Kitchen, 354 West 44th: COULD NOT REACH SONOS"])
check('new store sends', run_once(other) is True)
check('the push names only the new store',
      "Hell's Kitchen" in sent[-1] and 'West Harlem' not in sent[-1])

print('--- the words on the phone ---')
text = '\n'.join(sent)
check('no web addresses', 'http' not in text and 'api.' not in text)
check('no speaker serials', not re.search(r'RINCON|Sonos_', text))
check('no error codes', not re.search(r'\b\d{3}\b|ERROR_|GONE', text))
check('says what to do', 'plugged in and on Wi-Fi' in sent[0])
check('says since when', 'since' in sent[0])

print('--- the raw log is kept for the fixer, not sent ---')
check('detail file holds the raw log', 'RINCON' in open(detail_path).read())

print('--- a push that fails is not marked told ---')
def broken(title, text):
    raise OSError('no network')
alerts.save({}, state_path)
try:
    push_alert.tell(alerts.build_faults('FAULT', STATUS), SINCE, state_path, detail_path, RAW, broken)
except OSError:
    pass
check('so the next check tries again', alerts.load(state_path) == {} and run_once() is True)

print('--- Sonos errors are summarised without the address ---')
e = sonos.SonosError('GET https://api.ws.sonos.com/control/api/v1/households/Sonos_Sz -> 404 {"errorCode":"ERROR_X","reason":"nope"}')
check('code and reason kept', sonos.short_error(e) == 'HTTP 404 ERROR_X nope')
check('no URL in the summary', 'http' not in sonos.short_error(e))

print()
print('all cases correct' if not failures else '%d FAILING' % len(failures))
raise SystemExit(1 if failures else 0)
