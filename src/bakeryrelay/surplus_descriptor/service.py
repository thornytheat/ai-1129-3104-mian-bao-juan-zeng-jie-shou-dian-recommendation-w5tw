from .contracts import RequestError,SurplusOrder
from .parsing import tokenize,typed,instant,fragments,MAX_TEXT

FIELD_RULES={'goods': ('tags', '面包种类'),
 'allergens': ('tags', '标注过敏原'),
 'ready': ('int', '取货分钟'),
 'expiry': ('int', '保质截止分钟'),
 'boxes': ('int', '箱数'),
 'units': ('int', '每箱份数')}
BUSINESS_LIMITS={'ready': (0, 1439), 'expiry': (1, 2880), 'boxes': (1, 3000), 'units': (1, 96)}


def limit_top_k(value):
    if type(value) is int and 1<=value<=30:
        return value
    raise ValueError('应为 1 至 30 的整数')


def limit_search_phrase(value):
    if isinstance(value,str) and len(value)<=MAX_TEXT:
        return value
    raise ValueError('检索文本无效或超长')


def attempt(check,value,name,violations,fallback=None):
    try:
        return check(value)
    except ValueError as reason:
        violations[name]=str(reason)
        return fallback


def verify_attributes(form,issues):
    if not isinstance(form,dict):
        issues['criteria']='业务条件应为对象'
        return {}
    accepted={}
    for key in sorted(form.keys()-FIELD_RULES.keys()):
        issues.setdefault(key,'未知业务条件')
    for key,(kind,name) in FIELD_RULES.items():
        if key not in form:
            issues[key]='缺少'+name
            continue
        result=attempt(lambda value:typed(value,kind),form[key],key,issues)
        if result is None:
            continue
        if key in BUSINESS_LIMITS:
            low,high=BUSINESS_LIMITS[key]
            if not low<=result<=high:
                issues[key]=f'{name}超出登记范围'
        accepted[key]=result
    return accepted


def parse(form):
    if not isinstance(form,dict):
        raise RequestError({'request':'应提交 JSON 对象'})
    issues={}
    sizes=attempt(limit_top_k,form.get('top_k',8),'top_k',issues)
    words=attempt(limit_search_phrase,form.get('text',''),'text',issues)
    captured=attempt(instant,form.get('as_of'),'as_of',issues)
    values=verify_attributes(form.get('criteria'),issues)
    if issues:
        raise RequestError(issues)
    verify_business_fields(values)
    return SurplusOrder(words,captured,values,tokenize(words),sizes)


def describe_request(packet):
    spans=({'term':t.term,'offset':[t.start,t.end],'excerpt':packet.text[t.start:t.end]} for t in packet.terms)
    return {'text':packet.text,'criteria':packet.surplus_lot,'top_k':packet.top_k,'as_of':packet.as_of.isoformat(),'terms':list(spans)}

def verify_business_fields(business):
    invalid={}
    if business['expiry']<=business['ready']:
        invalid['expiry']='保质截止须晚于取货'
    if invalid:
        raise RequestError(invalid)
