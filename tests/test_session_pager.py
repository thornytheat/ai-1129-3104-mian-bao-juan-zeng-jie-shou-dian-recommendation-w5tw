from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from bakeryrelay.api import app
from bakeryrelay.box_yield.contracts import DeliveryPlan
from bakeryrelay.box_yield.service import REPEAT_COST
from bakeryrelay.flow import run_search
from bakeryrelay.session_pager.aging import AGING_CAP, AGING_STEP, aging_bonus, rank_pending
from bakeryrelay.session_pager.service import decode_ticket, open_session, turn_page
from bakeryrelay.settings import case_records, source_records
from bakeryrelay.surplus_descriptor.contracts import RequestError

client = TestClient(app)


def paged_document(size=1):
    document = deepcopy(case_records()[0]['request'])
    document['top_k'] = size
    return document


def walk(document, events, limit=40):
    pages = []
    receipt = open_session(document, events)
    pages.append(receipt)
    while receipt['next_cursor'] is not None and len(pages) < limit:
        receipt = turn_page(receipt['next_cursor'], events)
        pages.append(receipt)
    return pages


def emitted_ids(pages):
    return [row['id'] for page in pages for row in page['results']]


def retire(events, site, revision, published='2026-11-29T10:00:00+08:00'):
    adjusted = deepcopy(events)
    template = next(row for row in adjusted if row.get('id') == site)
    adjusted.append(template | {'revision': revision, 'published_at': published, 'status': 'retired'})
    return adjusted


def newcomer(site, group=None):
    return {'id': site, 'revision': 1, 'published_at': '2026-11-29T10:00:00+08:00',
            'effective_from': '2026-11-20T08:00:00+08:00', 'effective_to': None, 'status': 'live',
            'title': f'新放行站点{site}', 'index_text': '社区 餐包 无坚果', 'group': group or f'组{site}',
            'facts': {'food': ['餐包', '面包'], 'declines': [], 'opens': 0, 'closes': 1440,
                      'travel': 5, 'max_units': 400, 'hold': 0, 'distance': 0.4}}


def test_paging_walks_entire_roster_exactly_once():
    events = source_records()
    pages = walk(paged_document(1), events)
    assert len(pages) == 4
    assert pages[-1]['done'] and pages[-1]['next_cursor'] is None
    assert pages[-1]['pending_total'] == 0
    ids = emitted_ids(pages)
    assert len(set(ids)) == len(ids)
    single = run_search(paged_document(1), events)
    assert set(ids) == {plan.key for plan in single.selection.ordered + single.selection.alternatives}


def test_stable_directory_pages_match_single_shot_sequence():
    events = source_records()
    single = run_search(paged_document(2), events)
    expected = [plan.key for plan in single.selection.ordered + single.selection.alternatives]
    pages = walk(paged_document(2), events)
    assert emitted_ids(pages) == expected
    assert [row['rank'] for page in pages for row in page['results']] == [1, 2, 3, 4]


def test_retry_with_same_cursor_returns_same_page():
    events = source_records()
    first = open_session(paged_document(2), events)
    again = turn_page(first['next_cursor'], events)
    repeated = turn_page(first['next_cursor'], events)
    assert again == repeated


def test_interrupted_resume_from_saved_cursor():
    events = source_records()
    reference = walk(paged_document(1), events)
    opening = open_session(paged_document(1), events)
    second = turn_page(opening['next_cursor'], events)
    # 中断后只保留第二页返回的凭证，凭它继续应拿到与未中断一致的后续页
    resumed = [second]
    receipt = second
    while receipt['next_cursor'] is not None:
        receipt = turn_page(receipt['next_cursor'], events)
        resumed.append(receipt)
    assert resumed == reference[1:]
    assert emitted_ids(resumed) == emitted_ids(reference)[1:]


def test_retired_site_is_pruned_from_pending():
    events = source_records()
    first = open_session(paged_document(1), events)
    assert first['results'][0]['id'] == 'D-15'
    adjusted = retire(events, 'D-11', revision=3)
    second = turn_page(first['next_cursor'], adjusted)
    assert second['directory_changed']
    assert {'id': 'D-11', 'reason': '已下架'} in second['pruned']
    pages = [first, second]
    receipt = second
    while receipt['next_cursor'] is not None:
        receipt = turn_page(receipt['next_cursor'], adjusted)
        pages.append(receipt)
    ids = emitted_ids(pages)
    assert 'D-11' not in ids
    assert sorted(ids) == ['D-15', 'D-32', 'D-41']
    assert pages[-1]['done']


