"""Public fixtures for a separate, versioned F package. No private authorization or inputs."""
import ast
import importlib
from pathlib import Path
import sys
import tempfile
from unittest import TestCase

from openpilot.tools.cyber_autotune.tests.test_empirical_hurdle_v4_execution import fixture
from tools.cyberpilot import build_retrospective_f as builder
from tools.cyberpilot import prepare_legacy_ci as ci
from tools.cyberpilot import retrospective_f_storage as storage

f = builder.f


class TestPublicSetup(TestCase):
  def test_reject_other_jobs_before_any_install(self):
    for key in ci.JOB:
      with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'UNEXPECTED_CI_JOB'):
        ci.run({**ci.JOB, key: 'other'})

  def test_reject_existing_native_input(self):
    with tempfile.TemporaryDirectory() as tmp:
      file = Path(tmp) / 'out'
      file.touch()
      with self.assertRaisesRegex(ValueError, 'UNEXPECTED_NATIVE_INPUT'):
        ci.run({**ci.JOB, 'RUNNER_TEMP': tmp, 'GITHUB_ENV': str(file), ci.RECEIPT: 'old'})
      self.assertEqual(file.read_bytes(), b'')


class TestExecutorF(TestCase):
  @classmethod
  def setUpClass(cls):
    tmp = tempfile.TemporaryDirectory()
    cls.addClassCleanup(tmp.cleanup)
    cls.root = Path(tmp.name)
    original = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    cls.addClassCleanup(setattr, sys, 'dont_write_bytecode', original)
    cls.mapping = builder.build(cls.root)
    sys.path.insert(0, tmp.name)
    cls.addClassCleanup(sys.path.remove, tmp.name)
    cls.three, cls.four = [importlib.import_module(builder.PACKAGE + '.empirical_hurdle_v' + v + '_execution') for v in ('3', '4')]
    cls.addClassCleanup(cls.unload)

  @staticmethod
  def unload():
    for key in list(sys.modules):
      if key == builder.PACKAGE or key.startswith(builder.PACKAGE + '.'):
        sys.modules.pop(key)

  def test_separate_code_and_same_frozen_job_order(self):
    self.assertEqual(self.four.a.sources(), f.v4.sources() | self.mapping)
    self.assertEqual(self.three.io.sources(), f.v3.sources() | self.mapping)
    self.assertIs(self.four.a.prior, self.three.io)
    self.assertIs(self.four.io.a, self.four.a)
    self.assertIs(self.three.io.external, storage)
    self.assertIsNot(self.three.io, f.v3)
    self.assertNotEqual(storage.SCHEMA3, f.v3.AUTH_SCHEMA)
    self.assertNotEqual(storage.SCHEMA4, f.v4.SCHEMA)
    self.assertEqual(self.three.io.contracts()['jobs'], f.v3.contracts()['jobs'])
    self.assertEqual(self.four.a.contracts(), f.v4.contracts())

  def test_scientific_functions_identical(self):
    def functions(text):
      return {node.name: ast.dump(node) for node in ast.parse(text).body if isinstance(node, ast.FunctionDef)}
    for name in builder.NAMES:
      before = functions((builder.BASE / (name + '.py')).read_bytes())
      after = functions(builder.render(name))
      self.assertEqual(set(before), set(after))
      changed = {k for k in before if before[k] != after[k]}
      expected = {'empirical_hurdle_v3_io': {'sources', 'validate_authorization', 'prove_d'},
                  'empirical_hurdle_v3_store': {'checked_output'},
                  'empirical_hurdle_v4_authorization': {'sources', 'contracts', 'metadata', 'preflight', 'repository_identity'},
                  'empirical_hurdle_v4_execution': {'resume'}, 'empirical_hurdle_v4_io': {'finalized'}}
      self.assertEqual(changed, expected.get(name, set()), name)

  def test_no_grant_no_old_receipt(self):
    for sample in (None, {}, {'storage_volume': 'E_EXTERNAL_SSD'}, storage.amendment()):
      with self.subTest(version=3), self.assertRaises(ValueError):
        self.three.io.preflight(authorization=sample, authorization_sha256='0' * 64)
      with self.subTest(version=4), self.assertRaises(ValueError):
        self.four.a.preflight(sample, '0' * 64, roots={}, replica='repeat-1')

  def test_outside_f_and_unauthorized_write_denied(self):
    for path in (self.root, Path('/mnt/e'), f.MOUNT, f.MOUNT / '..' / 'e'):
      with self.assertRaises(ValueError):
        storage.prove_authorized_external_volume(path, expected_mount='0' * 64)
      with self.assertRaises(ValueError):
        self.three.store.checked_output(path)
      with self.assertRaises(ValueError):
        self.four.store.checked(path)

  def test_changed_package_rejected(self):
    with tempfile.TemporaryDirectory() as tmp:
      parent = Path(tmp)
      builder.build(parent)
      with self.assertRaises(FileExistsError):
        builder.build(parent)
      pkg = parent / builder.PACKAGE
      (pkg / '__init__.py').write_bytes(b'# drift')
      with self.assertRaisesRegex(ValueError, 'F_GENERATED_CONFLICT'):
        builder.identities(pkg)

  def test_synthetic_store_and_verification(self):
    with tempfile.TemporaryDirectory() as tmp:
      root = Path(tmp) / 'fixture'
      report = self.four.synthetic_run(root, *fixture())
      self.assertIs(report['actual_private_execution'], False)
      self.assertEqual(self.four.resume(root, report['receipt_sha256'], synthetic=True), report)
