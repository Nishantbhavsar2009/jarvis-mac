"""Jarvis layer (jarvis.py): name, personality, two brains with fallback and routing, voice switch.
Runs on a private copy of atticus.py so the wrappers never leak into the other tests."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import jarvis  # noqa: E402


def fresh_atticus():
    spec = importlib.util.spec_from_file_location('atticus_for_jarvis', ROOT / 'atticus.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


class JarvisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = fresh_atticus()
        cls.original = {k: getattr(cls.a, k) for k in ('run', 'fast', 'say', 'client', 'ask_route', 'SYSTEM')}

    def setUp(self):
        a = self.a
        for k, v in self.original.items(): setattr(a, k, v)
        self.root = tempfile.TemporaryDirectory(); self.addCleanup(self.root.cleanup)
        patcher = patch.object(a, 'PREFS', str(Path(self.root.name) / 'settings.json')); patcher.start(); self.addCleanup(patcher.stop)
        self.prefs({'client': 'pi'})
        jarvis._turn.update(brain=None, route=None, setup=False, hold_setup=False, depth=0)
        self.calls = []

        def fake_run(task, p=None, shots=(), **kw):   # what atticus.run does to its own attributes, per brain
            r, brain = a.run, a.client()
            self.calls.append(brain)
            r.ran, r.observed, r.handoff = [], [], None
            r.ok = brain in self.works
            r.why = '' if r.ok else self.why
            if not r.ok and brain == 'pi': a.say('!', 'setup')
            return (f'answer from {brain}' if r.ok else 'failed'), 0, []
        a.run = fake_run
        a.stop_claude = lambda p: None
        jarvis.install(vars(a))
        self.works, self.why = {'pi', 'claude'}, 'plan_limit'

    def prefs(self, values):
        Path(self.a.PREFS).write_text(json.dumps(values))

    def output(self, fn, *args, **kw):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): result = fn(*args, **kw)
        return result, out.getvalue().splitlines()

    def test_name_and_personality_in_the_prompt(self):
        self.assertTrue(self.a.SYSTEM.startswith('You are Jarvis'))
        self.assertIn('witty', self.a.SYSTEM); self.assertNotIn('Atticus', self.a.SYSTEM)
        self.assertLess(len(self.a.SYSTEM), 10000)

    def test_visible_text_says_jarvis(self):
        _, lines = self.output(self.a.say, '!', 'Open Atticus Settings to finish setup.')
        self.assertEqual(lines, ['! Open Jarvis Settings to finish setup.'])

    def test_main_brain_answers_and_is_named(self):
        (reply, _, _), lines = self.output(self.a.run, 'hi')
        self.assertEqual((reply, self.calls), ('answer from pi', ['pi']))
        self.assertIn('⌬ Codex', lines)

    def test_limit_falls_back_to_the_other_brain_without_opening_setup(self):
        self.works = {'claude'}
        (reply, _, _), lines = self.output(self.a.run, 'hi')
        self.assertEqual((reply, self.calls), ('answer from claude', ['pi', 'claude']))
        self.assertIn('▸ Codex hit its usage limit. Asking Claude', lines)
        self.assertIn('⌬ Claude · Codex hit its usage limit', lines)
        self.assertNotIn('! setup', lines)

    def test_both_failing_opens_setup_once(self):
        self.works = set()
        _, lines = self.output(self.a.run, 'hi')
        self.assertEqual(self.calls, ['pi', 'claude'])
        self.assertEqual(lines.count('! setup'), 1)
        self.assertIn('⌬ Codex and Claude both unavailable', lines)

    def test_fallback_off_stays_on_one_brain(self):
        self.prefs({'client': 'pi', 'jarvisFallback': False}); self.works = set()
        self.output(self.a.run, 'hi')
        self.assertEqual(self.calls, ['pi'])

    def test_a_cancelled_or_too_long_ask_is_not_retried(self):
        self.works = set()
        for why in ('cancelled', 'too_long', 'offline'):
            self.calls = []; jarvis._turn['brain'] = None; self.why = why
            self.output(self.a.run, 'hi')
            self.assertEqual(self.calls, ['pi'], why)

    def test_routing_sends_quick_asks_and_heavy_work_to_different_brains(self):
        self.prefs({'client': 'claude', 'jarvisRouting': 'quick-codex'})
        self.assertEqual((self.a.ask_route('open spotify'), self.a.client()), ('easy', 'pi'))
        self.assertEqual((self.a.ask_route('teach me how to turn on night shift'), self.a.client()), ('show', 'claude'))
        self.assertEqual((self.a.ask_route('find me three usb-c hubs under $30 and compare them in a table'), self.a.client()), ('work', 'claude'))

    def test_voice_switches_the_main_brain(self):
        reply, lines = self.output(self.a.fast, 'Jarvis, use Claude')
        self.assertIn('Claude is now my main brain', reply)
        self.assertIn('⚙ client claude', lines)
        self.assertEqual(json.loads(Path(self.a.PREFS).read_text())['client'], 'claude')
        reply, lines = self.output(self.a.fast, 'switch to codex please')
        self.assertIn('Codex is now my main brain', reply); self.assertIn('⚙ client pi', lines)
        self.assertIn('Codex is my main brain', self.a.fast('which brain are you using?'))

    def test_other_asks_still_reach_atticus_fast_path(self):
        self.assertIsNone(self.a.fast('use the claude app to write a poem about the sea'))
        self.assertEqual(self.a.fast('what is 16 times 5'), self.original['fast']('what is 16 times 5'))


if __name__ == '__main__':
    unittest.main()
