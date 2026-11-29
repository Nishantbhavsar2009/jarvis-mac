"""Jarvis layer (jarvis.py): name, personality, two brains with fallback and routing, voice switch.
Runs on a private copy of atticus.py so the wrappers never leak into the other tests."""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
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
        for patcher in (patch.object(a, 'PREFS', str(Path(self.root.name) / 'settings.json')), patch.object(a, 'DIR', self.root.name)):
            patcher.start(); self.addCleanup(patcher.stop)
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

    # --- Phase 2 -------------------------------------------------------------------------
    def test_notes_remember_recall_list_and_forget(self):
        f = self.a.fast
        self.assertEqual(f('Jarvis, remember my locker code is 4412'), 'Noted. Your locker code is 4412.')
        self.assertEqual(f("what's my locker code?"), 'Your locker code is 4412.')
        self.assertEqual(f('what is my code'), 'Your locker code is 4412.')   # close enough, and only one match
        self.assertEqual(f('remember that my wifi password is Blue Cat 7'), 'Noted. Your wifi password is Blue Cat 7.')
        self.assertIn('locker code: 4412', f('list my notes'))
        self.assertEqual(oct(os.stat(Path(self.root.name) / 'jarvis-notes.json').st_mode & 0o777), '0o600')
        self.assertEqual(f("remember mom's birthday is June 3"), "Noted. Your mom's birthday is June 3.")
        self.assertEqual(f("what's mom's birthday"), "Your mom's birthday is June 3.")
        self.assertIsNone(jarvis.personal('remember the meeting'))
        self.assertEqual(f('forget my locker code'), 'Forgotten: your locker code.')
        self.assertNotIn('locker', f('show my notes'))

    def test_unknown_notes_and_other_remember_asks_go_to_atticus(self):
        self.assertIsNone(jarvis.personal("what's my ip address"))
        self.assertIsNone(jarvis.personal('remember how to make the task list'))
        self.assertIsNone(jarvis.personal('remember I like jazz'))
        self.assertIsNone(jarvis.personal('forget my dentist appointment'))

    def test_nothing_acts_while_the_user_is_still_talking(self):
        with patch.dict(os.environ, {'ATTICUS_LIVE': '1'}), patch.object(self.a, 'osa') as osa:
            self.assertIsNone(self.a.fast('remember my locker code is 1'))
            self.assertIsNone(self.a.fast('add milk to my tasks'))
        osa.assert_not_called()

    def test_add_to_my_tasks_goes_to_reminders(self):
        with patch.object(self.a, 'osa', return_value='ok') as osa:
            self.assertEqual(self.a.fast('add buy milk to my tasks'), 'Added “buy milk” to your tasks.')
            self.assertEqual(self.a.fast('Jarvis, put call the dentist on my to-do list please'), 'Added “call the dentist” to your tasks.')
            self.assertEqual(self.a.fast('new task: finish the essay'), 'Added “finish the essay” to your tasks.')
        script, item = osa.call_args.args
        self.assertIn('Reminders', script); self.assertEqual(item, 'finish the essay')   # the words travel as an argument, never inside the script
        with patch.object(self.a, 'osa', return_value=''):
            self.assertIn('Automation', self.a.fast('add milk to my tasks'))

    def test_modes_run_each_step_and_are_editable(self):
        steps = []
        def atticus_fast(step):
            steps.append(step); self.a.fast.cmds = [f'cmd {step}']
            return None if step == 'open Nowhere' else f'Done: {step}.'
        with patch.object(self.a.fast, '__wrapped__', side_effect=atticus_fast), patch.object(self.a, 'osa', return_value='Spotify'):
            reply = self.a.fast('Jarvis, start study mode')
            self.assertEqual(steps, jarvis.DEFAULT_MODES['study mode'])
            self.assertTrue(reply.startswith('Study mode on. Done: close WhatsApp.'))
            self.assertEqual(self.a.fast('break mode')[:40], 'Break mode on. Paused the music. Done: o')
            (Path(self.root.name) / 'jarvis-modes.json').write_text(json.dumps({'Focus Mode': ['open Nowhere']}))
            self.assertEqual(self.a.fast('focus mode on'), "Focus mode on. Couldn't open Nowhere instantly.")
        self.assertIsNone(jarvis.personal('airplane mode'))

    # --- Phase 3 -------------------------------------------------------------------------
    def phase3_env(self, front=('Google Docs', 'Physics notes')):
        """Fake clock (Mon Nov 30 2026, 10:00), screen, weather, calendar and Reminders; launchd jobs go to a scratch folder."""
        now = time.mktime((2026, 11, 30, 10, 0, 0, 0, 0, -1))
        osa_calls = []
        def osa(script, *args, timeout=60):
            osa_calls.append((script, args))
            if 'URL, title' in script: return 'https://docs.google.com/d/1, Physics notes'
            if 'Reminders' in script and 'due date' in script: return 'Pay rent\nCall mom\n'
            return ''
        for p in (patch.dict(os.environ, {'ATTICUS_DIR': self.root.name}), patch.object(jarvis, '_now', return_value=now),
                  patch.object(self.a, 'front', return_value=front), patch.object(self.a, 'osa', side_effect=osa),
                  patch.object(jarvis, 'weather', return_value="It's 12°C and sunny, high 15°, low 8°."),
                  patch.object(self.a, 'calendar_backend', return_value={'events': [{'title': 'Lab', 'start': '2026-11-30T14:00:00+00:00', 'allDay': False}]}),
                  patch.object(jarvis.subprocess, 'Popen'), patch.object(jarvis.subprocess, 'run')):
            p.start(); self.addCleanup(p.stop)
        jarvis.subprocess.run.return_value.returncode = 0
        return now, osa_calls

    def test_time_words(self):
        now = time.mktime((2026, 11, 30, 10, 0, 0, 0, 0, -1))
        self.assertEqual(jarvis.parse_when('in 2 hours', now), now + 7200)
        self.assertEqual(jarvis.parse_when('in half an hour', now), now + 1800)
        self.assertEqual(jarvis.parse_when('in an hour and a half', now), now + 5400)
        self.assertEqual(jarvis.parse_when('in twenty minutes', now), now + 1200)
        self.assertEqual(time.localtime(jarvis.parse_when('at 5', now))[2:5], (30, 17, 0))           # 5 means 5 PM
        self.assertEqual(time.localtime(jarvis.parse_when('at 9 am', now))[2:5], (1, 9, 0))         # already past: tomorrow
        self.assertEqual(time.localtime(jarvis.parse_when('tomorrow', now))[2:5], (1, 9, 0))
        self.assertEqual(time.localtime(jarvis.parse_when('tomorrow at 8 pm', now))[2:5], (1, 20, 0))
        self.assertIsNone(jarvis.parse_when('sometime', now))

    def test_morning_briefing_now_and_scheduled(self):
        now, _ = self.phase3_env()
        text = self.a.fast('Jarvis, give me my morning briefing')
        self.assertTrue(text.startswith('Good morning, sir. It\'s 12°C and sunny'))
        self.assertIn('Today you have 1 event: Lab at', text); self.assertIn('2 tasks are due: Pay rent, Call mom.', text)
        reply = self.a.fast('set my morning briefing for 7:30')
        self.assertEqual(reply, 'Done. Every day at 7:30 AM: morning briefing. Say “list my routines” to see them all.')
        self.assertIn('Weekdays at 7:00 AM: morning briefing', self.a.fast('brief me every weekday at 7'))
        self.assertEqual([r['kind'] for r in jarvis.jobs()], ['weekdays'])   # a new briefing time replaces the old one
        plist = Path(self.root.name) / 'launchagents' / f"com.jarvis.job.{jarvis.jobs()[0]['id']}.plist"
        self.assertTrue(plist.exists())

    def test_calendar_permission_missing_is_explained(self):
        self.phase3_env()
        with patch.object(self.a, 'calendar_backend', return_value={'need': 'calendar'}):
            self.assertIn('allow Calendars for Jarvis', jarvis.calendar_today())

    def test_leaving_saves_mutes_locks_and_remembers(self):
        now, osa_calls = self.phase3_env(front=('Pages', 'Essay'))
        reply = self.a.fast("I'm leaving")
        self.assertEqual(reply, "Very well, sir. Saved your work in Pages, muting and locking the screen in a few seconds. I'll remember where you were.")
        self.assertTrue(any('keystroke "s"' in s for s, _ in osa_calls))
        later = jarvis.subprocess.Popen.call_args.args[0][2]
        self.assertIn('set volume with output muted', later); self.assertIn('{control down, command down}', later)
        with patch.object(jarvis, '_now', return_value=now + 1500):
            self.assertEqual(self.a.fast('what was I doing?'), '25 minutes ago you were in Pages, on “Essay”. Say “take me back” to reopen it.')
        self.assertEqual(self.a.fast('take me back'), 'Reopening Pages, on “Essay”.')

    def test_leaving_from_a_browser_does_not_press_save(self):
        _, osa_calls = self.phase3_env(front=('Arc', 'Physics notes'))
        self.assertTrue(self.a.fast("i'm heading out").startswith('Very well, sir. Muting'))
        self.assertFalse(any('keystroke "s"' in s for s, _ in osa_calls))

    def test_follow_up_brings_the_page_back_later(self):
        now, _ = self.phase3_env(front=('Arc', 'whatever'))
        reply = self.a.fast('remind me about this in 2 hours')
        self.assertEqual(reply, 'Very well. I\'ll bring back Arc, on “Physics notes” at 12:00 PM.')
        (row,) = jarvis.jobs()
        self.assertEqual((row['kind'], row['at'], row['snap']['url']), ('once', now + 7200, 'https://docs.google.com/d/1'))
        with patch.object(jarvis, 'deliver') as deliver:
            self.assertIsNone(jarvis.fire(row['id'], now + 60))        # too early: nothing
            jarvis.fire(row['id'], now + 7200)
        deliver.assert_called_once_with('Follow-up', 'You asked me to bring this back: Physics notes.')
        self.assertIn(['/usr/bin/open', '-a', 'Arc', 'https://docs.google.com/d/1'], [c.args[0] for c in jarvis.subprocess.run.call_args_list])
        self.assertEqual(jarvis.jobs(), [])                            # one-time jobs clean up after themselves

    def test_easy_routines_list_and_confirmed_removal(self):
        now, _ = self.phase3_env()
        self.assertEqual(self.a.fast('every day at 7 pm, study mode'), 'Done. Every day at 7:00 PM: study mode. Say “list my routines” to see them all.')
        self.assertIn('Weekdays at 3:30 PM: break mode', self.a.fast('on weekdays at 3:30 pm start break mode'))
        self.assertIsNone(jarvis.personal('every day at 8, summarize my email'))   # not a Jarvis command: Atticus's AI routines take it
        listed = self.a.fast('list my routines')
        self.assertTrue(listed.startswith('Scheduled: 1. Every day at 7:00 PM: study mode. 2. Weekdays'))
        ask = self.a.fast('cancel the study mode routine')
        self.assertEqual(ask, 'Remove “Every day at 7:00 PM: study mode”? Say “yes, remove it” to confirm.')
        self.assertEqual(len(jarvis.jobs()), 2)                       # nothing removed until confirmed
        self.assertEqual(self.a.fast('yes, remove it'), 'Removed: Every day at 7:00 PM: study mode.')
        self.assertEqual([r['mode'] for r in jarvis.jobs()], ['break mode'])

    def test_daily_job_runs_once_per_day_and_skips_when_too_late(self):
        now, _ = self.phase3_env()
        row = jarvis.add_job({'do': 'briefing', 'kind': 'daily', 'h': 9, 'm': 50})
        with patch.object(jarvis, 'deliver') as deliver:
            self.assertIsNotNone(jarvis.fire(row['id'], now))          # 10 minutes late is fine
            self.assertIsNone(jarvis.fire(row['id'], now + 60))        # already ran today
            self.assertIsNone(jarvis.fire(row['id'], now + 6 * 3600))  # same day, still once
        self.assertEqual(deliver.call_count, 1)

    # --- Phase 4 -------------------------------------------------------------------------
    WINDOWS = ('Code\tcom.microsoft.VSCode\tjarvis.py\t0\t25\t960\t1050\n'
               'Terminal\tcom.apple.Terminal\tzsh\t960\t25\t960\t520\n'
               'Atticus\tcom.atticus.app\t\t100\t100\t460\t360\n'
               'Arc\tcompany.thebrowser.Browser\tmissing value\t960\t545\t960\t530\n'
               'Spotify\tcom.spotify.client\tSpotify\t5\t5\t40\t40\n')

    def test_layouts_save_list_load_and_confirmed_delete(self):
        self.phase3_env()
        placed = []
        def osa(script, *args, timeout=60):
            if 'bundle identifier of p' in script: return self.WINDOWS
            if 'exists process' in script: return 'false' if 'Arc' in script else 'true'
            if 'count windows' in script: return '1'
            if script.startswith('on run argv'): placed.append(args); return str(len(args) - 1)
            return ''
        with patch.object(self.a, 'osa', side_effect=osa):
            reply = self.a.fast('Jarvis, save this layout as coding')
            self.assertEqual(reply, 'Saved the coding layout: 3 windows in Code, Terminal, Arc. Say “coding layout” to bring it back.')
            self.assertEqual(self.a.fast('save these windows as my writing layout')[:30], 'Saved the writing layout: 3 wi')
            self.assertEqual(self.a.fast('list my layouts'), 'Your layouts: coding, writing.')
            self.assertEqual(self.a.fast('coding layout'), 'Coding layout ready: placed 3 windows.')
            self.assertIn(['/usr/bin/open', '-g', '-b', 'company.thebrowser.Browser'], [c.args[0] for c in jarvis.subprocess.run.call_args_list])  # Arc was closed: opened first
            self.assertEqual(placed[0], ('Code', 'jarvis.py\t0\t25\t960\t1050'))
            self.assertEqual(self.a.fast('delete the writing layout'), 'Delete the writing layout? Say “yes” to confirm.')
            self.assertEqual(self.a.fast('list my layouts'), 'Your layouts: coding, writing.')   # nothing deleted yet
            self.assertEqual(self.a.fast('yes'), 'Deleted the writing layout.')
            self.assertIsNone(jarvis.personal('the cartesian layout'))   # not saved: Atticus answers

    def contacts(self, people):
        def lookup(query):
            hits = [p for p in people if query.lower() in p['name'].lower()]
            return json.dumps({'matches': hits})
        return patch.object(self.a, 'contacts', side_effect=lookup)

    def test_whatsapp_types_the_message_and_waits_for_send_it(self):
        now, osa_calls = self.phase3_env(front=('WhatsApp', 'Mother'))
        with self.contacts([{'name': 'Mother', 'phones': ['+1 (555) 010-2233']}]):
            reply = self.a.fast("WhatsApp Mom I'll be late")
        self.assertEqual(reply, "Here's the message for Mother (+1 (555) 010-2233): “I'll be late”. It's typed into WhatsApp but not sent. Say “send it” to send, or “cancel”.")
        url = jarvis.subprocess.run.call_args.args[0][1]
        self.assertEqual(url, 'whatsapp://send?phone=15550102233&text=I%27ll+be+late')
        self.assertFalse(any('key code 36' in s for s, _ in osa_calls))          # nothing sent yet
        self.assertEqual(self.a.fast('send it'), "Sent to Mother: “I'll be late”.")
        self.assertTrue(any('key code 36' in s for s, _ in osa_calls))
        self.assertIsNone(jarvis.personal('send it'))                              # one message, one send

    def test_whatsapp_other_phrasings_cancel_and_safety(self):
        now, osa_calls = self.phase3_env(front=('Arc', 'x'))
        people = [{'name': 'Priya Shah', 'phones': ['+91 98765 43210']}, {'name': 'Priya Rao', 'phones': ['+91 90000 00000']}]
        with self.contacts(people):
            self.assertTrue(self.a.fast('message Priya Shah on WhatsApp saying see you at 6').startswith("Here's the message for Priya Shah (+91 98765 43210): “see you at 6”"))
            self.assertEqual(self.a.fast('send it'), "WhatsApp isn't in front anymore, so I didn't send anything. Check the message there and press Return yourself.")
            self.assertTrue(self.a.fast('WhatsApp Priya hi').startswith('Which Priya? Priya Shah'))
            self.assertIn("couldn't find a phone number for Bob", self.a.fast('WhatsApp Bob: hello'))
            self.a.fast('tell Priya Rao that I am home on whatsapp')
            self.assertEqual(self.a.fast('cancel'), 'Not sent. The text is still typed in WhatsApp; delete it there if you like.')
        self.assertFalse(any('key code 36' in s for s, _ in osa_calls))
        self.assertEqual(jarvis.whatsapp_split('whatsapp mom i am late')[-1], ('mom', 'i am late'))
        self.assertNotIn(('mom i', 'am late'), jarvis.whatsapp_split('whatsapp mom i am late'))

    def test_whatsapp_number_from_a_note(self):
        self.phase3_env(front=('WhatsApp', 'x'))
        self.a.fast("remember mom's number is +44 7700 900123")
        with patch.object(self.a, 'contacts', side_effect=AssertionError('notes come first')):
            self.assertIn('(+44 7700 900123)', self.a.fast('WhatsApp mom saying on my way'))


if __name__ == '__main__':
    unittest.main()
