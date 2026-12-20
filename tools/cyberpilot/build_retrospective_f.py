"""Build a separate F-only executor package from the pinned V3 and V4 sources.

No installation, authorization, numeric work, import hooks or changes to the original modules.
The generated package lives in a new private directory outside the checkout.
"""
import ast
from pathlib import Path
import sys

from tools.cyberpilot import retrospective_f_preflight as f

PACKAGE = 'cyberpilot_f_v1'
BASE = Path(f.v3.__file__).parent
TOOLS = Path(__file__).parent
MODULES = ('v3_io', 'v3_execution', 'v3_store', 'v4_authorization', 'v4_io', 'v4_store', 'v4_execution')
NAMES = tuple('empirical_hurdle_' + name for name in MODULES)
PINS = '0e6ff19fe72d7be15da092fd0a8b49c484bbd8db8f37e7a305dff0039f67c734'


def original():
  pins = f.public('v4-executor-code-map')['source_sha256']
  f.require(f.p.sha(f.p.canonical(pins)) == PINS and f.v4.sources() == pins, 'F_ORIGINAL_CODE_MAP')
  return pins


def change(source, old, new):
  f.require(source.count(old) == 1, 'F_BUILD_SOURCE_DRIFT')
  return source.replace(old, new, 1)


def render(name):
  """Only module links, authorization, storage and checkout locations may differ."""
  source = (BASE / (name + '.py')).read_text(encoding='utf-8')
  text = source
  for module in NAMES:
    text = text.replace('from openpilot.tools.cyber_autotune import ' + module, 'from . import ' + module)
  if name == 'empirical_hurdle_v3_io':
    text = change(text, 'from openpilot.tools.cyber_autotune import empirical_hurdle_v3_external_storage as external',
                  'from tools.cyberpilot import retrospective_f_storage as external')
    text = change(text, "AUTH_SCHEMA = 'EMPIRICAL_HURDLE_STAGE1_V3_RETROSPECTIVE_EXECUTION_AUTHORIZATION'", 'AUTH_SCHEMA = external.SCHEMA3')
    text = change(text, 'root = Path(__file__).parent', 'root = external.builder.BASE')
    text = change(text, 'return {name: digest(root / name) for name in sorted(names)}',
                  'return {name: digest(root / name) for name in sorted(names)} | external.builder.identities(Path(__file__).parent)')
    text = change(text, "amended = auth.get('storage_volume') == 'E_EXTERNAL_SSD'",
                  "amended = auth.get('storage_volume') == external.VOLUME\n    require(amended)")
    text = change(text, 'if amended:\n      external.validate_bindings(auth)', 'external.validate_bindings(auth)')
    start = text.index('def prove_d(root):')
    end = text.index('def free_bytes(root):', start)
    text = text[:start] + "def prove_d(root):\n  raise ValueError('F_ONLY')\n\n\n" + text[end:]
  elif name == 'empirical_hurdle_v3_store':
    text = change(text, 'explicit E amendment or historical D authority', 'explicit F amendment only')
    text = change(text, 'if not io.external.checked_bound_output(path):\n    io.prove_d(path)',
                  "io.require(io.external.checked_bound_output(path), 'F_OUTPUT_SCOPE')")
  elif name == 'empirical_hurdle_v4_authorization':
    text = change(text, "SCHEMA = 'HURDLE_STAGE1_V4_EXTERNAL_ONE_SHOT_AUTHORIZATION'", 'SCHEMA = prior.external.SCHEMA4')
    text = change(text, 'prior.digest(Path(__file__).parent / name)', 'prior.digest(prior.external.builder.BASE / name)')
    text = change(text, 'root = Path(__file__).parent', 'root = prior.external.builder.BASE')
    text = change(text, 'root = Path(__file__).resolve().parents[3]', 'root = p.PUBLIC.parents[2]')
    text = change(text, 'set(auth) == AUTH_FIELDS', 'set(auth) == AUTH_FIELDS | prior.external.AUTH_FIELDS')
    text = change(text, "code_map['source_sha256'] == auth['executor_sources']",
                  "code_map['source_sha256'] | prior.external.builder.identities(Path(__file__).parent) == auth['executor_sources']")
    text = change(text, 'amendment, migration = prior.external.contracts()', 'amendment, migration = prior.external.validate_bindings(auth)')
    text = change(text, "auth['storage_volume'] == 'E_EXTERNAL_SSD'", "auth['storage_volume'] == prior.external.VOLUME")
    text = change(text, '# E proof itself rejects C/D/F/WSL/symlink/nested mount/letter mismatch.',
                  '# F requires a direct mount and the live volume on every check.')
  elif name == 'empirical_hurdle_v4_execution':
    text = change(text, "auth['storage_volume'] == 'E_EXTERNAL_SSD'", "auth['storage_volume'] == a.prior.external.VOLUME")
    text = change(text, 'a.prior.external.prove_authorized_external_volume(root,',
                  'a.prior.external.validate_bindings(auth)\n    a.prior.external.prove_authorized_external_volume(root,')
  elif name == 'empirical_hurdle_v4_store':
    text = change(text, 'Mandatory E-authorized', 'Mandatory F-authorized')
  f.require(text != source, 'F_BUILD_MODULE_LINK')
  ast.parse(text, name)
  return text.encode()


def identities(folder):
  """Bind reviewed templates plus exact build output. Reject even additional importable code."""
  pins = original()
  expected = {name + '.py': render(name) for name in NAMES} | {'__init__.py': b''}
  f.require(sys.dont_write_bytecode, 'F_USE_PYTHON_MINUS_B')
  f.require(not folder.is_symlink() and folder.name == PACKAGE and folder.resolve() == folder, 'F_PACKAGE_LOCATION')
  f.require({x.name for x in folder.iterdir()} == set(expected), 'F_PACKAGE_CONTENT')
  result = {}
  for name, body in expected.items():
    digest = f.p.sha(body)
    f.require(f.v3.digest(folder / name) == digest, 'F_GENERATED_CONFLICT')
    result[PACKAGE + '/' + name] = digest
  for name in ('build_retrospective_f.py', 'retrospective_f_preflight.py', 'retrospective_f_storage.py'):
    result['tools/cyberpilot/' + name] = f.v3.digest(TOOLS / name)
  f.require(len(pins) == 35, 'F_ORIGINAL_COUNT')
  return result


def build(parent):
  original()
  folder = f.v3.safe(parent) / PACKAGE
  f.require(folder.resolve() == folder and not folder.is_relative_to(f.p.PUBLIC.parents[2]), 'F_BUILD_LOCATION')
  folder.mkdir(mode=0o700, exist_ok=False)
  (folder / '__init__.py').touch(mode=0o600, exist_ok=False)
  for name in NAMES:
    with (folder / (name + '.py')).open('xb') as output:
      output.write(render(name))
  return identities(folder)


if __name__ == '__main__':
  print(f.p.sha(f.p.canonical(build(Path(sys.argv[1])))))
