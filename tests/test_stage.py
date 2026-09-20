import json
from urllib.request import urlopen, Request
from urllib.error import HTTPError
import pytest
from beatdemo.stage import Stage


def test_stage_clock_no_audio_and_restart():
    now = [10]
    stage = Stage(lambda: now[0])
    stage.publish({'type':'loading'})
    stage.publish({'type':'beat', 'beat_index':1, 'beat_time_ms':1000,
                   'emitted_time_ms':1080, 'bpm':120, 'state':'stable'})
    now[0] += .02
    assert stage.snapshot()['beat']['age_ms'] == pytest.approx(100)
    revision = stage.revision
    stage.publish({'type':'wave', 'points': [[1,2,3]]})
    assert stage.revision == revision
    stage.publish({'type':'finished'})
    assert stage.snapshot()['beat'] is None
    assert stage.snapshot()['count'] == 1
    stage.publish({'type':'loading'})
    assert stage.snapshot()['generation'] == 2


def test_loopback_static_stream_and_access_guards():
    stage = Stage()
    try:
        url = stage.start()
        assert url.startswith('http://127.0.0.1:')
        assert b'Beat Stage' in urlopen(url, timeout=2).read()
        with urlopen(url + 'events', timeout=2) as response:
            data = response.readline().decode()
            assert json.loads(data[6:])['state'] == 'waiting'
        for path in ['../engine.py', '%2e%2e/engine.py', 'logs/', 'no-file']:
            with pytest.raises(HTTPError):
                urlopen(url + path, timeout=2)
        for headers in [{'Host':'evil.example'}, {'Origin':'https://evil.example'}]:
            with pytest.raises(HTTPError):
                urlopen(Request(url+'events',headers=headers),timeout=2)
    finally:
        stage.close()
