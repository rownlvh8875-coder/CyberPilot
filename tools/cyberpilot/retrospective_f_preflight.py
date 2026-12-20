"""Read-only storage checks for a proposed V3/V4 retrospective on a relocated F volume.

The external operator supplies locally pinned paths and volume identity. This module
does not issue grants, run an executor or interpret numerical inputs.
"""

import os
from pathlib import Path
import re
import subprocess

from openpilot.tools.cyber_autotune import empirical_hurdle_v3_io as v3
from openpilot.tools.cyber_autotune import empirical_hurdle_v4_authorization as v4
from openpilot.tools.cyber_autotune import empirical_hurdle_v4_b1_evidence as guarded

MOUNT = Path('/mnt/f')
INPUTS = ('source', 'causal', 'derived')
OUTPUTS = ('v3_output', 'v4_output')
ROLES = set(INPUTS + OUTPUTS)
PREFIX = 'empirical-hurdle-stage1-'
CONTROL_LIMIT = 4 * 1024**2  # Bytes per exact JSON control, consistent with the metadata preflight budget.
p = v4.p


def require(condition, code):
  if not condition:
    raise ValueError(code)


def public(name):
  return v3.read_json(p.PUBLIC / (PREFIX + name + '.json'))


def capacity_plan(jobs3, jobs4, budget, free):
  require(type(free) is int and free >= 0, 'INVALID_CAPACITY')
  first = v3.capacity(jobs3)['required_bytes']
  second = v4.capacity(jobs4, budget)['required_bytes']
  require(free >= first + second, 'INSUFFICIENT_COMBINED_CAPACITY')
  return {'v3_bytes': first, 'v4_bytes': second, 'available_bytes': free}


def mount_identity(records, info):
  rows = [r for r in records if r['point'] == MOUNT]
  require(len(rows) == 1, 'F_MOUNT_COUNT')
  row = rows[0]
  require(row['filesystem'] == '9p' and row['root'] == '/' and row['source'].casefold().rstrip('\\/') == 'f:', 'F_MOUNT_TYPE')
  require(row['device'] == f'{os.major(info.st_dev)}:{os.minor(info.st_dev)}', 'F_DEVICE_MISMATCH')
  for entry in records:
    point = entry['point']
    if point not in (Path('/'), MOUNT):
      require(not MOUNT.is_relative_to(point) and not point.is_relative_to(MOUNT), 'F_MOUNT_ALIAS')
  return p.sha(p.canonical({key: str(value) for key, value in row.items()}))


def check_volume(volume_hash, mount_hash):
  name = subprocess.check_output(['/mnt/c/Windows/System32/mountvol.exe', 'F:\\', '/L'], encoding='utf-8-sig', timeout=10).strip()
  require(re.fullmatch(r'\\\\\?\\Volume\{[0-9a-fA-F-]{36}\}\\', name) and p.sha(name.encode()) == volume_hash, 'F_VOLUME_MISMATCH')
  info = MOUNT.stat()
  require(mount_identity(v3.external.mount_records(), info) == mount_hash, 'F_MOUNT_CHANGED')
  return info.st_dev, info.st_ino


def check_layout(roots, expected, device):
  require(set(roots) == set(expected) == ROLES, 'ROOT_SET')
  for key, path in roots.items():
    require(path.is_relative_to(MOUNT) and path != MOUNT and '..' not in path.parts, 'ROOT_OUTSIDE_F')
    require(p.sha(str(path).encode()) == expected[key], 'ROOT_IDENTITY')
    require(v3.safe(path).resolve(strict=True) == path and path.is_dir() and path.stat().st_dev == device, 'ROOT_ALIAS')
  v3.non_overlap(roots)
  for key in OUTPUTS:
    require(not any(roots[key].iterdir()), 'OUTPUT_NOT_EMPTY')


