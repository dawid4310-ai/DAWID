from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from virtual_lab.agent_network.client import LlamaClient, ModelCallError
from virtual_lab.agent_network.core import (
    InvalidTask, ROLES, REVIEWERS, normalize_task, prepare, run_task, task_digest,
)


NOW = '2026-11-30T17:00:00+00:00'


def task(task_id='fixture_software_review'):
    return {'schema_version': 1, 'task_id': task_id, 'title': 'Technical fixture only',
            'objective': 'Review a fixture; this is not a biological experiment.',
            'public_only': True, 'phase': 'software_review',
            'evidence': [{'id': 'fixture', 'title': 'Public fixture metadata',
                          'url': 'https://example.org/fixture', 'access_level': 'metadata_only',
                          'supports_claim': False, 'text': 'Fixture only; no patient or biological data.'}]}


def output(role):
    value = {'role': role, 'summary': 'Roboczy przegląd techniczny fixture.',
             'evidence_ids': ['fixture'], 'next_action': 'Wymagana ocena człowieka.',
             'limitations': ['Nie jest to dowód biologiczny.'],
             'status': 'draft_for_review', 'supports_claim': False,
             'source_gate_open': False, 'clinical_cause_confirmed': False}
    if role == 'methods_designer':
        value['test_plan'] = {'factor': 'Zmiana techniczna fixture', 'mediator': 'Zapis stanu',
                              'endpoint': 'Trwałość wyniku', 'phase': 'not_applicable',
                              'competing_explanation': 'Błąd wejścia fixture',
                              'falsifier': 'Wynik różny po ponownym odczycie',
                              'contrast': 'Stan przed i po zmianie fixture',
                              'independent_unit': 'Izolowany katalog fixture z identyfikatorem testu',
                              'inconclusive_result': 'Nieodczytany zapis nie rozstrzyga poprawności',
                              'timing': 'Stan wejściowy, zmiana, odczyt po zakończeniu',
                              'measurements': ['Identyfikator i zapis w fixture']}
    if role in REVIEWERS:
        value['review'] = {'verdict': 'revise_draft',
                           'strongest_counterargument': 'Fixture nie sprawdza zewnętrznego hostingu.',
                           'missing_measurement': 'Brak rzeczywistego testu hostingu.',
                           'required_revision': 'Oddzielić fixture od dowodu działania zdalnego.'}
    return value


