"""Build the frozen CyberPilot regression job's public dependencies in its own runner."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

from tools.cyberpilot import full_ci_test_manifest as manifest

JOB = {'GITHUB_ACTIONS': 'true', 'GITHUB_WORKFLOW': 'CyberPilot', 'GITHUB_JOB': 'validate'}
RECEIPT = 'CYBERPILOT_PUBLIC_NATIVE_RECEIPT'


def run(env):
  if not all(env.get(k) == v for k, v in JOB.items()):
    raise ValueError('UNEXPECTED_CI_JOB')
  root = manifest.ROOT
  workflow = root / '.github/workflows/cyberpilot.yaml'
  if hashlib.sha256(workflow.read_bytes()).hexdigest() != manifest.LEGACY_SHA:
    raise ValueError('LEGACY_WORKFLOW_DRIFT')
  temp = Path(env['RUNNER_TEMP']).resolve(strict=True)
  export = Path(env['GITHUB_ENV'])
  if not export.is_absolute() or export.is_symlink() or not export.is_file() or not export.resolve().is_relative_to(temp):
    raise ValueError('INVALID_ENV_FILE')
  if any(c in str(temp) for c in '\r\n') or any(k in env for k in (RECEIPT, RECEIPT + '_SHA256')):
    raise ValueError('UNEXPECTED_NATIVE_INPUT')
  python = root / '.venv/bin/python'
  uv = Path.home() / '.local/bin/uv'
  subprocess.run([uv, 'pip', 'install', '--python', python, '--only-binary=:all:', '--no-deps', 'PyYAML==6.0.3'], check=True)
  subprocess.run([python, '-B', '-c', "import yaml; assert yaml.__version__ == '6.0.3'"], check=True)
  work = Path(tempfile.mkdtemp(dir=temp, prefix='cyberpilot-public-')) / 'native'
  subprocess.run([python, '-B', root / 'tools/cyberpilot/run_canonical_runtime_feasibility.py', '--build', work], check=True)
  path = work / 'build.json'
  digest = hashlib.sha256(path.read_bytes()).hexdigest()
  proof = manifest.verify_native(str(path), digest)
  if not proof['verified'] or proof['private_execution_authorized'] or proof['runtime_integration_authorized']:
    raise ValueError('UNEXPECTED_BUILD_AUTHORITY')
  subprocess.run([python, '-B', '-m', 'unittest', '-q', 'tools.cyberpilot.tests.test_retrospective_f_preflight',
                  'tools.cyberpilot.tests.test_retrospective_f_executor'], check=True,
                 env={**os.environ, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'})
  with export.open('a', encoding='utf8') as out:
    out.write(f'{RECEIPT}={path}\n{RECEIPT}_SHA256={digest}\n')
  print('CyberPilot public regression prerequisites verified', digest, flush=True)


if __name__ == '__main__':
  run(os.environ)
