from argparse import ArgumentParser
from contextlib import suppress
import json
import sys

from .flow import run_search,replay,sample_case
from .settings import TITLE,case_records,read_json,source_records
from .surplus_descriptor.contracts import RequestError


def setup():
    app=ArgumentParser(description=TITLE)
    modes=app.add_subparsers(required=True)
    modes.add_parser('cases',help='查询可回放单据').set_defaults(action=forms)
    batch=modes.add_parser('evaluate',help='逐单评估业务相关性')
    batch.add_argument('--cutoff',default=5,type=int)
    batch.add_argument('--ledger')
    batch.set_defaults(action=benchmark)
    for name,action in [('search',preset),('inspect',external)]:
        search=modes.add_parser(name)
        if action is preset:
            search.add_argument('case',nargs='?',default='primary')
        else:
            search.add_argument('request')
        search.add_argument('--stage',choices=['request','snapshot','recall','eligibility','ranking','audit'],default='audit')
        search.add_argument('--ledger')
        search.set_defaults(action=action)
    return app


def forms(_):
    return [dict(key=form['key'],label=form['label'],request=form['request']) for form in case_records()]


def benchmark(options):
    return replay(case_records(),source_records(options.ledger),cutoff=options.cutoff)


def preset(options):
    registered=sample_case(options.case)
    return get_receipt(registered['request'],options)


def external(options):
    return get_receipt(read_json(options.request),options)


def get_receipt(form,options):
    run=run_search(form,source_records(options.ledger))
    return run.stage(options.stage)


def main(argv=None):
    selected=setup().parse_args(argv)
    try:
        data=selected.action(selected)
        rendered=json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)
    except RequestError as invalid:
        print(json.dumps({'code':'REQUEST_INVALID','fields':invalid.errors},ensure_ascii=False),file=sys.stderr)
        return 2
    except (KeyError,ValueError,OSError) as failure:
        print(json.dumps({'code':'OPERATION_FAILED','reason':str(failure)},ensure_ascii=False),file=sys.stderr)
        return 2
    print(rendered)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
