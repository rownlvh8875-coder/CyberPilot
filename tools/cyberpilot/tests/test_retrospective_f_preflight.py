"""Synthetic checks for the F storage preflight. No access to local experiment inputs."""

import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from tools.cyberpilot import retrospective_f_preflight as pre


class TestRetrospectivePreflight(TestCase):
  def test_mount_must_be_direct_unique_and_live(self):
    st = Path('/').stat()
    row = {'point': pre.MOUNT, 'root': '/', 'device': f'{os.major(st.st_dev)}:{os.minor(st.st_dev)}',
           'filesystem': '9p', 'source': 'F:\\', 'mount_id': 'one'}
    first = pre.mount_identity([row], st)
    self.assertNotEqual(first, pre.mount_identity([{**row, 'mount_id': 'two'}], st))
    for records in ([], [row, row], [{**row, 'source': 'E:'}], [{**row, 'root': '/alias'}], [{**row, 'device': '-1:-1'}],
                    [{**row, 'filesystem': 'ext4'}], [row, {'point': pre.MOUNT / 'other'}]):
      with self.subTest(records=records), self.assertRaises(ValueError):
        pre.mount_identity(records, st)

  def test_refuse_other_volume_before_input_access(self):
    guid = r'\\?\Volume{00000000-0000-0000-0000-000000000000}' + '\\'
    with patch.object(pre.subprocess, 'check_output', return_value=guid), patch.object(pre, 'input_controls') as read:
      with self.assertRaisesRegex(ValueError, 'VOLUME_MISMATCH'):
        pre.inspect_storage(roots={}, expected_roots={}, volume_hash='0' * 64, mount_hash='0' * 64)
      read.assert_not_called()

  def test_no_shared_or_nonempty_outputs(self):
    with tempfile.TemporaryDirectory() as tmp, patch.object(pre, 'MOUNT', Path(tmp)):
      roots = {key: Path(tmp) / key for key in pre.ROLES}
      for directory in roots.values():
        directory.mkdir()

      def check(items):
        pre.check_layout(items, {key: pre.p.sha(str(value).encode()) for key, value in items.items()}, Path(tmp).stat().st_dev)

      check(roots)
      with self.assertRaises(ValueError):
        check({**roots, 'v3_output': roots['source']})
      nested = roots['causal'] / 'output'
      nested.mkdir()
      with self.assertRaises(ValueError):
        check({**roots, 'v4_output': nested})
      link = Path(tmp) / 'indirect'
      link.symlink_to(roots['v3_output'], target_is_directory=True)
      with self.assertRaises(ValueError):
        check({**roots, 'v3_output': link})
      existing = roots['v4_output'] / 'existing'
      existing.write_bytes(b'unmodified')
      with self.assertRaisesRegex(ValueError, 'OUTPUT_NOT_EMPTY'):
        check(roots)
      self.assertEqual(existing.read_bytes(), b'unmodified')

  def test_combined_capacity_includes_both_reserves(self):
    with patch.object(pre.v3, 'capacity', return_value={'required_bytes': 7}), patch.object(pre.v4, 'capacity', return_value={'required_bytes': 8}):
      self.assertEqual(pre.capacity_plan([], [], {}, 15)['available_bytes'], 15)
      for free in (14, 0, -1, True, 15.0):
        with self.assertRaises(ValueError):
          pre.capacity_plan([], [], {}, free)

  def test_malformed_control_rejected(self):
    with patch.object(pre.guarded, 'GuardedReader') as reader:
      reader.return_value.__enter__.return_value.read.return_value = b'{"a":1,"a":2}'
      with self.assertRaises(ValueError):
        pre.input_controls(Path('synthetic'), (1, 1))

  def test_changed_frozen_receipt(self):
    with patch.object(pre.guarded, 'GuardedReader') as reader:
      reader.return_value.__enter__.return_value.read.return_value = pre.p.canonical(pre.p.seal({'synthetic': True}))
      with self.assertRaisesRegex(ValueError, 'INPUT_AUTHORITY'):
        pre.input_controls(Path('synthetic'), (1, 1))

  def test_success_does_not_issue_permission(self):
    pack = {'jobs': list(range(32))}
    doc = {'resource_budget': {}, 'source_manifests': {}, 'source_sha256': {}}
    with patch.object(pre, 'check_volume', return_value=(1, 2)), patch.object(pre, 'check_layout') as layout, \
         patch.object(pre.v3, 'contracts', return_value=pack), patch.object(pre.v4, 'contracts', return_value=pack), \
         patch.object(pre, 'public', return_value=doc), patch.object(pre.v3, 'job_identity', side_effect=lambda j: j), \
         patch.object(pre.v3, 'sources', return_value={}), patch.object(pre.v4, 'sources', return_value={}), \
         patch.object(pre.v3, 'environment', return_value={}), patch.object(pre.v4, 'environment_valid'), \
         patch.object(pre.v3, 'current_head', return_value='synthetic'), patch.object(pre.v3, 'free_bytes', return_value=100), \
         patch.object(pre, 'capacity_plan', return_value={}), patch.object(pre, 'input_controls', return_value={}):
      result = pre.inspect_storage(roots={'source': 'input', 'v4_output': 'output'}, expected_roots={}, volume_hash='vol', mount_hash='mount')
      self.assertFalse(result['execution_authorized'])
      self.assertEqual(result['holdout'], 'CLOSED')
      self.assertEqual(result['vehicle_authority'], 'NONE')
      self.assertNotIn('receipt_sha256', result)
      self.assertEqual(layout.call_count, 2)