def test_emitted_site_never_repeats_after_directory_update():
    events = source_records()
    first = open_session(paged_document(1), events)
    emitted = first['results'][0]['id']
    adjusted = deepcopy(events)
    template = next(row for row in adjusted if row.get('id') == emitted)
    improved = deepcopy(template)
    improved['revision'] = 2
    improved['published_at'] = '2026-11-29T10:00:00+08:00'
    improved['facts'] = improved['facts'] | {'max_units': 500, 'distance': 0.1}
    adjusted.append(improved)
    pages = [first]
    receipt = first
    while receipt['next_cursor'] is not None:
        receipt = turn_page(receipt['next_cursor'], adjusted)
        pages.append(receipt)
    ids = emitted_ids(pages)
    assert ids.count(emitted) == 1
    assert len(set(ids)) == len(ids) == 4


def test_newly_admitted_site_joins_pending_once():
    events = source_records()
    first = open_session(paged_document(1), events)
    adjusted = deepcopy(events) + [newcomer('D-90')]
    second = turn_page(first['next_cursor'], adjusted)
    assert second['directory_changed']
    assert second['joined'] == ['D-90']
    pages = [first, second]
    receipt = second
    while receipt['next_cursor'] is not None:
        receipt = turn_page(receipt['next_cursor'], adjusted)
        pages.append(receipt)
    ids = emitted_ids(pages)
    assert ids.count('D-90') == 1
    assert len(set(ids)) == len(ids) == 5
    assert pages[-1]['done']


def synthetic_plan(key, score, group='g'):
    return DeliveryPlan(key, key, group, 1, score, score, score, {})


def test_newcomer_may_lead_early_pages_but_waiter_wins_by_cap():
    old, new = synthetic_plan('old', 0.30), synthetic_plan('new', 0.90)
    first_page = list(rank_pending([old, new], {'old': 0, 'new': 1}, page=1, group_counts={}))
    assert [plan.key for plan, _, _ in first_page] == ['new', 'old']
    later = list(rank_pending([old, new], {'old': 0, 'new': 1 + AGING_CAP}, page=1 + AGING_CAP, group_counts={}))
    assert [plan.key for plan, _, _ in later] == ['old', 'new']


def test_aging_cap_covers_worst_case_score_spread():
    assert aging_bonus(AGING_CAP) > 1 + 2 * REPEAT_COST
    assert aging_bonus(0) == 0
    assert aging_bonus(AGING_CAP + 100) == aging_bonus(AGING_CAP) == AGING_STEP * AGING_CAP


def test_continuous_newcomers_cannot_starve_waiter():
    events = source_records()
    receipt = open_session(paged_document(1), events)
    pages = [receipt]
    adjusted = deepcopy(events)
    for wave in range(6):
        adjusted = adjusted + [newcomer(f'D-9{wave}')]
        receipt = turn_page(receipt['next_cursor'], adjusted)
        pages.append(receipt)
    while receipt['next_cursor'] is not None and len(pages) < 40:
        receipt = turn_page(receipt['next_cursor'], adjusted)
        pages.append(receipt)
    ids = emitted_ids(pages)
    assert pages[-1]['done']
    assert len(set(ids)) == len(ids) == 10
    assert 'D-41' in ids  # 最早就在等的弱候选最终仍被发出


def test_cursor_tampering_is_rejected():
    first = open_session(paged_document(1), source_records())
    token = first['next_cursor']
    decoded = decode_ticket(token)
    assert decoded.page == 1 and decoded.emitted == ('D-15',)
    for bad in ('', 'not-a-cursor', token[:-2] + ('A' if token[-2] != 'A' else 'B')):
        with pytest.raises(RequestError):
            turn_page(bad, source_records())


def test_paged_endpoints_walk_roster_and_validate_cursor():
    document = paged_document(2)
    first = client.post('/api/v1/search/pages', json=document)
    assert first.status_code == 200
    body = first.json()
    assert body['page'] == 0 and not body['done'] and body['next_cursor']
    seen = [row['id'] for row in body['results']]
    cursor = body['next_cursor']
    while cursor:
        nxt = client.post('/api/v1/search/pages/next', json={'cursor': cursor})
        assert nxt.status_code == 200
        body = nxt.json()
        seen += [row['id'] for row in body['results']]
        cursor = body['next_cursor']
    assert seen == ['D-15', 'D-11', 'D-32', 'D-41']
    assert body['done'] and body['pending_total'] == 0
    assert client.post('/api/v1/search/pages/next', json={}).status_code == 422
    corrupted = client.post('/api/v1/search/pages/next', json={'cursor': body['next_cursor'] or '@@@'})
    assert corrupted.status_code == 422
