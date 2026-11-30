import json

from bakeryrelay.cli import main


def test_cli_json_success(capsys):
    assert main(['search','primary'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['results']
    assert 'D-15' in result['audit']['selection_order']


def test_cli_unknown_case_is_an_error(capsys):
    assert main(['search','absent'])==2
    captured=capsys.readouterr()
    assert json.loads(captured.err)['code']=='OPERATION_FAILED'
    assert captured.out==''


def test_cli_evaluate(capsys):
    assert main(['evaluate','--cutoff','3'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['cutoff']==3
    assert result['judged']==2


def test_cli_pages_walks_roster(capsys):
    assert main(['pages','primary','--page-size','1'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['done'] and result['pages_turned']==4
    ids=[row['id'] for page in result['pages'] for row in page['results']]
    assert ids==['D-15','D-11','D-32','D-41']
    assert main(['pages','exception','--page-size','2'])==0
    empty=json.loads(capsys.readouterr().out)
    assert empty['done'] and empty['pages'][0]['results']==[]


def test_cli_custom_request_does_not_mutate_samples(capsys,tmp_path):
    import bakeryrelay.settings as settings
    payload=settings.case_records()[0]['request']; payload['top_k']=1
    path=tmp_path/'request.json'
    path.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    assert main(['inspect',str(path)])==0
    result=json.loads(capsys.readouterr().out)
    assert len(result['results'])==1
    assert settings.case_records()[0]['request']['top_k']>1
