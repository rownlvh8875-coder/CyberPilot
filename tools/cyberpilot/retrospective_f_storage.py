"""Direct F storage contract for separately authorized offline replicas. No grant issuer."""
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import re
import subprocess

from tools.cyberpilot import build_retrospective_f as builder
from tools.cyberpilot import retrospective_f_preflight as f

p, require = f.p, f.require
VOLUME = 'F_EXTERNAL_NTFS'
SCHEMA3 = 'HURDLE_STAGE1_V3_F_ONE_SHOT_V1'
SCHEMA4 = 'HURDLE_STAGE1_V4_F_ONE_SHOT_V1'
AUTH_FIELDS = f.v3.external.AUTH_FIELDS | {'f_migration', 'ci_run_id', 'ci_head', 'ci_evidence_sha256', 'scope_sha256', 'grant_nonce'}
_OUTPUT = ContextVar('f_v3_output', default=None)


def amendment():
  old, migration = f.v3.external.contracts()
  return p.seal({'schema': 'OFFLINE_F_STORAGE_AMENDMENT_V1', 'baseline': '247134cc422edcc8a5ecf7adc6e7380ef236da0d',
                 'prior_storage': old['receipt_sha256'], 'prior_migration': migration['receipt_sha256'],
                 'original_code_map': builder.PINS, 'storage_volume': VOLUME, 'mount': 'DIRECT_UNIQUE_9P',
                 'roles': list(f.v3.ROOT_KEYS), 'input_access': 'READ_ONLY_MANIFEST_MEMBERS',
                 'scope': 'RETROSPECTIVE_TRAIN_DEV_ONLY', 'replicas': ['repeat-1', 'repeat-2'],
                 'numerical_semantics': 'UNCHANGED', 'vehicle_authority': 'NONE', 'holdout': 'CLOSED',
                 'external_receipt_required': True, 'issue_grant': False})


def digest(value):
  return type(value) is str and re.fullmatch('[0-9a-f]{64}', value) is not None


def validate_bindings(auth):
  p.verify(auth)
  require(auth['schema'] in (SCHEMA3, SCHEMA4) and auth['storage_volume'] == VOLUME, 'F_AUTH_SCHEMA')
  require(auth['head'] == auth['ci_head'] == f.v3.current_head(), 'F_CI_HEAD')
  require(type(auth['ci_run_id']) is int and auth['ci_run_id'] > 0, 'F_CI_RUN')
  for k in ('ci_evidence_sha256', 'scope_sha256', 'grant_nonce', 'volume_identity_sha256', 'mount_identity_sha256'):
    require(digest(auth[k]), 'F_AUTH_PIN')
  require(f.v4.repository_identity() == (f.v4.REPOSITORY, f.v4.BRANCH), 'F_REPOSITORY')
  policy, migration = amendment(), p.verify(auth['f_migration'])
  require(policy['receipt_sha256'] == auth['storage_amendment_receipt_sha256'], 'F_POLICY')
  require(migration['schema'] == 'VERIFIED_F_MIGRATION_V1' and migration['destination_volume'] == VOLUME
          and migration['receipt_sha256'] == auth['storage_migration_receipt_sha256']
          and migration['prior_migration'] == policy['prior_migration']
          and migration['volume_identity_sha256'] == auth['volume_identity_sha256']
          and migration['source_manifest_sha256'] == f.v3.verified.SOURCE_SHA
          and migration['source_rebuild_count'] == 0 and migration['hash_conflicts'] == 0
          and migration['verified_files'] == 7103 and migration['verified_bytes'] == 2078379088, 'F_MIGRATION')
  for key in ('profile_sha256', 'audit_sha256', 'integrity_sha256'):
    require(digest(migration[key]), 'F_MIGRATION_PIN')
  require(migration['destination_root_sha256'] == {k: auth['root_identities'][k] for k in f.INPUTS}, 'F_INPUT_IDENTITIES')
  require(len(set(auth['root_identities'].values())) == 4 and all(map(digest, auth['root_identities'].values())), 'F_ROOTS')
  require(auth['source_manifests'] == f.public('v3-execution-authorization')['source_manifests'], 'F_SOURCE_PINS')
  if auth['schema'] == SCHEMA3:
    require(auth['policies'] == f.v3.external.BASE_RECEIPTS, 'F_V3_POLICY')
  else:
    require(auth['resource_budget'] == f.public('v4-retrospective-execution-authorization')['resource_budget'], 'F_V4_BUDGET')
  return policy, migration


def check_live_volume(expected):
  name = subprocess.check_output(['/mnt/c/Windows/System32/mountvol.exe', 'F:\\', '/L'], encoding='utf-8-sig', timeout=10).strip()
  require(re.fullmatch(r'\\\\\?\\Volume\{[0-9a-fA-F-]{36}\}\\', name) and p.sha(name.encode()) == expected, 'F_VOLUME_MISMATCH')


def prove_authorized_external_volume(root, *, expected_mount):
  path = f.v3.safe(Path(root))
  require(path != f.MOUNT and path.is_relative_to(f.MOUNT) and path.resolve() == path, 'F_DIRECT_ROOT')
  info = f.MOUNT.stat()
  require(digest(expected_mount) and f.mount_identity(f.v3.external.mount_records(), info) == expected_mount, 'F_MOUNT_CHANGED')
  while not path.exists():
    path = path.parent
  require(path.stat().st_dev == info.st_dev, 'F_DEVICE_MISMATCH')


def roots_checked(roots, auth):
  check_live_volume(auth['volume_identity_sha256'])
  for role, root in roots.items():
    require(root.is_dir() and p.sha(str(root).encode()) == auth['root_identities'][role], 'F_ROOT_CHANGED')
    prove_authorized_external_volume(root, expected_mount=auth['mount_identity_sha256'])


def verify_saved_output(output, auth):
  validate_bindings(auth)
  roots_checked({'output': output}, auth)


@contextmanager
def output_scope(auth, root):
  verify_saved_output(root, auth)
  token = _OUTPUT.set((root, auth['mount_identity_sha256'], auth['volume_identity_sha256']))
  try:
    yield
  finally:
    _OUTPUT.reset(token)


def checked_bound_output(path):
  binding = _OUTPUT.get()
  require(binding is not None, 'F_OUTPUT_NOT_AUTHORIZED')
  root, mount, volume = binding
  require(path != root and path.is_relative_to(root), 'F_OUTPUT_ESCAPE')
  prove_authorized_external_volume(path, expected_mount=mount)
  check_live_volume(volume)
  return True
