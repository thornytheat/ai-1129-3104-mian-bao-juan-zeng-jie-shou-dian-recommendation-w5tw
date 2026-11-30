from enum import Enum
from typing import Annotated

from fastapi import APIRouter,Body,FastAPI,HTTPException,Query
from fastapi.responses import JSONResponse

from .flow import replay,run_search,sample_case
from .session_pager.service import open_session,turn_page
from .settings import TITLE, ROLE, FORM, SCENARIO, case_records, source_records
from .surplus_descriptor.contracts import RequestError
from .surplus_descriptor.service import FIELD_RULES,describe_request,parse
from .receiver_register.service import snapshot,snapshot_receipt

app=FastAPI(title=TITLE,summary=SCENARIO,redoc_url=None)
router=APIRouter(prefix='/api/v1')
Stage=Enum('Stage',[(name.upper(),name) for name in ('request','snapshot','recall','eligibility','ranking','audit')],type=str)
Payload=Annotated[dict,Body(description=f'{FORM}，字段由查询表单提供')]


def invalid(request,error):
    return JSONResponse({'fields':error.errors,'code':'REQUEST_INVALID'},422)


app.add_exception_handler(RequestError,invalid)


@app.get('/healthz')
def ready():
    snapshot_size=len(source_records())
    return dict(service=TITLE,status='ok',records_loaded=snapshot_size)


@router.get('/cases')
def forms():
    return [{field:case[field] for field in ('key','label','request')} for case in case_records()]


@router.get('/schema')
def controls():
    rules=[dict(zip(('name','type','label'),(field,*spec))) for field,spec in FIELD_RULES.items()]
    return dict(title=TITLE,form=FORM,fields=rules)


def resolve(payload,stage):
    if stage==Stage.REQUEST:
        return describe_request(parse(payload))
    events=source_records()
    if stage==Stage.SNAPSHOT:
        clock=parse(payload).as_of
        return snapshot_receipt(snapshot(events,clock))
    return run_search(payload,events).stage(stage.value)


def handler(stage,operation_name):
    def endpoint(document:Payload):
        return resolve(document,stage)
    endpoint.__name__=operation_name
    return endpoint


for operation,step in (('surplus_descriptor', 'request'), ('receiver_register', 'snapshot'), ('catchment_recall', 'recall'), ('handover_clearance', 'eligibility'), ('box_yield', 'ranking'), ('donation_account', 'audit'), ('search', 'audit')):
    router.add_api_route('/'+operation,handler(Stage(step),operation),methods=['POST'],summary=f'{FORM} · {operation}')


@router.post('/search/pages',summary=f'{FORM} · 翻页检索')
def open_search_page(document:Payload):
    return open_session(document,source_records())


@router.post('/search/pages/next',summary=f'{FORM} · 续页')
def continue_search_page(document:Payload):
    cursor=document.get('cursor')
    if not isinstance(cursor,str):
        raise RequestError({'cursor':'需要上一页返回的 next_cursor'})
    return turn_page(cursor,source_records())


@router.get('/cases/{key}/result')
def evidence(key:str,stage:Stage=Stage.AUDIT):
    try:
        registered=sample_case(key)
    except KeyError:
        raise HTTPException(404,'未找到该业务样例') from None
    return resolve(registered['request'],stage)


@router.get('/evaluate')
def benchmark(cutoff:Annotated[int,Query(ge=1,le=30)]=5):
    forms=case_records()
    return replay(forms,source_records(),cutoff=cutoff)


app.include_router(router)
