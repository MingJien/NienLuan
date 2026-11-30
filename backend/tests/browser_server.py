"""Run the normal server with an observable progress window for browser tests."""
from pathlib import Path
import runpy
import sys
import os
from time import sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import jobs

original_compare = jobs.compare


def compare_with_observable_progress(*args, **kwargs):
    callback = kwargs['on_progress']

    def progress(*values):
        sleep(.35)
        callback(*values)

    kwargs['on_progress'] = progress
    return original_compare(*args, **kwargs)


jobs.compare = compare_with_observable_progress
if os.environ.get('E2E_INTERNET') == '1':
    from core.locations import simple_layout
    os.environ['BRAVE_SEARCH_API_KEY'] = 'e2e-fake-provider-no-network'
    def simulated_discover(text, *, cancelled=None, on_progress=None):
        if on_progress:
            on_progress('Đọc nguồn internet mô phỏng cho kiểm thử')
        sleep(.4)
        jobs.checkpoint(cancelled)
        reference = {'title':'Web QA Source','url':'https://example.org/qa-reference','retrieved_at':'2026-11-21T01:00:00Z',
                     'file_type':'WEB','extraction':{'layout':simple_layout(text,'web')}}
        value = {'id':'00000000-0000-4000-8000-000000000088','filename':'Web QA Source',
                 'content':text,'word_count':len(text.split()),'assets':[],'reference':reference}
        return [value], {'enabled':True,'provider':'Brave Search (test double)','status':'completed',
                         'queries':['short QA query'],'sources':[reference],'errors':[]}
    jobs.discover = simulated_discover
runpy.run_path(str(Path(__file__).resolve().parents[1] / 'run.py'), run_name='__main__')
