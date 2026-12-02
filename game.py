"""Server-owned lottery state. No browser may submit a replacement state."""
from copy import deepcopy
from datetime import datetime, timezone
import secrets


class GameError(ValueError):
    pass


def fresh(roster, count=3):
    return dict(version=1, roster=deepcopy(roster), remaining=[g['id'] for g in roster],
                hand=[], slots=[], history=[], round=0, count=count, roundSize=0,
                phase='idle', tokens={}, gameId=secrets.token_hex(12))


def number(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise GameError('操作參數無效，請重試。')
    return value


def advance(original, action, args):
    s = deepcopy(original)
    active = s['phase'] in ('picking', 'revealing')
    if not isinstance(args, dict):
        raise GameError('操作參數無效。')
    if action == 'setCount':
        if active:
            raise GameError('這輪完成後才能更改張數。')
        s['count'] = number(args.get('count'), 1, 5)
    elif action == 'startRound':
        if active or not s['remaining']:
            raise GameError('請先完成目前這輪。')
        s['hand'] = s['remaining'].copy()
        secrets.SystemRandom().shuffle(s['hand'])
        s['tokens'] = {str(i): secrets.token_hex(12) for i in s['hand']}
        s['round'] += 1
        s['roundSize'] = min(s['count'], len(s['remaining']))
        s['slots'] = []
        s['phase'] = 'picking'
    elif action == 'reshuffle':
        if s['phase'] != 'picking':
            raise GameError('目前不能重新洗牌。')
        secrets.SystemRandom().shuffle(s['hand'])
    elif action == 'pick':
        if s['phase'] != 'picking':
            raise GameError('目前不能選牌。')
        i = number(args.get('index'), 0, len(s['hand']) - 1)
        group_id = s['hand'].pop(i)
        s['remaining'].remove(group_id)
        s['slots'].append(dict(id=group_id, revealed=False))
        if len(s['slots']) == s['roundSize']:
            s['phase'] = 'revealing'
    elif action == 'reveal':
        if s['phase'] != 'revealing':
            raise GameError('目前不能翻牌。')
        i = number(args.get('index'), 0, len(s['slots']) - 1)
        slot = s['slots'][i]
        if slot['revealed']:
            raise GameError('這張牌已揭曉。')
        slot['revealed'] = True
        s['history'].append(dict(id=slot['id'], round=s['round'], order=len(s['history']) + 1,
                                 absent=False, at=datetime.now(timezone.utc).isoformat()))
        if all(slot['revealed'] for slot in s['slots']):
            s['phase'] = 'complete'
            s['hand'] = []
    elif action == 'markAbsent':
        group_id = args.get('id')
        if type(group_id) is not int or type(args.get('value')) is not bool:
            raise GameError('缺席標記無效。')
        entry = next((h for h in s['history'] if h['id'] == group_id), None)
        if entry is None:
            raise GameError('只能標記已抽出的組別。')
        entry['absent'] = args['value']
    elif action == 'reset':
        if args.get('confirm') is not True:
            raise GameError('請先確認重開牌局。')
        s = fresh(s['roster'], s['count'])
    else:
        raise GameError('不支援這項操作。')
    return s


def project(s, revision):
    """Unrevealed identities and hidden order never leave the server."""
    result = {k: deepcopy(s[k]) for k in
              ('roster', 'history', 'round', 'count', 'roundSize', 'phase', 'gameId')}
    result['revision'] = revision
    result['remaining'] = list(range(len(s['remaining'])))
    result['hand'] = [s['tokens'][str(i)] for i in s['hand']]
    result['slots'] = [dict(id=slot['id'] if slot['revealed'] else None,
                            revealed=slot['revealed']) for slot in s['slots']]
    return result