def input_controls(source, mounted):
  """Read exactly four V1 JSON files. No input inventory, decoded arrays or original logs."""
  names = ('authorization.json', 'repeat-1/manifest.json', 'repeatability.json', 'input-pins.json')
  files = {str(source / name): (CONTROL_LIMIT, 'metadata') for name in names}
  with guarded.GuardedReader(str(MOUNT), mounted, files) as reader:
    auth, manifest, repeat, pins = [p.verify(guarded.b0._decode(reader.read(path, limit, kind))) for path, (limit, kind) in files.items()]
  require(auth['receipt_sha256'] == v3.verified.AUTH_SHA and pins['authorization_sha256'] == v3.verified.AUTH_SHA, 'INPUT_AUTHORITY')
  require(manifest['receipt_sha256'] == v3.verified.SOURCE_SHA and manifest['authorization_sha256'] == v3.verified.AUTH_SHA, 'INPUT_MANIFEST')
  require(repeat['receipt_sha256'] == v3.verified.REPEAT_SHA and repeat['manifest_sha256'] == v3.verified.SOURCE_SHA
          and repeat['all_file_hashes_equal'] is True, 'INPUT_REPEATABILITY')
  identities = {'causal': auth['source_manifest_sha256'], 'derived_index': auth['derived_index_sha256'],
                'derived_result': auth['derived_result_sha256'], 'source_file_set': p.sha(p.canonical(pins['source'])),
                'derived_file_set': p.sha(p.canonical(pins['derived'])), 'v1_file_set': p.sha(p.canonical(manifest['files']))}
  require(identities['source_file_set'] == auth['source_file_set_sha256']
          and identities['derived_file_set'] == auth['derived_file_set_sha256'], 'INPUT_PINS')
  return identities


def inspect_storage(*, roots, expected_roots, volume_hash, mount_hash):
  """Prepare a review record. Neither an execution authorization nor a CI result."""
  mounted = check_volume(volume_hash, mount_hash)
  check_layout(roots, expected_roots, mounted[0])
  pack3, pack4 = v3.contracts(), v4.contracts()
  old3 = public('v3-execution-authorization')
  old4 = public('v4-retrospective-execution-authorization')
  require(v4.sources() == public('v4-executor-code-map')['source_sha256'], 'SOURCE_MAP_CHANGED')
  require(len(pack3['jobs']) == len(pack4['jobs']) == len(v3.JOBS) == 32, 'JOB_COUNT')
  require([v3.job_identity(job) for job in pack3['jobs']] == [v3.job_identity(job) for job in pack4['jobs']], 'JOB_CATALOG')
  env = v3.environment()
  v4.environment_valid({'environment': env})
  capacity = capacity_plan(pack3['jobs'], pack4['jobs'], old4['resource_budget'], v3.free_bytes(roots['v4_output']))
  inputs = input_controls(roots['source'], mounted)
  require(inputs == old3['source_manifests'] == old4['source_manifests'], 'HISTORICAL_INPUT_MISMATCH')
  require(check_volume(volume_hash, mount_hash) == mounted, 'F_MOUNT_CHANGED')
  check_layout(roots, expected_roots, mounted[0])
  return {'schema': 'RETROSPECTIVE_F_STORAGE_PRECHECK_V1', 'scope': 'STORAGE_AND_JSON_ONLY', 'head': v3.current_head(),
          'root_identities': dict(expected_roots), 'mount_identity_sha256': mount_hash, 'volume_identity_sha256': volume_hash,
          'capacity': capacity, 'input_control_sha256': p.sha(p.canonical(inputs)), 'runtime_sha256': p.sha(p.canonical(env)),
          'executor_code_sha256': {'v3': p.sha(p.canonical(v3.sources())), 'v4': p.sha(p.canonical(v4.sources()))},
          'jobs_per_version': len(v3.JOBS), 'execution_authorized': False, 'holdout': 'CLOSED', 'vehicle_authority': 'NONE'}
