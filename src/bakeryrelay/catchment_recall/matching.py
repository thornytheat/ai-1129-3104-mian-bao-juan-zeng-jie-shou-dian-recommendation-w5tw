from ..surplus_descriptor.service import tokenize
from collections import Counter
from math import log1p,sqrt


def shingles(raw):
    boundary=' '.join(value.term for value in tokenize(raw) if value.end-value.start==1 or len(value.term)>2)
    compact=boundary.replace(' ','')
    return Counter(compact[j:j+3] for j in range(len(compact)-2))


def lexical(request, records):
    query_tokens=request.distinct_terms
    query_shingles=shingles(request.text)
    if not query_tokens:
        return {}
    results={}
    for record in records:
        compatible_kitchen=shingles(record.index_text)
        terms={token.term for token in tokenize(record.title+' '+record.index_text)}
        common=query_tokens&terms
        overlap=sum((query_shingles&compatible_kitchen).values())
        size=sqrt(sum(query_shingles.values())*sum(compatible_kitchen.values()))
        similarity=overlap/size if size else 0
        result=.70*len(common)/len(query_tokens)+.30*similarity
        if result:
            results[record.key]=result
    return results


def handoff(ready, travel, opening):
    return max(opening,ready+travel)+8


def fit_boxes(boxes, units, shelf):
    if boxes<=0 or units<=0 or shelf<0:
        return 0
    return min(boxes,shelf//units)


def signal(receiver, request, world):
    goods = set(request['goods']); overlap = goods.intersection(receiver['food'])
    finish = handoff(request['ready'],receiver['travel'],receiver['opens'])
    boxes = fit_boxes(request['boxes'],request['units'],receiver['max_units'])
    return len(overlap)/(1+receiver['distance']/5)+boxes/max(1,request['boxes']), {
        'accepted_goods':sorted(overlap),'handoff_minute':finish,'fit_boxes':boxes,
        'remaining_minutes':request['expiry']-finish,'declined_allergens':sorted(set(request['allergens'])&set(receiver['declines'])),
    }
