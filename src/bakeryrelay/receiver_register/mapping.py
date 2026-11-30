from functools import singledispatch
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import math

from .contracts import Isolation, ReceiverEntry, ReceiverManifest

SCHEMA = {'food': ['text'],
 'declines': ['text'],
 'opens': 'int',
 'closes': 'int',
 'travel': 'int',
 'max_units': 'int',
 'hold': 'int',
 'distance': 'number'}


def utc(value):
    if not isinstance(value,str):
        raise ValueError('记录缺少带时区时间')
    when=datetime.fromisoformat(value.replace('Z','+00:00'))
    if when.utcoffset() is None:
        raise ValueError('记录时间无时区')
    return when


def canonical(data):
    return json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def atomic(value, expected):
    match expected:
        case 'bool':
            return value is True or value is False
        case 'text':
            return isinstance(value,str) and 0<len(value.strip()) and len(value)<=640
        case 'int':
            return type(value) is int and value in range(1_000_000_001)
        case 'number':
            return type(value) in {int,float} and math.isfinite(value) and 0<=value<=10**9
    return False


@singledispatch
def conforms(expected,value):
    return atomic(value,expected)


@conforms.register(list)
def array_spec(expected,value):
    return isinstance(value,list) and len(value)<=48 and all(conforms(expected[0],element) for element in value)


@conforms.register(tuple)
def pair_spec(expected,value):
    if not isinstance(value,list) or len(value)!=len(expected):
        return False
    return all(conforms(description,element) for description,element in zip(expected,value))


def matches(value,spec):
    return conforms(spec,value)


def record(ref,entry,release,left,right):
    raw=entry.get('facts')
    if not isinstance(raw,dict):
        raise ValueError('业务字段缺失或类型异常')
    selected={}
    for column,description in SCHEMA.items():
        actual=raw.get(column)
        if not conforms(description,actual):
            raise ValueError('业务字段缺失或类型异常')
        selected[column]=actual
    problems=verify_facts(selected)
    if problems:
        raise ValueError('、'.join(problems))
    facets=tuple(entry.get(name) for name in ('title','index_text','group'))
    if any(not atomic(text,'text') for text in facets):
        raise ValueError('需完整登记描述字段')
    return ReceiverEntry(ref,entry['revision'],release,left,right,entry['status'],*facets,selected)


def materialize(records,as_of):
    candidates=defaultdict(list)
    flags=set()
    for event in records:
        if not isinstance(event,dict) or not matches(event.get('id'),'text'):
            flags.add(('未标识记录','标识缺失'))
            continue
        key=event['id']
        try:
            published=utc(event.get('published_at'))
            if published>as_of:
                continue
            start=utc(event.get('effective_from'))
            end=utc(event['effective_to']) if event.get('effective_to') is not None else None
            if end is not None and start>=end:
                raise ValueError('生效区间倒置')
            revision=event.get('revision')
            if type(revision) is not int or revision<1 or event.get('status') not in ('live','retired'):
                raise ValueError('修订或状态无效')
            if start<=as_of and (end is None or as_of<end):
                candidates[key].append((revision,published,start,end,event))
        except (ValueError,OverflowError) as error:
            flags.add((key,str(error)))
    visible=[]
    for key,versions in sorted(candidates.items()):
        newest=max((allocation[0],allocation[1]) for allocation in versions)
        current=[allocation for allocation in versions if allocation[:2]==newest]
        try:
            if len({canonical(allocation[4]) for allocation in current})>1:
                raise ValueError('同一修订存在冲突')
            _,published,start,end,event=current[0]
            if event['status']=='retired':
                flags.add((key,'已下架'))
                continue
            visible.append(record(key,event,published,start,end))
        except (TypeError,ValueError) as error:
            flags.add((key,str(error)))
    seal=hashlib.sha256(canonical([(v.key,v.revision,v.title,v.group,v.index_text,v.facts) for v in visible]).encode()).hexdigest()
    return ReceiverManifest(tuple(visible),tuple(Isolation(*flag) for flag in sorted(flags)),seal)


def verify_facts(receiver):
    checks=[(0<=receiver['opens']<receiver['closes']<=1440,'收货窗口非法'),
            (receiver['hold']<=1440,'最低保质窗异常'),
            (bool(receiver['food']),'缺少接收品类')]
    return [label for allowed,label in checks if not allowed]
