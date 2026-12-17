"""Andrew, 2026-12-17: if music is turned back on at home by hand after the job's night
stop, the job leaves it alone until the next scheduled start. Nothing talks to Sonos."""
import sys
import types
import datetime

STATE = {'playing': False, 'container': None, 'played': [], 'volumes': [], 'paused': 0}


def fake_sonos():
    m = types.ModuleType('sonos')

    class SonosError(Exception):
        pass
    m.SonosError = SonosError
    m.now_playing = lambda s, g: {'container': {'name': STATE['container']}}
    m.playback_status = lambda s, g: {
        'playbackState': 'PLAYBACK_STATE_PLAYING' if STATE['playing'] else 'PLAYBACK_STATE_PAUSED'}
    m.find_favourite = lambda s, h, n: {'id': 'fav-%s' % n, 'name': n}
    m.play_favourite = lambda s, g, f: (STATE['played'].append(f), STATE.update(playing=True))
    m.pause = lambda s, g: (STATE.update(playing=False), STATE.update(paused=STATE['paused'] + 1))
    m.set_volume = lambda s, g, v: STATE['volumes'].append(v)
    m.group_volume = lambda s, g: {'volume': 30}
    m.players = lambda s, h: {'players': []}
    m.player_volume = lambda s, p: {'volume': 30}
    m.set_player_volume = lambda s, p, v: STATE['volumes'].append(v)
    m.groups = lambda s, h: {'groups': []}
    return m


sys.modules['sonos'] = fake_sonos()
import run        # noqa: E402
import schedule   # noqa: E402
import hand       # noqa: E402

run.time.sleep = lambda secs: None
run.fade_out = lambda store, lines: {}
run.restore_levels = lambda store, was, lines: None
run.regroup = lambda store, lines, unmute=False: None
run.levels_now = lambda s: ({}, {})
fails = []


def check(ok, what):
    print('%s %s' % ('PASS' if ok else 'FAIL', what))
    if not ok:
        fails.append(what)


def at(day, hh, mm):
    return datetime.datetime(2026, 9, day, hh, mm)


def main():
    cfg = schedule.load('config.json')
    home = [s for s in cfg['stores'] if s['id'] == 'home'][0]
    home['household'], home['group'] = 'Sonos_pretend', 'RINCON_pretend:1'
    shop = [s for s in cfg['stores'] if s['id'] == 'west-harlem'][0]
    check(not shop.get('keep_hand_changes_until_midnight'), 'shops do not keep hand changes')
    mem = hand.fresh('2026-09-09')
    home['_mem'] = mem

    def run_at(when, store=home):
        STATE.update(played=[], volumes=[], paused=0)
        lines, _t, _p, _a = run.check_store(cfg, store, when, True)
        return '\n'.join(lines)

    # 1. Job's own music at the start of the closed hours is stopped, and that is recorded.
    STATE.update(playing=True, container='Evening')
    run_at(at(9, 0, 5))
    check(STATE['paused'] == 1 and mem['night_stopped'], 'the job stops its own music at midnight')
    check(not mem['hands_off_until'], 'its own playback is not mistaken for a hand')

    # 2. Someone turns it on: left alone, no pause, no volume, no playlist, and it says so.
    STATE.update(playing=True, container='Bedtime')
    text = run_at(at(9, 0, 20))
    check('turned on by hand after the night stop' in text, 'it says plainly that it backs off')
    check(STATE['paused'] == 0 and not STATE['volumes'] and not STATE['played'], 'nothing is touched')
    until = mem['hands_off_until']
    check(until is not None and until.startswith('2026-09-09T09:00'), 'hands off until the morning start')

    # 3. Later runs that night: still alone; the memory crosses midnight is separate case.
    for hh, mm in ((1, 0), (3, 30), (8, 45)):
        text = run_at(at(9, hh, mm))
        check(STATE['paused'] == 0 and not STATE['volumes'] and not STATE['played'],
              'left alone at %02d:%02d' % (hh, mm))
    check('leaving it alone' in text, 'later runs log it too')

    # 4. Next scheduled start: control resumes and the hold clears.
    STATE.update(playing=True, container='Something else')
    run_at(at(9, 9, 5))
    check(mem['hands_off_until'] is None and not mem['night_stopped'], 'hold clears at the next start')
    check(bool(STATE['played']), 'normal control resumes: the slot playlist is started')

    # 5. The hold survives the day turning at midnight; the job's own stop is still its own.
    m2, _ = hand.start_day({'day': '2026-09-08', 'night_stopped': True,
                            'hands_off_until': '2026-09-09T09:00:00'}, '2026-09-09')
    check(m2['hands_off_until'] == '2026-09-09T09:00:00' and m2['night_stopped'],
          'the hold carries over midnight')

    # 6. Turned off by hand again: nothing to do, and it does not start anything.
    home['_mem'] = mem = hand.fresh('2026-09-09')
    mem['night_stopped'] = True
    STATE.update(playing=False, container='Bedtime')
    text = run_at(at(9, 2, 0))
    check(STATE['paused'] == 0 and not STATE['played'], 'quiet stays quiet')

    # 7. A dry run never records or backs off (no memory is given to it).
    home['_mem'] = None
    STATE.update(playing=True, container='Bedtime')
    lines, *_ = run.check_store(cfg, home, at(9, 2, 0), False)
    check('hand' not in '\n'.join(lines), 'a dry run is unchanged')

    print()
    if fails:
        print('%d CHECK%s FAILED.' % (len(fails), '' if len(fails) == 1 else 'S'))
        return 1
    print('All checks passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
