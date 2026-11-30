import base64
import hashlib
import json
from collections import Counter
from itertools import islice

from ..flow import run_search
from ..receiver_register.mapping import canonical
from ..surplus_descriptor.contracts import RequestError
from .aging import aging_bonus, rank_pending
from .contracts import PageTicket

CURSOR_VERSION = 1


def encode_ticket(ticket):
    data = {'v': CURSOR_VERSION, 'query': ticket.query, 'emitted': list(ticket.emitted),
            'groups': ticket.groups, 'waiting': ticket.waiting, 'page': ticket.page, 'stamp': ticket.stamp}
    digest = hashlib.sha256(canonical(data).encode('utf-8')).hexdigest()[:24]
    envelope = canonical({'data': data, 'digest': digest}).encode('utf-8')
    return base64.urlsafe_b64encode(envelope).decode('ascii').rstrip('=')


def decode_ticket(token):
    try:
        raw = base64.urlsafe_b64decode(token + '=' * (-len(token) % 4))
        envelope = json.loads(raw)
        data = envelope['data']
        digest = hashlib.sha256(canonical(data).encode('utf-8')).hexdigest()[:24]
        if digest != envelope['digest']:
            raise ValueError('摘要不符')
        return _checked(data)
    except (TypeError, ValueError, KeyError):
        raise RequestError({'cursor': '翻页凭证无效或已损坏'}) from None


def _checked(data):
    if not isinstance(data, dict) or data.get('v') != CURSOR_VERSION:
        raise ValueError('凭证版本不符')
    query, emitted = data['query'], data['emitted']
    groups, waiting = data['groups'], data['waiting']
    page, stamp = data['page'], data['stamp']
    if not isinstance(query, dict):
        raise ValueError('查询单缺失')
    if (not isinstance(emitted, list) or any(not isinstance(key, str) for key in emitted)
            or len(set(emitted)) != len(emitted)):
        raise ValueError('已发名单异常')
    for table in (groups, waiting):
        if (not isinstance(table, dict)
                or any(not isinstance(key, str) or type(count) is not int or count < 0 for key, count in table.items())):
            raise ValueError('进度计数异常')
    if type(page) is not int or page < 1 or not isinstance(stamp, str) or not stamp:
        raise ValueError('页号或名录戳异常')
    if set(emitted) & waiting.keys():
        raise ValueError('已发与待发重叠')
    return PageTicket(query, tuple(emitted), groups, waiting, page, stamp)


def open_session(document, events):
    """开启一次翻页检索：发出首页，并把剩余候选挂入待发名单。"""
    try:
        query = json.loads(canonical(document))
    except (TypeError, ValueError):
        raise RequestError({'request': '查询单需要可序列化的 JSON 对象'}) from None
    session = run_search(query, events)
    first = session.selection.ordered
    waiting = {plan.key: 0 for plan in session.selection.alternatives}
    groups = dict(Counter(plan.group for plan in first))
    ticket = PageTicket(query, tuple(plan.key for plan in first), groups, waiting, 1, session.view.stamp)
    items = [(plan, 0, plan.score) for plan in first]
    return _receipt(session, ticket, page=0, items=items, pruned=[], joined=[], changed=False)


def turn_page(token, events):
    """凭上一页凭证取下一页。每次续页按当前名录重算放行集合：

    已失效站点从待发名单剔除并说明理由，新放行站点补入待发，
    已发出站点不再重复出现。名录未变时同一凭证重试得到同一页。
    """
    ticket = decode_ticket(token)
    session = run_search(ticket.query, events)
    plans = {plan.key: plan for plan in (*session.selection.ordered, *session.selection.alternatives)}
    emitted = set(ticket.emitted)
    pending = {key: plan for key, plan in plans.items() if key not in emitted}
    entered = {key: ticket.waiting.get(key, ticket.page) for key in pending}
    pruned = [_explain(key, session) for key in sorted(ticket.waiting.keys() - plans.keys())]
    joined = sorted(key for key in pending if key not in ticket.waiting)
    ranked = rank_pending(pending.values(), entered, ticket.page, ticket.groups)
    items = list(islice(ranked, session.request.top_k))
    served = {plan.key for plan, _, _ in items}
    groups = Counter(ticket.groups)
    groups.update(plan.group for plan, _, _ in items)
    waiting = {key: entered[key] for key in pending if key not in served}
    new_ticket = PageTicket(ticket.query, ticket.emitted + tuple(plan.key for plan, _, _ in items),
                            dict(groups), waiting, ticket.page + 1, session.view.stamp)
    return _receipt(session, new_ticket, page=ticket.page, items=items, pruned=pruned, joined=joined,
                    changed=session.view.stamp != ticket.stamp)


def _explain(key, session):
    isolated = {row.key: row.reason for row in session.view.isolated}
    if key in isolated:
        return {'id': key, 'reason': isolated[key]}
    rejected = {row.key: row.reasons for row in session.eligibility.rejected}
    if key in rejected:
        return {'id': key, 'reason': '、'.join(rejected[key])}
    if key not in {hit.key for hit in session.recall.results}:
        return {'id': key, 'reason': '召回结果不再覆盖'}
    return {'id': key, 'reason': '当前快照不再可见'}


def _entry(plan, rank, waited, rate):
    entry = plan.as_receipt(rank)
    entry['score'] = round(max(0.0, rate), 6)
    entry['waited_pages'] = waited
    entry['aging_bonus'] = round(aging_bonus(waited), 6)
    return entry


def _receipt(session, ticket, page, items, pruned, joined, changed):
    done = not ticket.waiting
    emitted_before = len(ticket.emitted) - len(items)
    results = [_entry(plan, emitted_before + offset, waited, rate)
               for offset, (plan, waited, rate) in enumerate(items, 1)]
    return {'page': page, 'page_size': session.request.top_k, 'results': results,
            'emitted_total': len(ticket.emitted), 'pending_total': len(ticket.waiting), 'done': done,
            'next_cursor': None if done else encode_ticket(ticket),
            'snapshot_stamp': session.view.stamp, 'directory_changed': changed,
            'pruned': pruned, 'joined': joined}
