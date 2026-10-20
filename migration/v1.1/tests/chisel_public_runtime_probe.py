import hashlib
import importlib.util
import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

source=Path(__file__).resolve().parents[3] / 'tasks/engineering/chisel_verilog_alignment_seq_1/image/materialize_assets.py'
spec=importlib.util.spec_from_file_location('chisel',source); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
data=b'locked package fixture\n'; sha256=hashlib.sha256(data).hexdigest(); sha1=hashlib.sha1(data).hexdigest(); md5=hashlib.md5(data).hexdigest()
class Response(io.BytesIO):
    status=200
    headers={}
calls=[]
def urlopen(request,timeout):
    calls.append(request.full_url)
    return Response(data)
with tempfile.TemporaryDirectory() as td:
    root=Path(td); image=root/'image'; image.mkdir(); output=root/'output'; cache=root/'cache'
    runtime=[{'file':f'runtime{i}.tgz','url':module.MAVEN+f'runtime{i}','sha256':sha256,'size':len(data)} for i in range(4)]
    boot=[{'path':f'boot/package{i}.jar','url':module.MAVEN+f'boot{i}','sha256':sha256,'size':len(data)} for i in range(88)]
    coursier=[{'path':f'org/example/{i}.jar','sha256':sha256,'sha1':sha1,'md5':md5,'size':len(data)} for i in range(168)]
    (image/'asset-sources.json').write_text(json.dumps({'version':1,'release':module.RELEASE,'runtime':runtime}))
    (image/'sbt-boot.lock.json').write_text(json.dumps({'version':1,'files':boot}))
    (image/'coursier-inventory.json').write_text(json.dumps(coursier))
    with patch.object(module.urllib.request,'urlopen',urlopen): module.materialize_public_runtime(image,output,cache,2)
    assert len(calls)==1, 'content-addressed cache did not reuse identical package bytes'
    assert len(list((output/'runtime').rglob('*.*')))==4
    assert len(list((output/'sbt').rglob('*.jar')))==88
    base=output/'coursier/coursier/v1/https/repo1.maven.org/maven2/org/example'
    assert len(list(base.glob('*.jar')))==168
    assert (base/'.0.jar__sha1.computed').read_bytes()==bytes.fromhex(sha1)
    assert (base/'.0.jar__md5').read_text()==md5
    with patch.object(module.urllib.request,'urlopen',urlopen):
        try: module.public_cache(module.MAVEN+'other','0'*64,len(data),cache)
        except ValueError as e: assert 'SHA-256 mismatch' in str(e)
        else: raise AssertionError('a tampered download was accepted')
    for bad in ('../escape','/absolute','dir/../file'):
        try: module.relative(bad)
        except ValueError: pass
        else: raise AssertionError('unsafe path accepted: '+bad)
print('Chisel locked-runtime reconstruction probe passed: 260 packages, markers, cache reuse, tampering and path checks')
