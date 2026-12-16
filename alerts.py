"""What Andrew is told about a music fault, in his words, and never twice.

Written 2026-12-16. On 16 Dec at 9:36am the phone got the raw run log (URLs, speaker
serial numbers, an error code) as a high priority push, and West Harlem had been
failing the same way since 12 Dec. Bible law 4: no failure reaches Andrew until
self-healing has run out; he hears once, in plain words: what stopped, what that means
for him, what was tried, the one thing needed. The raw log stays in a file on the mini.

A fault has a key (store + kind, never the wording). A key already told is not sent
again until it has cleared and then comes back. State is a small file beside this
script, kept off git.
"""
import datetime
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, 'alert-state.json')
DETAIL_FILE = os.path.join(HERE, 'last-alert-detail.txt')   # the raw log, for whoever fixes it


def _slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def short_store(name):
    """'West Harlem, 3600 Broadway' -> 'West Harlem'."""
    return name.split(',')[0].split('(')[0].strip()


def describe(problem):
    """One problem line ('Store: REASON') -> (key, sentence for Andrew)."""
    store, _, reason = problem.partition(': ')
    if not reason:
        store, reason = '', problem
    name = short_store(store) if store else 'The store music job'
    key_store = _slug(name)
    if 'COULD NOT BE CHECKED AT ALL' in reason:
        return (key_store + '--unchecked',
                'Music at %s could not be checked at all.' % name)
    if 'HOUSEHOLD GONE' in reason:
        return (key_store + '--household-gone',
                'Music at %s is not playing. The speaker is online but no longer in the Sonos '
                'account the music job uses. Someone may have set it up again in the Sonos app '
                'under a different account.' % name)
    if 'COULD NOT REACH SONOS' in reason or 'NOT REACHABLE' in reason:
        return (key_store + '--unreachable',
                "Music at %s is not playing. Sonos cannot reach the shop's speaker, "
                'which usually means it is unplugged or off the Wi-Fi.' % name)
    return (key_store + '--other', 'Music at %s has a problem.' % name)


def _day(epoch):
    d = datetime.datetime.fromtimestamp(epoch)
    return '%s %d %s' % (d.strftime('%a'), d.day, d.strftime('%b'))


def build_faults(state, status, since_epoch=None):
    """The current faults as [{'key', 'sentence'}], from the check's verdict.

    state: 'OK', 'STALE' or 'FAULT' (check_status.decide). status: the status.json dict or None.
    """
    if status is None:
        return [{'key': 'status--unreadable',
                 'sentence': 'I could not read the music job\'s report.'}]
    if state == 'STALE':
        return [{'key': 'job--stopped',
                 'sentence': 'The store music job has stopped running, so no shop is being looked after.'}]
    found = {}
    for problem in status.get('problems') or []:
        key, sentence = describe(problem)
        found.setdefault(key, sentence)
    for name in status.get('stores_switched_on_but_unreachable') or []:
        key, sentence = describe('%s: NOT REACHABLE' % name)
        found.setdefault(key, sentence)
    # A store whose household is gone also fails to reach Sonos; tell that once, not twice.
    for k in [k for k in found if k.endswith('--household-gone')]:
        found.pop(k[:-len('--household-gone')] + '--unreachable', None)
    if not found:
        found['job--other'] = 'The store music job reported a problem.'
    return [{'key': k, 'sentence': s} for k, s in sorted(found.items())]


def message(faults, since_epoch=None):
    """The one push: what stopped, what it means, what was tried, the one thing needed."""
    since = ' since %s' % _day(since_epoch) if since_epoch else ''
    lines = [f['sentence'] for f in faults]
    kinds = ' '.join(f['key'] for f in faults)
    lines.append('It has been failing%s. The job retries every 15 minutes and has not recovered.' % since)
    if 'household-gone' in kinds:
        lines.append('Needed from you: one Sonos sign-in for that shop to reconnect.')
    elif 'unreachable' in kinds:
        lines.append('Needed from you: ask the shop to check the Sonos speaker is plugged in and on Wi-Fi.')
    elif 'job--stopped' in kinds or 'status--unreadable' in kinds:
        lines.append('Needed from you: nothing yet. I will look at it from the Mac mini.')
    else:
        lines.append('Needed from you: nothing yet. I will look at it from the Mac mini.')
    return '\n'.join(lines)


# ---------------------------------------------------------------- what was already told

def load(path=None):
    try:
        with open(path or STATE_FILE, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(state, path=None):
    target = path or STATE_FILE
    tmp = target + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(state, f, indent=1, sort_keys=True)
    os.replace(tmp, target)


def untold(faults, state):
    return [f for f in faults if f['key'] not in state]


def mark_told(faults, state, now=None):
    stamp = (now or datetime.datetime.now()).isoformat(timespec='seconds')
    for f in faults:
        state[f['key']] = {'told': stamp}
    return state


def clear_gone(faults, state):
    """Forget faults that are no longer happening, so a recurrence is told again."""
    live = {f['key'] for f in faults}
    return {k: v for k, v in state.items() if k in live}
