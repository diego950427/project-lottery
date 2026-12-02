"""Server-owned lottery state. No browser may submit a replacement state."""
from copy import deepcopy
from datetime import datetime, timezone
import secrets
import json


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


def import_legacy(original, saved):
    """Validate the old browser envelope and adopt it only into an unused game."""
    def invalid():
        raise GameError('舊版進度不完整或與目前名單不同，未匯入任何資料。')

    if (original['phase'] != 'idle' or original['round'] != 0 or original['roundSize'] != 0
            or original['history'] or original['slots'] or original['hand']
            or original['remaining'] != [g['id'] for g in original['roster']]):
        raise GameError('共用牌局已開始，不能覆寫現有進度。')
    if not isinstance(saved, dict) or type(saved.get('version')) is not int or saved['version'] != 3:
        invalid()
    draft = saved.get('state')
    if not isinstance(draft, dict) or not isinstance(saved.get('signature'), str):
        invalid()
    try:
        signature = json.loads(saved['signature'])
        canonical = lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
        expected = canonical(original['roster'])
        if canonical(signature) != expected or canonical(draft.get('roster')) != expected:
            invalid()
    except (ValueError, TypeError):
        invalid()
    if any(not isinstance(draft.get(key), list) for key in ('history', 'slots', 'remaining', 'hand')):
        invalid()
    round_number, count, round_size = draft.get('round'), draft.get('count'), draft.get('roundSize')
    phase = draft.get('phase')
    if (type(round_number) is not int or round_number < 0 or type(count) is not int
            or not 1 <= count <= 5 or type(round_size) is not int or not 0 <= round_size <= 5
            or phase not in ('idle', 'picking', 'revealing', 'complete')):
        invalid()
    ids = [g['id'] for g in original['roster']]
    known, seen, slot_ids = set(ids), set(), set()
    history, slots = [], []
    for item in draft['history']:
        if not isinstance(item, dict):
            invalid()
        group_id, item_round, order = item.get('id'), item.get('round'), item.get('order')
        if (type(group_id) is not int or group_id not in known or group_id in seen
                or type(item_round) is not int or not 1 <= item_round <= round_number
                or type(order) is not int or order != len(history) + 1):
            invalid()
        at = item.get('at', '')
        if not isinstance(at, str) or len(at) > 64:
            invalid()
        if at:
            try:
                if datetime.fromisoformat(at.replace('Z', '+00:00')).tzinfo is None:
                    invalid()
            except ValueError:
                invalid()
        entry = dict(id=group_id, round=item_round, order=order, absent=item.get('absent') is True, at=at)
        if type(item.get('reported')) is bool:
            entry['reported'] = item['reported']
        history.append(entry)
        seen.add(group_id)
    for slot in draft['slots']:
        if not isinstance(slot, dict):
            invalid()
        group_id, revealed = slot.get('id'), slot.get('revealed')
        if (type(group_id) is not int or group_id not in known or group_id in slot_ids
                or type(revealed) is not bool or revealed != (group_id in seen)):
            invalid()
        if revealed and next(h for h in history if h['id'] == group_id)['round'] != round_number:
            invalid()
        slot_ids.add(group_id)
        slots.append(dict(id=group_id, revealed=revealed))
    remaining = [group_id for group_id in ids if group_id not in seen and group_id not in slot_ids]
    def is_permutation(values, expected_ids):
        return (all(type(value) is int for value in values) and len(values) == len(expected_ids)
                and set(values) == set(expected_ids))
    if not is_permutation(draft['remaining'], remaining) or len(slots) > round_size:
        invalid()
    active = phase in ('picking', 'revealing')
    if phase == 'idle' and (slots or draft['hand'] or round_size):
        invalid()
    if phase == 'picking' and (len(slots) >= round_size or any(slot['revealed'] for slot in slots)):
        invalid()
    if phase == 'revealing' and (len(slots) != round_size or all(slot['revealed'] for slot in slots)):
        invalid()
    if phase == 'complete' and (not slots or len(slots) != round_size
                               or not all(slot['revealed'] for slot in slots) or draft['hand']):
        invalid()
    if active and (round_number < 1 or not is_permutation(draft['hand'], remaining)):
        invalid()
    if phase != 'idle' and round_number < 1:
        invalid()
    result = fresh(original['roster'], count)
    result.update(remaining=remaining, hand=draft['hand'].copy() if active else [],
                  slots=slots, history=history, round=round_number, roundSize=round_size, phase=phase)
    result['tokens'] = {str(group_id): secrets.token_hex(12) for group_id in result['hand']}
    return result


def advance(original, action, args):
    s = deepcopy(original)
    active = s['phase'] in ('picking', 'revealing')
    if not isinstance(args, dict):
        raise GameError('操作參數無效。')
    if action == 'importLegacy':
        return import_legacy(original, args.get('saved'))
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
