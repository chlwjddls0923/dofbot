#!/usr/bin/env python3
"""DofBot URDF + 메시 받기 (EliteGuzhva/dofbot, description/). git 없이 파이썬만으로.

  python sim/fetch_model.py sim/model
"""
import os
import re
import sys
import urllib.request

BASE = 'https://raw.githubusercontent.com/EliteGuzhva/dofbot/master/description/'
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model')
os.makedirs(os.path.join(out, 'meshes'), exist_ok=True)
urdf = urllib.request.urlopen(BASE + 'urdf/dofbot.urdf', timeout=30).read().decode()
open(os.path.join(out, 'dofbot_orig.urdf'), 'w').write(urdf)
for m in sorted(set(re.findall(r'filename="package://dofbot_description/(meshes/[^"]+)"', urdf))):
    open(os.path.join(out, m), 'wb').write(urllib.request.urlopen(BASE + m, timeout=60).read())
    print('받음', m)
