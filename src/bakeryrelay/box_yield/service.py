from collections import Counter
from dataclasses import replace
from math import isfinite
from .contracts import DeliveryPlan,Selection
from .scoring import utility,postprocess

BUSINESS_MIX=0.85
REPEAT_COST=0.06


def eligible_options(eligibility,brief):
    for receiver in eligibility.admitted:
        evidence=receiver.evidence.copy()
        value,calc=utility(receiver.business_row,brief,evidence)
        if not isfinite(value) or value<0 or value>1+1e-10:
            raise ValueError(f'无效可比得分 {receiver.key}')
        confidence=value*BUSINESS_MIX+receiver.relevance*(1-BUSINESS_MIX)
        evidence.update(calc)
        yield DeliveryPlan(receiver.key,receiver.title,receiver.group,receiver.revision,confidence,receiver.relevance,value,evidence)


def interleave(options):
    waiting=dict((option.key,option) for option in options)
    seen=Counter()
    while waiting:
        rates={ref:receiver.score-REPEAT_COST*min(seen[receiver.group],2) for ref,receiver in waiting.items()}
        ref=min(rates,key=lambda key:(-rates[key],-waiting[key].utility,key))
        choice=waiting.pop(ref)
        info=choice.evidence|{'same_source_before':seen[choice.group]}
        yield replace(choice,score=max(0,rates[ref]),evidence=info)
        seen[choice.group]+=1


def select(brief,eligibility):
    full=tuple(interleave(eligible_options(eligibility,brief.surplus_lot)))
    chosen,overflow=full[:brief.top_k],full[brief.top_k:]
    return Selection(chosen,overflow,postprocess(chosen,brief.surplus_lot))


def text_baseline(eligibility,recall,cutoff):
    supported=frozenset(allocation.key for allocation in eligibility.admitted)
    indices=(key for key in recall.channels.get('text',()) if key in supported)
    from itertools import islice
    return list(islice(indices,cutoff))

TRADEOFF_FIELDS = (('assigned_servings', 'allocatable_servings'),
 ('unassigned_boxes', 'unused_case_boxes'))


def shortlist_tradeoffs(selection):
    cards=[]
    offering=selection.ordered
    for idea in offering:
        entry={'candidate':idea.key,'group':idea.group}
        for key, label in TRADEOFF_FIELDS:
            entry[label]=idea.evidence[key]
        entry['rank_score']=round(idea.score,6)
        entry['business_weight']=round(idea.utility,6)
        cards.append(entry)
    if not offering:
        return {'leading':None,'score_margin':None,'review_options':[]}
    lead,*remaining=offering
    margin=max(0,lead.score-remaining[0].score) if remaining else None
    return {'leading':lead.key,'score_margin':round(margin,6) if margin is not None else None,
            'review_options':cards,'fallback_sources':sorted({allocation.group for allocation in remaining if allocation.group!=lead.group})}
