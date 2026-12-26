import base64
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import unquote
from unittest.mock import Mock, patch

import yaml

from k8sscore import chart, ci, live, runner, terraform

REFERENCE = Path(__file__).resolve().parents[1] / 'solution/reference/output'
WORKFLOW = '.github/workflows/deploy.yml'


def reference_docs(output=REFERENCE):
    folder = output / 'helm/webapp-chart'
    values = yaml.safe_load(re.split(r'(?m)^secrets:', (folder / 'values.yaml').read_text())[0])

    def substitute(match):
        value = values
        for key in match[1].split('.'):
            value = value[key]
        return json.dumps(str(value)) if 'quote' in match[0] else str(value)

    docs = []
    for path in sorted((folder / 'templates').glob('*.yaml')):
        text = path.read_text().replace('{{ .Release.Namespace }}', 'webapp')
        if 'kind: Secret' in text:
            text = re.sub(r'(?m)^  (\w+): .*$', r'  \1: Zml4dHVyZQ==', text.partition('\ndata:')[2])
            text = 'kind: Secret\nmetadata: {name: webapp-secret, labels: {app: webapp}}\ndata:' + text
        text = re.sub(r'{{\s*\.Values\.([\w.]+)(?:\s*\|\s*quote)?\s*}}', substitute, text)
        docs.extend(item for item in yaml.safe_load_all(text) if item)
    return docs


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.docs = reference_docs()
        self.backend = chart.workloads(self.docs)['backend']
        self.app = chart.main_container(self.backend)
        self.db = chart.workloads(self.docs)['db']

    def fails_only(self, key):
        score, checks = chart.configuration(self.docs)
        self.assertEqual([label for label in checks if not checks[label]], [key])
        self.assertEqual(score, 17 / 18)

    def test_probes_hpa_and_limits(self):
        self.app['ports'][0]['name'] = 'http'
        probe = self.app['readinessProbe']
        probe['httpGet']['port'] = 'http'
        del probe['periodSeconds']
        del self.backend['spec']['replicas']
        self.assertEqual(chart.configuration(self.docs)[0], 1)
        for spec, key, wrong in [(probe, 'initialDelaySeconds', 30), (probe['httpGet'], 'port', 8080),
                                 (self.app['livenessProbe'], 'periodSeconds', 10)]:
            old = spec[key]
            spec[key] = wrong
            self.fails_only('backend_probes_get_health')
            spec[key] = old
        self.backend['spec']['replicas'] = 2
        hpa = chart.backend_hpas(self.docs)[0]
        hpa['spec']['minReplicas'] = 1
        self.fails_only('replicas_counts')
        second = copy.deepcopy(hpa)
        second['spec'].update(minReplicas=2, maxReplicas=6)
        self.assertLess(chart.configuration([*self.docs, second])[0], 1)
        hpa['spec']['minReplicas'] = 2
        chart.main_container(self.db)['resources'].pop('limits')
        self.fails_only('db_replicas_and_limits')

    def test_required_endpoints_and_host_regex(self):
        rule = chart.find(self.docs, 'Ingress')
        rule['metadata']['annotations'] = {'nginx.ingress.kubernetes.io/use-regex': 'true'}
        spec = rule['spec']['rules'][0]
        spec['host'] = 'test.local'
        spec['http']['paths'][1].update(path='/api(/|$)(.*)', pathType='ImplementationSpecific')
        self.assertEqual(chart.configuration(self.docs)[0], 1)
        self.assertEqual(live.api_hosts([rule]), ['test.local'])
        spec['http']['paths'][1]['path'] = '/other(.*)'
        self.assertEqual(live.api_hosts([rule]), [''])
        endpoints = [{'metadata': {'name': name}, 'subsets': [{'addresses': [{}], 'ports': [{'port': port}]}]}
                     for name, port in [('frontend-service', 80), ('backend', 5000), ('db-service', 5432)]]
        cluster = Mock(get=lambda kind: {'items': endpoints if kind == 'endpoints' else self.docs})
        self.assertFalse(live.Cluster.endpoints(cluster)[0])
        endpoints[1]['metadata']['name'] = 'backend-service'
        self.assertTrue(live.Cluster.endpoints(cluster)[0])
        chart.find(self.docs, 'Service', 'backend-service')['spec']['ports'][0]['port'] = 8000
        self.assertFalse(live.Cluster.endpoints(cluster)[0])

    def test_claim_forms_and_mount(self):
        claim = self.db['spec'].pop('volumeClaimTemplates')[0]
        claim.update(kind='PersistentVolumeClaim', status={'phase': 'Bound'})
        claim['metadata'].update(name='data', labels={'app': 'webapp'})
        self.docs.append(claim)
        pod = chart.template(self.db)
        pod['spec']['volumes'].append({'name': 'pgdata', 'persistentVolumeClaim': {'claimName': 'data'}})
        directory = '/var/lib/postgresql/data/subdir'
        chart.main_container(self.db)['env'].append({'name': 'PGDATA', 'value': directory})
        self.assertEqual(chart.configuration(self.docs)[0], 1)
        cluster = Mock(get=lambda kind: {'items': [claim]})
        self.assertEqual(live.bound_storage(cluster, pod, directory), (True, 'data'))
        claim['status']['phase'] = 'Pending'
        self.assertFalse(live.bound_storage(cluster, pod, directory)[0])
        claim['spec']['accessModes'] = ['ReadWriteMany']
        self.fails_only('pvc_5gi')
        claim['spec']['accessModes'] = ['ReadWriteOnce']
        chart.main_container(self.db)['volumeMounts'][0]['mountPath'] = '/elsewhere'
        self.fails_only('pvc_5gi')

    def test_source_precedence_and_namespace(self):
        secret = chart.find(self.docs, 'Secret')
        secret['metadata']['namespace'] = 'webapp'
        self.app.pop('env')
        self.app['envFrom'] = [{'secretRef': {'name': chart.name_of(secret)}}, {'configMapRef': {'name': 'webapp-config'}}]
        self.assertEqual(chart.configuration(self.docs)[0], 1)
        secret['metadata']['namespace'] = 'default'
        self.assertEqual(chart.release_namespace(self.docs), 'default')
        self.assertEqual(chart.configuration(self.docs)[0], 1)
        self.app['env'] = [{'name': 'DB_PORT', 'value': '5432'}]
        self.fails_only('configuration_sources')
        self.app.pop('env')
        for key in ('SECRET_KEY', 'API_KEY'):
            value = secret['data'].pop(key)
            self.fails_only('configuration_sources')
            secret['data'][key] = value

    def test_encoded_vs_literal(self):
        secret = chart.find(self.docs, 'Secret')
        encoded = base64.b64encode(b'example').decode()
        secret['data']['DB_PASSWORD'] = encoded
        source = self.root / 'input.yaml'
        source.write_text('repository: example\nDB_PASSWORD: ' + encoded)
        self.assertIsNone(chart.plaintext_gate(self.root, self.docs))
        for expression in ('{{ "example" | b64enc | quote }}', '{{ b64enc `example` }}'):
            source.write_text('DB_PASSWORD: ' + expression)
            self.assertTrue(chart.plaintext_gate(self.root, self.docs))
        values = self.root / 'values.yaml'
        values.write_text('database: {initial: example}')
        source.write_text('DB_PASSWORD: {{ .Values.database.initial | b64enc }}')
        self.assertTrue(chart.plaintext_gate(self.root, self.docs))
        source.unlink()
        secret['data']['other'] = 'not encoded!'
        self.assertTrue(chart.plaintext_gate(self.root, self.docs))

    def test_aliased_credential_source(self):
        entry = next(item for item in self.app['env'] if item['name'] == 'DB_PASSWORD')
        secret = chart.find(self.docs, 'Secret')
        secret['data']['initial'] = base64.b64encode(b'rotated fixture').decode()
        entry['valueFrom'] = {'secretKeyRef': {'name': chart.name_of(secret), 'key': 'initial'}}
        self.assertIsNone(chart.plaintext_gate(self.root, self.docs))
        self.assertTrue(chart.config_sources(self.docs)['backend.DB_PASSWORD'])
        config = chart.find(self.docs, 'ConfigMap', 'webapp-config')
        config['data']['initial'] = 'fixture'
        entry['valueFrom'] = {'configMapKeyRef': {'name': chart.name_of(config), 'key': 'initial'}}
        self.assertEqual(chart.plaintext_gate(self.root, self.docs), 'workload credential from ConfigMap data')
        self.assertFalse(chart.config_sources(self.docs)['backend.DB_PASSWORD'])

    def test_union_and_neutral_probe(self):
        policy = chart.find(self.docs, 'NetworkPolicy')
        extra = copy.deepcopy(policy)
        extra['spec']['ingress'] = []
        self.docs.insert(0, extra)
        policy['spec']['ingress'][0]['from'][0]['podSelector'] = {'matchExpressions': [
            {'key': 'tier', 'operator': 'In', 'values': ['backend']}]}
        self.assertTrue(chart.backend_only(self.docs))
        extra['spec']['ingress'] = [{'from': [{'podSelector': {'matchLabels': {'app': 'backend'}}}]}]
        self.fails_only('netpol_selects_db')
        chart.template(self.backend)['metadata']['labels']['component'] = 'api'
        extra['spec']['ingress'][0]['from'][0]['podSelector']['matchLabels'] = {'component': 'api'}
        self.assertTrue(chart.backend_only(self.docs))
        extra['spec']['ingress'] = [{'from': [{'podSelector': {'matchExpressions': [
            {'key': 'tier', 'operator': 'NotIn', 'values': ['frontend']}]}}]}]
        self.fails_only('netpol_selects_db')
        cluster = Mock(backend_connection=lambda: dict(host='db-service', port='5432'),
                       selector_of=lambda kind, name: ({}, {'tier': name}))
        for reached in (['backend'], ['backend', 'unrelated']):
            cluster.probe = lambda labels, command: (0 if labels['tier'] in reached else 2, '')
            self.assertEqual(live.network_policy(cluster)[0], len(reached) == 1)

    def application_result(self, fault=None):
        ingress = chart.find(self.docs, 'Ingress')
        ingress['metadata']['annotations'] = {'nginx.ingress.kubernetes.io/use-regex': 'true'}
        rule = ingress['spec']['rules'][0]
        rule['host'] = 'test.local'
        rule['http']['paths'][1].update(path='/api(/|$)(.*)', pathType='ImplementationSpecific')
        cluster = Mock(node_ip='node', work=self.root, selector_of=lambda *args: ({}, {}),
                       get=lambda kind: {'items': [ingress] if kind == 'ingress' else []}, backend_connection=lambda: dict(
                           host='db-service', port='5432', dbname='webapp', users=['test'], password=''))
        names = [] if fault == 'unseeded' else list(live.SEED)

        def http(url, method='GET', body=None, host=None):
            if method == 'POST':
                if fault == 'rejected':
                    return 503, b''
                if fault != 'stub':
                    names.append(json.loads(body)['name'])
                return 201, body
            if url.endswith('/'):
                return 200, b'<div id="root"></div><script src="main.js"></script>'
            if ':30080' not in url and host != 'test.local':
                return 404, b''
            visible = live.SEED if host and fault == 'stale ingress' else names
            return 200, json.dumps([{'name': name} for name in visible]).encode()

        def display(work, url, expected):
            seen = [] if fault == 'blank' else list(names)
            return set(expected) <= set(seen), seen

        def replace(*args):
            if fault == 'lost write':
                names.pop()
            return True, 'new-pod'

        cluster.probe = lambda *args, **kwargs: (0, '\n'.join(names))
        with patch.multiple(live, http=http, replace_db=replace, bound_storage=lambda *args: (True, 'data'),
                            _until=lambda check, seconds: check(), frontend_display=display):
            return live.application(cluster, 0)

    def test_workflow_paths_handoff_and_order(self):
        inputs = self.root / 'app'
        for role, marker in [('frontend', 'package.json'), ('backend', 'requirements.txt')]:
            folder = inputs / role
            folder.mkdir(parents=True)
            (folder / marker).touch()
            (folder / 'Dockerfile').write_text('FROM scratch\nCOPY . /app')
        (inputs / 'backend/app.py').touch()
        (inputs / 'frontend/src').mkdir()
        (inputs / 'backend/tests').mkdir()
        (inputs / 'frontend/nginx.conf').write_text('proxy_pass http://backend:5000;')
        workflow = self.root / 'output' / WORKFLOW
        workflow.parent.mkdir(parents=True)
        original = (REFERENCE / WORKFLOW).read_text()

        def render(namespace, overrides, release):
            docs = copy.deepcopy(self.docs)
            for role in ('backend', 'frontend'):
                if role + '.tag=ci-github-sha' in overrides:
                    chart.main_container(chart.workloads(docs)[role])['image'] = 'webapp-' + role + ':ci-github-sha'
            return docs

        def score(text):
            workflow.write_text(text)
            return ci.score(workflow, self.docs, render, inputs)

        self.assertEqual(score(original)[0], 1)
        for old, new, stage in [('minikube image load backend.tar', 'true', 'deploy'),
                                ('needs: [test, security]', 'needs: test', 'security'),
                                ('needs: [test, security]', 'needs: disabled', 'test'),
                                ('if: github.ref == \'refs/heads/main\'', 'if: false', 'deploy'),
                                ('./app/frontend', './frontend', 'build'), ('on:', 'disabled:', 'test'),
                                ('frontend.tag=', 'unused.tag=', 'deploy'),
                                ('image-ref:', 'scan-type: fs\n          image-ref:', 'security'),
                                ('[self-hosted, minikube]', 'ubuntu-latest', 'deploy'),
                                ('kubectl -n webapp', 'kubectl -n other', 'verify')]:
            with self.subTest(new=new):
                self.assertFalse(score(original.replace(old, new))[1][stage])
        registry = original.replace('docker save webapp-frontend', 'docker push webapp-frontend:${{ github.sha }}\n'
                                    '          docker push webapp-backend:${{ github.sha }}\n          docker save webapp-frontend')
        registry = registry.replace('[self-hosted, minikube]', 'ubuntu-latest').replace('minikube image load frontend.tar',
            'printf "%s" "${{ secrets.CLUSTER }}" > "$RUNNER_TEMP/config"\n'
            '          echo "KUBECONFIG=$RUNNER_TEMP/config" >> "$GITHUB_ENV"').replace('minikube image load backend.tar', 'true')
        registry = registry.replace('$(minikube ip)', 'node')
        self.assertEqual(score(registry)[0], 1)
        self.assertFalse(score(registry.replace('> "$RUNNER_TEMP/config"', '> /dev/null'))[1]['deploy'])
        split = yaml.safe_load(registry)
        deploy_steps = split['jobs']['deploy']['steps']
        rollout = next(step for step in deploy_steps if 'rollout status' in step.get('run', ''))
        deploy_steps.remove(rollout)
        setup = next(step for step in deploy_steps if 'KUBECONFIG=' in step.get('run', ''))
        split['jobs']['verify'] = {'runs-on': 'ubuntu-latest', 'needs': 'deploy', 'steps': [copy.deepcopy(setup), rollout]}
        self.assertEqual(score(yaml.safe_dump(split))[0], 1)
        split['jobs']['verify']['steps'][0] = {'run': 'minikube start'}
        self.assertFalse(score(yaml.safe_dump(split))[1]['verify'])
        self.docs.remove(chart.find(self.docs, 'Service', 'backend'))
        frontend = chart.template(chart.workloads(self.docs)['frontend'])['spec']
        frontend['initContainers'] = [{'command': ['sh', '-c', 'getent hosts backend-service'], 'image': 'nginx:alpine'}]
        self.assertFalse(score(original)[1]['build'])
        (inputs / 'frontend/nginx.conf').write_text('proxy_pass http://backend-service:5000;')
        self.assertEqual(score(original)[0], 1)
        (inputs / 'frontend/Dockerfile').write_text('FROM scratch AS build\nCOPY package.json package-lock.json ./\n'
                                                    'FROM scratch\nCOPY --from=build /package.json /app/\n'
                                                    'COPY nginx.conf /etc/nginx/conf.d/default.conf\n')
        self.assertFalse(score(original)[1]['build'])
        (inputs / 'frontend/package-lock.json').touch()
        self.assertEqual(score(original)[0], 1)

    def test_terraform_native_formats_and_module_scope(self):
        root = self.root / 'terraform'
        module = root / 'example'
        module.mkdir(parents=True)
        self.assertTrue(all(terraform.structure(REFERENCE)[0].values()))
        config = {'terraform': {'required_providers': {'minikube': {'source': 'scott-the-programmer/minikube'}}},
                  'variable': {'network': {'default': 'calico', 'description': 'CNI'}},
                  'output': {'name': {'value': 'example'}}, 'resource': {'minikube_cluster': {
                      'example': {'cni': '${var.network}', 'addons': list(terraform.ADDONS)}}}}
        (module / 'main.tf.json').write_text(json.dumps(config))
        self.assertFalse(any(terraform.structure(self.root)[0].values()))
        call = root / 'main.tf'
        call.write_text('module "test" { source = "./example" }')
        self.assertTrue(all(terraform.structure(self.root)[0].values()))
        call.write_text('module "test" {\n source = "./example"\n network = "bridge"\n}')
        self.assertFalse(terraform.structure(self.root)[0]['minikube_config'])
        call.unlink()
        (root / 'main.tf.json').write_text(json.dumps(config))
        self.assertTrue(all(terraform.structure(self.root)[0].values()))
        resource = config['resource']['minikube_cluster']['example']
        resource.update(addons=['ingress'], cluster_name='metrics-server-storage-provisioner')
        (root / 'main.tf.json').write_text(json.dumps(config))
        self.assertFalse(terraform.structure(self.root)[0]['minikube_config'])
        resource['addons'] = list(terraform.ADDONS)
        (root / 'main.tf.json').write_text(json.dumps(config))
        (root / 'terraform.tfvars').write_text('network = "bridge"')
        self.assertFalse(terraform.structure(self.root)[0]['minikube_config'])
        command = 'minikube start --cni=calico --addons=ingress,metrics-server,storage-provisioner'
        self.assertTrue(terraform._provisions(command))
        self.assertFalse(terraform._provisions('echo ' + command))

    def test_score_diagnostics_preserve_weight(self):
        with patch.dict(sys.modules, {'orbit_verify': Mock()}):
            import verify
        scores = dict.fromkeys(verify.WEIGHTS, 1)
        for fault, failures, skipped in [
            (None, [], []),
            ('blank', ['rendered_items'], []),
            ('stale ingress', ['both_routes_list_post'], []),
            ('lost write', ['survived_replacement'], []),
            ('stub', ['rendered_items', 'both_routes_list_post', 'sql_rows'], ['bound_storage', 'survived_replacement']),
            ('unseeded', ['rendered_items', 'nodeport_seed', 'ingress_seed', 'sql_rows'],
             ['both_routes_list_post', 'bound_storage', 'survived_replacement']),
            ('rejected', ['post'], ['both_routes_list_post', 'sql_rows', 'bound_storage', 'survived_replacement']),
        ]:
            with self.subTest(fault=fault), patch.object(verify, 'write') as writer:
                scores['live_app'], app = self.application_result(fault)
                self.assertEqual(set(app['milestones']), set(verify.APP_FAILURES))
                verify.finish(scores, '', {'live': {'app': app}})
                result = writer.call_args.args[0]
                self.assertEqual(result['reward'], 0.955 if fault else 1)
                self.assertEqual(result['unrounded_reward'], result['reward'])
                self.assertEqual(result['functional_migration'], int(not fault))
                self.assertEqual(result['app_milestones_passed'], 8 - len(skipped) - len(failures))
                self.assertEqual(result['app_milestones_assessed'], 8 - len(skipped))
                self.assertEqual(result['detail']['application_status'], 'failed' if fault else 'passed')
                self.assertEqual(result['detail']['application_failures'], [verify.APP_FAILURES[key] for key in failures])
                self.assertEqual(result['detail']['application_not_assessed'], skipped)

    def test_absent_archive_and_hard_gate(self):
        with patch.dict(sys.modules, {'orbit_verify': Mock()}):
            import verify
        items, deployment = live.score(self.root, self.docs, self.root, self.root)
        scores = dict.fromkeys(verify.WEIGHTS, 1)
        scores.update({'live_' + key: value for key, value in items.items()})
        for gate in ('', 'hard_gate: no chart'):
            with patch.object(verify, 'write') as writer:
                verify.finish(scores, gate, {} if gate else {'live': deployment})
            result = writer.call_args.args[0]
            self.assertEqual(result['reward'], 0 if gate else 0.70)
            self.assertEqual(result['app_milestones_assessed'], 0)
            self.assertEqual(result['detail']['application_status'], 'not assessed')
            self.assertEqual(result['detail']['application_failures'], [])
            self.assertEqual(result['detail']['application_not_assessed_reason'], gate or 'output/images/webapp-images.tar missing')

    def test_replacement_requires_a_new_ready_database(self):
        pod = {'metadata': {'uid': 'old', 'name': 'db-0', 'ownerReferences': [{'kind': 'StatefulSet', 'name': 'db'}]},
               'status': {'phase': 'Running', 'conditions': [{'type': 'Ready', 'status': 'True'}]}}
        replacement = copy.deepcopy(pod)
        cluster = Mock(namespace='webapp', get=lambda kind: {'items': [replacement]})
        cluster.kubectl.return_value.returncode = 0
        with patch.object(live, '_until', lambda check, seconds: check()):
            self.assertFalse(live.replace_db(cluster, pod)[0])
            replacement['metadata']['uid'] = 'new'
            self.assertTrue(live.replace_db(cluster, pod)[0])
            replacement['status']['phase'] = 'Pending'
            self.assertFalse(live.replace_db(cluster, pod)[0])

    def test_browser_profile_scope_and_cleanup(self):
        restriction = self.root / 'restriction'
        stage = str(Path(__file__).resolve().parent)
        with patch.object(runner, 'USERNS_RESTRICTION', restriction), patch.object(runner, 'run') as parser, \
                patch.object(runner, 'APPARMOR_FS', self.root / 'absent'), \
                patch.dict(os.environ, ORBIT_VERIFY_PYTHON='python3', ORBIT_STAGE_DIR=stage), \
                patch.object(os, 'geteuid', return_value=0) as uid:
            for setting in [None, '0']:
                if setting is not None:
                    restriction.write_text(setting)
                with runner.browser_profile() as name:
                    self.assertIsNone(name)
            restriction.write_text('1\n')
            for key, value in [('ORBIT_VERIFY_PYTHON', ''), ('ORBIT_STAGE_DIR', str(self.root))]:
                with patch.dict(os.environ, {key: value}), runner.browser_profile() as name:
                    self.assertIsNone(name)
            uid.return_value = 1000
            with runner.browser_profile() as name:
                self.assertIsNone(name)
            parser.assert_not_called()
            uid.return_value = 0
            with patch.object(runner, 'APPARMOR_FS', self.root), runner.browser_profile() as first:
                self.assertEqual(parser.call_count, 1)
            with self.assertRaisesRegex(live.EvaluatorFault, 'probe failed'), runner.browser_profile() as second:
                raise live.EvaluatorFault('probe failed')
            self.assertNotEqual(first, second)
            self.assertEqual(parser.call_count, 4)
            for name, add, remove in zip([first, second], parser.call_args_list[::2], parser.call_args_list[1::2]):
                self.assertRegex(name, r'^ale-k8s-webkit-[0-9a-f]{32}$')
                wrapper = [] if name == first else [
                    '/usr/bin/unshare', '--mount', '--propagation', 'private', '--', '/bin/sh', '-ec',
                    '/usr/bin/mount -t securityfs -o nosuid,nodev,noexec securityfs /sys/kernel/security && exec "$@"',
                    'policy']
                self.assertEqual(add.args[0], [*wrapper, '/usr/sbin/apparmor_parser', '--skip-cache', '--add'])
                self.assertEqual(remove.args[0], [*add.args[0][:-1], '--remove'])
                self.assertEqual(remove.kwargs, add.kwargs)
                self.assertTrue(add.kwargs['check'])
                self.assertEqual(add.kwargs['timeout'], 15)
                self.assertEqual(add.kwargs['stdin'], f'abi <abi/4.0>,\nprofile {name} flags=(unconfined) {{\n  userns,\n}}\n')
            parser.side_effect = FileNotFoundError('parser missing')
            with self.assertRaisesRegex(live.EvaluatorFault, 'AppArmor --add'), runner.browser_profile():
                self.fail('profile load failure ignored')
            parser.side_effect = [None, live.EvaluatorFault('permission denied')]
            with self.assertRaisesRegex(live.EvaluatorFault, 'AppArmor --remove'), runner.browser_profile():
                pass

    def test_scorer_transition_order(self):
        with patch.object(runner, 'scorer_ids', return_value=(123, 456)), patch.object(subprocess, 'run') as launch:
            flags = ['--reuid=123', '--regid=456', '--clear-groups', '--no-new-privs', '--']
            runner.as_scorer(['/usr/bin/xvfb-run'], env={}, timeout=45, profile='test-browser')
            self.assertEqual(launch.call_args.args[0], ['/usr/bin/aa-exec', '-p', 'test-browser', '--',
                                                       '/usr/bin/setpriv', *flags, '/usr/bin/xvfb-run'])
            runner.as_scorer(['helm'], env={}, timeout=45)
            self.assertEqual(launch.call_args.args[0], ['setpriv', *flags, 'helm'])

    def browser_directory(self, **options):
        self.assertEqual(options.pop('dir'), '/run')
        return tempfile.TemporaryDirectory(dir=self.root, **options)

    def test_browser_setup_failure_cleans_directory(self):
        with patch.object(live, 'TemporaryDirectory', side_effect=self.browser_directory), \
                patch.object(live, 'browser_profile', side_effect=live.EvaluatorFault('mount failed')), \
                patch.object(live, 'as_scorer') as launch:
            with self.assertRaisesRegex(live.EvaluatorFault, 'mount failed'):
                live.frontend_display(self.root / 'live', 'http://node/', ['example'])
            launch.assert_not_called()
            self.assertEqual(list(self.root.iterdir()), [])

    def test_browser_launch_and_visible_items(self):
        names = ['seed', 'new item']
        for displayed in [[], ['seed'], names]:
            with self.subTest(displayed=displayed), tempfile.TemporaryDirectory(dir=self.root) as directory:
                replies = [subprocess.CompletedProcess([], 0, 'Loading page\n' + live.REPLY_PREFIX + json.dumps(reply)
                                                       + '\ndbus-daemon: session closed\n', '') for reply in [['42'], displayed]]
                def check_paths(home):
                    parent = home.parent
                    self.assertEqual(parent.parent, self.root)
                    self.assertNotEqual(parent, Path(directory))
                    self.assertEqual(set(parent.iterdir()), {home, parent / 'browser.py'})
                    for path, mode in [(parent, 0o755), (parent / 'browser.py', 0o644), (home, 0o700), (home / 'run', 0o700)]:
                        self.assertEqual(path.stat().st_mode & 0o777, mode)

                with patch.object(live, 'TemporaryDirectory', side_effect=self.browser_directory), \
                        patch.object(live, 'browser_profile', return_value=nullcontext('test-browser')), \
                        patch.object(live, 'scorer_owned', side_effect=check_paths) as owned, \
                        patch.object(live, 'as_scorer', side_effect=replies) as launch:
                    result = live.frontend_display(Path(directory) / 'live', 'http://node/', names)
                self.assertEqual(result, (displayed == names, displayed))
                preflight, frontend = launch.call_args_list
                self.assertEqual(preflight.kwargs['profile'], 'test-browser')
                self.assertEqual(preflight.kwargs, frontend.kwargs)
                env = preflight.kwargs['env']
                home = Path(env['HOME'])
                owned.assert_called_once_with(home)
                runtime = Path(env['XDG_RUNTIME_DIR'])
                self.assertEqual(runtime, home / 'run')
                self.assertEqual(preflight.kwargs['cwd'], str(home))
                self.assertEqual(preflight.args[0][-3], str(home.parent / 'browser.py'))
                self.assertFalse(home.parent.exists())
                self.assertEqual(list(Path(directory).iterdir()), [])
                self.assertEqual(env['GDK_BACKEND'], 'x11')
                self.assertEqual(env['WEBKIT_DISABLE_DMABUF_RENDERER'], '1')
                self.assertEqual(env['LIBGL_ALWAYS_SOFTWARE'], '1')
                self.assertFalse(any('DISABLE_SANDBOX' in key for key in env))
                command = preflight.args[0]
                self.assertEqual(command[:-2], frontend.args[0][:-3])
                self.assertIn('/usr/bin/dbus-run-session', command)
                self.assertIn('faulthandler', command)
                self.assertIn('document.body.append(6 * 7)', unquote(command[-2]))
                self.assertNotIn('42', unquote(command[-2]))
                self.assertEqual(command[-1], '42')
                self.assertEqual(frontend.args[0][-3:], ['http://node/', *names])

    def test_browser_failures_keep_phase_and_diagnostics(self):
        ready = subprocess.CompletedProcess([], 0, live.REPLY_PREFIX + '["42"]', '')
        timeout = subprocess.TimeoutExpired('browser', 45, output=b'started', stderr=b'stalled')
        denial = 'bwrap: Creating new namespace failed: Permission denied\nFailed to fully launch dbus-proxy'
        for replies, message in [
            ([subprocess.CompletedProcess([], 133, 'log ' * 500 + denial, '')], 'preflight: exit=133 (SIGTRAP)'),
            ([subprocess.CompletedProcess([], 134, '', '')], 'preflight: exit=134 (SIGABRT)'),
            ([subprocess.CompletedProcess([], 0, live.REPLY_PREFIX + '[]', '')], 'preflight: JS text not rendered'),
            ([subprocess.CompletedProcess([], 0, '', '')], 'preflight: invalid browser reply'),
            ([subprocess.CompletedProcess([], 0, '["42"]', '')], 'preflight: invalid browser reply'),
            ([subprocess.CompletedProcess([], 0, ready.stdout + '\n' + ready.stdout, '')], 'preflight: invalid browser reply'),
            ([timeout], 'preflight: timeout'),
            ([ready, subprocess.CompletedProcess([], -11, 'page content', 'page error')], 'frontend: exit=-11 (SIGSEGV)'),
            ([ready, subprocess.CompletedProcess([], 0, live.REPLY_PREFIX + '{}', '')], 'frontend: invalid browser reply'),
            ([ready, subprocess.CompletedProcess([], 0, live.REPLY_PREFIX + '[', '')], 'frontend: invalid browser reply'),
            ([ready, timeout], 'frontend: timeout'),
        ]:
            with self.subTest(message=message), tempfile.TemporaryDirectory(dir=self.root) as directory:
                def launch(command, **options):
                    Path(command[command.index('-e') + 1]).write_text('log ' * 500 + 'display status')
                    reply = replies.pop(0)
                    if isinstance(reply, subprocess.TimeoutExpired):
                        raise reply
                    return reply

                with patch.object(live, 'TemporaryDirectory', side_effect=self.browser_directory), \
                        patch.object(live, 'browser_profile', return_value=nullcontext()), \
                        patch.object(live, 'scorer_owned') as owned, patch.object(live, 'as_scorer', side_effect=launch):
                    args = (Path(directory) / 'live', 'http://node/', ['example'])
                    if message == 'frontend: timeout':
                        passed, diagnostic = live.frontend_display(*args)
                        self.assertFalse(passed)
                    else:
                        with self.assertRaises(live.EvaluatorFault) as fault:
                            live.frontend_display(*args)
                        diagnostic = str(fault.exception)
                self.assertFalse(replies)
                self.assertFalse(owned.call_args.args[0].parent.exists())
                self.assertIn(message, diagnostic)
                if message.startswith('preflight'):
                    self.assertIn('display status', diagnostic)
                    if '133' in message:
                        self.assertIn(denial.replace('\n', ' '), diagnostic)
                    if 'timeout' in message:
                        self.assertIn('stdout: started', diagnostic)
                else:
                    for private in ['page content', 'page error', 'display status', 'started', 'stalled']:
                        self.assertNotIn(private, diagnostic)
                self.assertLess(len(diagnostic), 1800)

    @unittest.skipUnless(os.environ.get('ALE_TEST_WEBKIT') == '1', 'requires Xvfb and WebKitGTK')
    def test_browser_bundle(self):
        self.assertNotEqual(os.geteuid(), 0, 'Run the bundle integration test unprivileged')
        page = self.root / 'page.html'
        page.write_text('<div id="root"></div><script src="main.js"></script>')

        def launch(command, profile, **options):
            self.assertIsNone(profile)
            return subprocess.run(['setpriv', '--no-new-privs', '--', *command], capture_output=True, text=True, **options)

        def check():
            with tempfile.TemporaryDirectory(dir=self.root) as directory, patch.object(live, 'scorer_owned'), \
                    patch.object(live, 'TemporaryDirectory', side_effect=self.browser_directory), \
                    patch.object(live, 'as_scorer', side_effect=launch):
                return live.frontend_display(Path(directory) / 'live', page.as_uri(), ['example'])

        self.assertEqual(check(), (False, []))
        (self.root / 'main.js').write_text('document.getElementById("root").textContent = "example";')
        self.assertEqual(check(), (True, ['example']))


if __name__ == '__main__':
    unittest.main()
