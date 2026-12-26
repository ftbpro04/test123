"""Build-time compatibility changes for the pinned v2 code."""
import json
import subprocess
from pathlib import Path

specs=json.loads(Path('/opt/template/extensions.json').read_text())
assert len(specs)==5
for ext in specs:
    repo=Path('extensions')/ext['name']
    git=['git','-C',str(repo)]
    assert subprocess.check_output(git+['rev-parse','HEAD'],text=True).strip()==ext['ref']
    subprocess.run(git+['switch','-c','neo-v3'],check=True)
# On a fresh volume ADetailer used to index an empty list, aborting both panels.
ui=Path('extensions/ADetailer-Neo/lib_adetailer/ui.py')
s=ui.read_text()
old='value=webui_info.checkpoints_list[0],'
assert s.count(old)==1
ui.write_text(s.replace(old,'value=webui_info.checkpoints_list[0] if webui_info.checkpoints_list else None,'))

# This runs in docker build, with no /workspace volume or runtime files.
from storage_layout import stage_image
stage_image(Path('/opt/forge-neo'), Path('/opt/template/seed'))
