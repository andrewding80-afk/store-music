"""Make Andrew's phone buzz when the store music has a real fault. Runs on the Mac mini.

Written 2026-09-13; rewritten 2026-12-16. The music-job-health task runs:

    python3 check_status.py > /tmp/music-status.txt; code=$?
    if [ $code -eq 1 ]; then python3 push_alert.py < /tmp/music-status.txt; fi

What changed: it used to send the raw log (URLs, speaker serials, error codes) and sent it
again on every check. Now (Bible law 4, Andrew 2026-10-10 and 2026-10-30) it sends one
plain message per fault, once, and not again until the fault has cleared and come back.
The raw text goes to last-alert-detail.txt on the mini, never to the phone.

It sends through the "Store music" Pushover application. The two key files sit beside this
script and are on the ignore list. Reading and sending only: nothing here touches a speaker.
"""
import sys
import urllib.parse
import urllib.request
import os

import alerts

HERE = os.path.dirname(os.path.abspath(__file__))
HIGH = 1


def read_key(name):
    with open(os.path.join(HERE, name)) as f:
        return f.read().strip()


def send(title, text):
    fields = {
        'token': read_key('pushover-app-token.txt'),
        'user': read_key('pushover-user-key.txt'),
        'title': title,
        'message': text[:1024],
        'priority': HIGH,
    }
    request = urllib.request.Request('https://api.pushover.net/1/messages.json',
                                     data=urllib.parse.urlencode(fields).encode(), method='POST')
    with urllib.request.urlopen(request, timeout=60) as response:
        response.read()


def tell(faults, since, state_path=None, detail_path=None, raw='', sender=send):
    """Tell Andrew about faults not yet told. Returns True if a push went out."""
    state = alerts.load(state_path)
    state = alerts.clear_gone(faults, state)           # a fault that went away may be told again
    if raw:
        with open(detail_path or alerts.DETAIL_FILE, 'w', encoding='utf-8') as f:
            f.write(raw)
    fresh = alerts.untold(faults, state)
    if not fresh:
        alerts.save(state, state_path)
        return False
    sender('Store music', alerts.message(fresh, since))   # raises if Pushover refuses: then nothing is marked
    alerts.save(alerts.mark_told(fresh, state), state_path)
    return True


def main():
    import check_status
    raw = sys.stdin.read()
    state, faults, since = check_status.report()
    if state == 'OK':
        print('Nothing to report.')
        return 0
    if tell(faults, since, raw=raw):
        print('Pushover accepted the alert.')
    else:
        print('Andrew was already told about this fault; nothing sent.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