class FakeClient:
    model_id = 'fixture-model-not-a-real-inference'

    def __init__(self, transform=None):
        self.requests = []
        self.transform = transform

    def complete(self, request):
        self.requests.append(deepcopy(request))
        role = request['response_format']['json_schema']['schema']['properties']['role']['const']
        value = output(role)
        if self.transform:
            value = self.transform(role, value)
        if isinstance(value, Exception):
            raise value
        content = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        data = {'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]}
        return {'status_code': 200, 'body': json.dumps(data, ensure_ascii=False), 'data': data}


class AgentNetworkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='evar-v51-test-')
        self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name)

    def test_full_dag_and_unchanged_task_never_call_twice(self):
        client = FakeClient()
        checkpoints = []

        def checkpoint():
            state = json.loads((self.state / 'tasks' / task_digest(task()) / 'state.json').read_text())
            reserved = [x for x, status in state['roles'].items() if status == 'attempt_reserved']
            self.assertEqual(len(reserved), 1)
            folder = self.state / 'tasks' / task_digest(task()) / 'roles' / reserved[0]
            self.assertTrue((folder / 'plan.json').exists())
            self.assertTrue((folder / 'request.json').exists())
            self.assertTrue((folder / 'reservation.json').exists())
            self.assertFalse((folder / 'raw_response.json').exists())
            checkpoints.append(reserved[0])

        first = run_task(task(), self.state, client, checkpoint, now_utc=NOW)
        self.assertEqual(first['calls'], 8)
        self.assertEqual(checkpoints, list(ROLES))
        self.assertEqual(first['state']['status'], 'draft_for_review')
        saved = (self.state / 'tasks' / task_digest(task()) / 'report.json').read_bytes()
        second = run_task(task(), self.state, client, checkpoint, now_utc=NOW)
        self.assertEqual(second['calls'], 0)
        self.assertFalse(second['changed'])
        self.assertEqual(saved, (self.state / 'tasks' / task_digest(task()) / 'report.json').read_bytes())
        self.assertEqual(len(client.requests), 8)
        self.assertFalse(prepare([task()], self.state, now_utc=NOW)['ready'])

    def test_checkpoint_failure_blocks_first_model_request_and_future_retry(self):
        client = FakeClient()

        def failed():
            raise RuntimeError('Git checkpoint conflict fixture')

        result = run_task(task(), self.state, client, failed, now_utc=NOW)
        self.assertEqual(result['state']['status'], 'blocked_awaiting_review')
        self.assertEqual(result['state']['roles']['planner'], 'checkpoint_failed')
        self.assertEqual(len(client.requests), 0)
        again = run_task(task(), self.state, client, lambda: None, now_utc=NOW)
        self.assertEqual(again['calls'], 0)
        self.assertFalse(prepare([task()], self.state, now_utc=NOW)['ready'])

    def test_unknown_evidence_id_is_quarantined_with_original_raw(self):
        def hallucinate(role, value):
            value['evidence_ids'] = ['invented-study']
            return value

        client = FakeClient(hallucinate)
        result = run_task(task(), self.state, client, lambda: None, now_utc=NOW)
        self.assertEqual(result['calls'], 1)
        self.assertEqual(result['state']['status'], 'blocked_awaiting_review')
        folder = self.state / 'tasks' / task_digest(task()) / 'roles/planner'
        self.assertIn('invented-study', (folder / 'raw_response.json').read_text())
        self.assertFalse((folder / 'parsed_response.json').exists())
        self.assertIn('InvalidModelOutput', (folder / 'outcome.json').read_text())

    def test_malformed_json_preserved_no_automatic_retry(self):
        client = FakeClient(lambda *_: '{"role":')
        first = run_task(task(), self.state, client, lambda: None, now_utc=NOW)
        folder = self.state / 'tasks' / task_digest(task()) / 'roles/planner'
        raw = (folder / 'raw_response.json').read_bytes()
        again = run_task(task(), self.state, client, lambda: None, now_utc=NOW)
        self.assertEqual(first['calls'], 1)
        self.assertEqual(again['calls'], 0)
        self.assertEqual(raw, (folder / 'raw_response.json').read_bytes())

    def test_http429_preserved_without_second_attempt(self):
        response = {'status_code': 429, 'body': 'Fixture local server limit', 'truncated': False}
        client = FakeClient(lambda *_: ModelCallError('HTTP429 fixture', response=response))
        result = run_task(task(), self.state, client, lambda: None, now_utc=NOW)
        self.assertEqual(result['calls'], 1)
        self.assertEqual(result['state']['status'], 'blocked_awaiting_review')
        saved = json.loads((self.state / 'tasks' / task_digest(task()) / 'roles/planner/raw_response.json').read_text())
        self.assertEqual(saved, response)
        self.assertEqual(run_task(task(), self.state, client, lambda: None, now_utc=NOW)['calls'], 0)

    def test_reviewers_have_byte_identical_packet_and_no_cross_review(self):
        client = FakeClient()
        run_task(task(), self.state, client, lambda: None, now_utc=NOW)
        by_role = {request['response_format']['json_schema']['schema']['properties']['role']['const']: request
                   for request in client.requests}
        review_packets = [by_role[role]['messages'][1]['content'] for role in REVIEWERS]
        self.assertEqual(len(set(review_packets)), 1)
        packet = json.loads(review_packets[0])
        self.assertEqual(list(packet['prior_drafts_not_evidence']), ['methods_designer'])
        for role in REVIEWERS:
            self.assertNotIn(role, packet['prior_drafts_not_evidence'])
        final = json.loads(by_role['coordinator']['messages'][1]['content'])
        self.assertTrue(set(REVIEWERS).issubset(final['prior_drafts_not_evidence']))

    def test_source_gate_and_clinical_claim_cannot_be_promoted(self):
        for protected in ('supports_claim', 'source_gate_open', 'clinical_cause_confirmed'):
            with self.subTest(protected=protected), tempfile.TemporaryDirectory(prefix='evar-v51-gate-') as d:
                def promote(role, value):
                    value[protected] = True
                    return value
                result = run_task(task(), Path(d), FakeClient(promote), lambda: None, now_utc=NOW)
                self.assertEqual(result['state']['status'], 'blocked_awaiting_review')
                self.assertFalse(result['state']['source_gate_open'])
                self.assertFalse(result['state']['clinical_cause_confirmed'])

    def test_clean_pause_resumes_only_pending_roles(self):
        client = FakeClient()
        first = run_task(task(), self.state, client, lambda: None, now_utc=NOW, max_roles=3)
        self.assertEqual(first['calls'], 3)
        self.assertEqual(first['state']['status'], 'partial_pending')
        second = run_task(task(), self.state, client, lambda: None, now_utc=NOW)
        self.assertEqual(second['calls'], 5)
        self.assertEqual(len(client.requests), 8)

    def test_crash_reservation_does_not_repeat_model_call(self):
        class CrashingClient(FakeClient):
            def complete(self, request):
                self.requests.append(request)
                raise KeyboardInterrupt('Fixture simulated killed runner')
        crashed = CrashingClient()
        with self.assertRaises(KeyboardInterrupt):
            run_task(task(), self.state, crashed, lambda: None, now_utc=NOW)
        selection = prepare([task()], self.state, now_utc=NOW)
        self.assertFalse(selection['ready'])
        self.assertEqual(selection['reason'], 'interrupted_attempt_awaiting_review')
        fresh = FakeClient()
        result = run_task(task(), self.state, fresh, lambda: None, now_utc=NOW)
        self.assertEqual(len(fresh.requests), 0)
        self.assertEqual(result['state']['roles']['planner'], 'interrupted_awaiting_review')
        self.assertEqual(result['state']['status'], 'blocked_awaiting_review')

    def test_truncated_generation_is_not_completed_or_retried(self):
        class TruncatingClient(FakeClient):
            def complete(self, request):
                raw = super().complete(request)
                raw['data']['choices'][0]['finish_reason'] = 'length'
                return raw
        client = TruncatingClient()
        result = run_task(task(), self.state, client, lambda: None, now_utc=NOW)
        self.assertEqual(result['calls'], 1)
        self.assertEqual(result['state']['status'], 'blocked_awaiting_review')
        folder = self.state / 'tasks' / task_digest(task()) / 'roles/planner'
        self.assertFalse((folder / 'parsed_response.json').exists())
        self.assertEqual(run_task(task(), self.state, client, lambda: None, now_utc=NOW)['calls'], 0)

    def test_request_limits_and_input_packet_are_frozen(self):
        original = task()
        client = FakeClient()
        run_task(original, self.state, client, lambda: None, now_utc=NOW)
        original['objective'] = 'Changed only after the completed fixture'
        folder = self.state / 'tasks' / next(iter(json.loads((self.state / 'index.json').read_text())['tasks']))
        frozen = json.loads((folder / 'task.json').read_text())
        self.assertNotEqual(frozen['objective'], original['objective'])
        for request in client.requests:
            self.assertEqual(request['temperature'], 0)
            self.assertEqual(request['seed'], 20261130)
            self.assertEqual(request['max_tokens'], 1024)
            self.assertFalse(request['stream'])
            self.assertNotIn('tools', request)
            self.assertEqual(request['response_format']['type'], 'json_schema')

    def test_method_plan_requires_explicit_contrast_units_timing_and_inconclusive_result(self):
        for key in ('contrast', 'independent_unit', 'timing', 'inconclusive_result'):
            with self.subTest(field=key), tempfile.TemporaryDirectory(prefix='evar-v51-method-') as d:
                def empty_field(role, value):
                    if role == 'methods_designer':
                        value['test_plan'][key] = '  '
                    return value
                result = run_task(task(), Path(d), FakeClient(empty_field), lambda: None, now_utc=NOW)
                self.assertEqual(result['calls'], 3)
                self.assertEqual(result['state']['roles']['methods_designer'], 'failed_awaiting_review')
                self.assertEqual(result['state']['roles']['reviewer_causal'], 'pending')

    def test_reviewer_must_supply_criticism_and_cannot_approve_a_cause(self):
        for change in ('missing_review', 'empty_counterargument', 'approved_verdict'):
            with self.subTest(change=change), tempfile.TemporaryDirectory(prefix='evar-v51-review-') as d:
                def invalid_review(role, value):
                    if role == 'reviewer_causal':
                        if change == 'missing_review':
                            del value['review']
                        elif change == 'empty_counterargument':
                            value['review']['strongest_counterargument'] = ' '
                        else:
                            value['review']['verdict'] = 'approved_cause'
                    return value
                result = run_task(task(), Path(d), FakeClient(invalid_review), lambda: None, now_utc=NOW)
                self.assertEqual(result['calls'], 4)
                self.assertEqual(result['state']['roles']['reviewer_causal'], 'failed_awaiting_review')
                self.assertEqual(result['state']['roles']['reviewer_exposure'], 'pending')

    def test_daily_slot_limits_new_tasks_and_uses_warsaw_day(self):
        first = task('first')
        second = task('second')
        run_task(first, self.state, FakeClient(), lambda: None, now_utc=NOW)
        client = FakeClient()
        result = run_task(second, self.state, client, lambda: None, now_utc=NOW)
        self.assertEqual(result['status'], 'daily_limit_reached')
        self.assertEqual(len(client.requests), 0)
        self.assertFalse(prepare([first, second], self.state, now_utc=NOW)['ready'])
        # 23:30UTC is the following local day in Warsaw in November.
        ready = prepare([first, second], self.state, now_utc='2026-11-30T23:30:00+00:00')
        self.assertTrue(ready['ready'])
        self.assertEqual(ready['local_day'], '2026-12-01')

    def test_task_injection_cannot_authorize_sources_tools_or_private_urls(self):
        bad = task()
        bad['approved'] = True
        with self.assertRaises(InvalidTask):
            normalize_task(bad)
        bad = task()
        bad['evidence'][0]['supports_claim'] = True
        with self.assertRaises(InvalidTask):
            normalize_task(bad)
        for url in ('http://example.org/a', 'https://127.0.0.1/a', 'https://10.0.0.1/a',
                    'https://[::1]/a', 'https://localhost/a', 'https://example.org:8888/a'):
            with self.subTest(url=url):
                bad = task()
                bad['evidence'][0]['url'] = url
                with self.assertRaises(InvalidTask):
                    normalize_task(bad)

    def test_client_is_loopback_only(self):
        for url in ('https://api.example.org', 'http://localhost:8080', 'http://192.168.1.2:8080',
                    'http://127.0.0.1:8080/v1', 'http://user:password@127.0.0.1:8080'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                LlamaClient(url)
        client = LlamaClient('http://127.0.0.1:8080', model_id='fixture')
        self.assertEqual(client.model_id, 'fixture')


if __name__ == '__main__':
    unittest.main()
