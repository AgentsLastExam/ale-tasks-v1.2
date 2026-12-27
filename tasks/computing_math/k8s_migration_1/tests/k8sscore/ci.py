"""Static evidence for five stages on a reachable Actions dependency path."""

import fnmatch
import itertools
import posixpath
import re
import shlex
from collections import defaultdict
from functools import lru_cache
from graphlib import CycleError, TopologicalSorter

import yaml

from . import chart
from .chart import as_dict, as_list
from .live import normalize

CI_STAGES = ('build', 'test', 'security', 'deploy', 'verify')
ROLES = {'frontend', 'backend'}
TRIGGERS = {'push', 'pull_request', 'pull_request_target', 'workflow_dispatch', 'workflow_call', 'workflow_run',
            'schedule', 'release', 'repository_dispatch', 'merge_group', 'create', 'deployment', 'check_run'}


def enabled(step, event):
    condition = str(step.get('if', '')).strip().lower().removeprefix('${{').removesuffix('}}').strip()
    match = re.fullmatch(r"github\.event_name\s*(==|!=)\s*['\"]([\w_]+)['\"]", condition)
    if match:
        return (event == match[2]) == (match[1] == '==')
    return condition not in ('false', '0', 'failure()', 'cancelled()')


def expand(value, env):
    def expression(match):
        name = match[1].strip().removeprefix('env.')
        return str(env.get(name, 'ci-' + re.sub(r'[^a-z0-9-]+', '-', name.lower())))

    text = str(value)
    for _ in range(4):
        result = re.sub(r'\$\{\{(.*?)\}\}', expression, text)
        result = re.sub(r'\$\{([\w]+)\}|\$([\w]+)', lambda match: str(env.get(match[1] or match[2], match[0])), result)
        if result == text or len(result) > 131072:
            break
        text = result
    return text


def location(directory, name):
    result = posixpath.normpath(posixpath.join(directory, name))
    return '.' if result == '/checkout' else result.removeprefix('/checkout/')


class Checkout:
    def __init__(self, output, inputs, layout):
        self.output = output.resolve()
        self.inputs = inputs.resolve()
        self.base = layout == 'base'

    def path(self, name):
        name = location('.', name)
        if self.base and name.startswith('output/'):
            root, name = self.output, name[7:]
        elif self.base and name.startswith(('input/app/', 'app/')):
            root, name = self.inputs, name.split('app/', 1)[1]
        elif not self.base:
            if name.startswith('app/') and not (self.output / 'app').exists():
                root, name = self.inputs, name[4:]
            else:
                root = self.output
        else:
            return None
        if '\x00' in name or any(len(part.encode()) > 255 for part in name.split('/')):
            return None
        path = (root / name).resolve()
        return path if path.is_relative_to(root) else None

    def exists(self, name):
        path = self.path(name)
        return bool(path and path.exists())


def commands(script, checkout, directory, env, depth=0):
    if depth > 3:
        return
    script = script.replace('\\\n', ' ')
    script = re.sub(r'(?m)^\s*if\s+false\s*;?\s*then\b([\s\S]*?)\bfi\b',
                    lambda match: match[1].partition('else')[2], script)
    loop = re.search(r'(?m)^\s*for (\w+) in ([^;\n]+);?\s*do\b([\s\S]*?)\bdone\b', script)
    if loop:
        yield from commands(script[:loop.start()], checkout, directory, env, depth + 1)
        for value in expand(loop[2], env).split()[:32]:
            yield from commands(loop[3], checkout, directory, dict(env, **{loop[1]: value.strip('"')}), depth + 1)
        yield from commands(script[loop.end():], checkout, directory, env, depth + 1)
        return
    for line in script.splitlines():
        try:
            lexer = shlex.shlex(expand(line, env), posix=True, punctuation_chars=';&|<>')
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            continue
        for delimiter, group in itertools.groupby(tokens, lambda word: word in (';', '&&', '||', '|', '&')):
            words = list(group)
            if delimiter:
                continue
            words = [expand(word, env) for word in words]
            while words and words[0] in ('sudo', 'then', 'do', 'env', 'export'):
                words.pop(0)
            while words and re.match(r'^\w+=', words[0]):
                key, value = words.pop(0).split('=', 1)
                env[key] = value
            if not words:
                continue
            if words[0] == 'exit':
                return
            original = words[0]
            words[0] = posixpath.basename(original)
            if words[0] == 'cd' and len(words) == 2:
                directory = location(directory, words[1])
            yield directory, words
            if words[0] in ('sh', 'bash') and any(arg in ('-c', '-lc', '-ec') for arg in words[1:]):
                yield from commands(words[-1], checkout, directory, env.copy(), depth + 1)
            elif words[0] in ('sh', 'bash', 'source', '.') or original.endswith('.sh'):
                name = original if original.endswith('.sh') else next((arg for arg in words[1:] if not arg.startswith('-')), '')
                path = checkout.path(location(directory, name))
                if path and path.is_file() and path.stat().st_size < 65536:
                    yield from commands(chart.read_text(path), checkout, directory, env.copy(), depth + 1)
            elif words[:2] == ['docker', 'run']:
                rest = words[2:]
                while rest and rest[0].startswith('-'):
                    option = rest.pop(0)
                    if rest and option in ('-e', '--env', '-v', '--volume', '-w', '--workdir', '--network', '--name', '-u', '--user'):
                        rest.pop(0)
                if rest and 'aquasec/trivy' in rest[0]:
                    yield directory, ['trivy', *rest[1:]]
                elif len(rest) > 1:
                    for _, nested in commands(shlex.join(rest[1:]), checkout, directory, env.copy(), depth + 1):
                        yield directory, ['ci-container-command', rest[0], *nested]


def options(words, *flags):
    for index, word in enumerate(words):
        flag, equals, value = word.partition('=')
        if flag in flags and (equals or index + 1 < len(words)):
            yield value if equals else words[index + 1]


def option(words, *flags, default=''):
    return next(options(words, *flags), default)


def missing_inputs(source, recipe):
    for args in re.findall(r'(?im)^\s*COPY[ \t]+(.+)$', recipe.replace('\\\n', ' ')):
        if args.startswith(('--', '[', '<<')):
            continue
        try:
            paths = shlex.split(args)[:-1]
        except ValueError:
            continue
        for name in paths:
            if re.fullmatch(r'[\w./-]+', name) and '..' not in name.split('/'):
                if not (source / name.lstrip('/')).exists():
                    return True
    return False


def proxy_compatible(context, docs):
    backend = chart.workload_services(docs)['backend']
    if any(chart.name_of(item['service']) == 'backend' and any(port['port'] == 5000 for port in item['ports'])
           for item in backend):
        return True
    alias = chart.find(docs, 'Service', 'backend')
    if str(as_dict(as_dict(alias).get('spec')).get('externalName')).split('.')[0] == 'backend-service':
        return True
    frontend = chart.workloads(docs)['frontend']
    container = chart.main_container(frontend)
    spec = as_dict(chart.template(frontend).get('spec'))
    mounts = {entry.get('name') for entry in map(as_dict, as_list(container.get('volumeMounts')))
              if str(entry.get('mountPath', '')).startswith('/etc/nginx')}
    for volume in map(as_dict, as_list(spec.get('volumes'))):
        if volume.get('name') in mounts:
            config = chart.find(docs, 'ConfigMap', as_dict(volume.get('configMap')).get('name') or '')
            if config and 'backend-service' in str(config.get('data')):
                return True
    for process in [container, *map(as_dict, as_list(spec.get('initContainers')))]:
        startup = ' '.join(map(str, as_list(process.get('command')) + as_list(process.get('args'))))
        if re.search(r'(?m)^[^#\n]*\b(?:sed|proxy_pass)\b[^\n]*backend-service', startup):
            return True
    config = context / 'nginx.conf'
    recipe = context / 'Dockerfile'
    if recipe.is_file() and re.search(r'(?im)^RUN\s+sed\b[^\n]*backend-service[^\n]*\.conf', chart.read_text(recipe)):
        return True
    return not config.is_file() or not re.search(r'\bbackend:5000\b', chart.read_text(config))


def _is_pytest(command):
    return command[0] in {"pytest", "py.test"} or (
        re.fullmatch(r"python(\d(\.\d+)?)?", command[0]) is not None and command[1:3] == ["-m", "pytest"])


def _is_npm_test(command):
    if command[0] != "npm":
        return False
    rest = list(command[1:])
    while rest and rest[0].startswith("-"):  # npm --prefix app/frontend test
        option = rest.pop(0)
        if option in {"--prefix", "-C", "--workspace", "-w"} and rest:
            rest.pop(0)
    return rest[:1] in (["test"], ["t"]) or rest[:2] == ["run", "test"]


def _sets_github_env_kubeconfig(command):
    """echo/printf "KUBECONFIG=..." >> $GITHUB_ENV (or | tee -a $GITHUB_ENV)."""
    if not any("KUBECONFIG=" in token for token in command):
        return False
    return any(token.strip('"') in {"$GITHUB_ENV", "${GITHUB_ENV}"} or token.endswith(("$GITHUB_ENV", "${GITHUB_ENV}"))
               for token in command[1:])


def graph(workflow):
    trigger = workflow.get('on', workflow.get(True))
    events = [trigger] if isinstance(trigger, str) else list(trigger) if isinstance(trigger, (list, dict)) else []
    if not any(str(event) in TRIGGERS for event in events):
        raise ValueError('no recognized trigger')
    jobs = as_dict(workflow.get('jobs'))
    dependencies = {}
    for name, job in jobs.items():
        if not isinstance(job, dict) or not (job.get('runs-on') and as_list(job.get('steps')) or job.get('uses')):
            raise ValueError('invalid job')
        for step in as_list(job.get('steps')):
            if (not isinstance(step, dict) or ('uses' in step) == ('run' in step)
                    or not isinstance(step.get('uses', step.get('run')), str)):
                raise ValueError('invalid workflow step')
        needs = job.get('needs', [])
        dependencies[name] = needs if isinstance(needs, list) else [needs]
        if any(not isinstance(parent, str) or parent not in jobs for parent in dependencies[name]):
            raise ValueError('unknown dependency')
    order = list(TopologicalSorter(dependencies).static_order())
    paths = {}
    for event in sorted({str(entry) for entry in events} & TRIGGERS):
        active = {}
        for name in order:
            if enabled(jobs[name], event) and all(parent in active for parent in dependencies[name]):
                active[name] = dependencies[name]
        paths[event] = active
    return paths


def matrix(job):
    config = as_dict(as_dict(job.get('strategy')).get('matrix'))
    keys = [key for key in config if key not in ('include', 'exclude')]
    rows = [dict(zip(keys, values)) for values in itertools.islice(
        itertools.product(*(as_list(config[key]) for key in keys)), 64)] if keys else []
    rows += as_list(config.get('include'))
    return [{'matrix.' + str(key): value for key, value in as_dict(row).items()}
            for row in rows if row not in as_list(config.get('exclude'))] or [{}]


def image_roles(images):
    return {role for role, _, _ in images}


def stages(facts, selected=None):
    built = selected if selected is not None else facts['built']
    tested = {role for role, path in facts['tested'] if role not in image_roles(built) or any(
        role == tier and path == source for tier, _, source in built)}
    return {'build': image_roles(built) == ROLES, 'test': tested == ROLES,
            'security': image_roles(built & facts['scanned']) == ROLES, 'deploy': False, 'verify': False}


def check_proxy(checks, images, docs, facts, errors):
    for image in images:
        role, _, source = image
        if role == 'frontend' and image not in facts['adapted'] and not proxy_compatible(source, docs):
            checks['build'] = False
            errors.add('frontend rebuild retains incompatible Compose proxy')


class Job:
    def __init__(self, checkout, docs, render, name, job, inherited):
        self.checkout, self.docs, self.render = checkout, docs, render
        self.name = name
        self.facts = defaultdict(set, {key: set(value) for key, value in inherited.items()})
        runner = job.get('runs-on', '')
        self.local = 'shared:' + str(runner) if 'self-hosted' in str(runner) else ''
        self.cluster = self.local
        self.checked_out = False
        self.daemon = {entry for target, entry in self.facts['shared_daemon'] if target == self.local}
        self.archives = defaultdict(set)
        self.in_node = False
        self.adapted = set()
        self.config_files = {}
        self.kubeconfig = ''
        self.credential = ''
        self.errors = set()
        self.results = []

    def matching(self, images, name):
        return {entry for entry in images if entry[1] == normalize(name)}

    def build(self, directory, context, tags, dockerfile='', push=False):
        source = self.checkout.path(location(directory, context))
        recipe = self.checkout.path(location(directory, dockerfile)) if dockerfile else source and source / 'Dockerfile'
        if not self.checked_out or not source or not recipe or not recipe.is_file():
            self.errors.add('build context or Dockerfile missing from checkout')
            return
        instructions = chart.read_text(recipe)
        if not re.search(r'(?im)^\s*FROM\s+\S+', instructions) or missing_inputs(source, instructions):
            self.errors.add('Dockerfile missing FROM or a literal COPY input')
            return
        role = ('frontend' if (source / 'package.json').is_file() and (source / 'src').is_dir() else
                'backend' if (source / 'requirements.txt').is_file() and (source / 'app.py').is_file() else None)
        if not role:
            return
        images = {(role, normalize(tag), source) for tag in tags if tag and '$' not in tag}
        self.daemon.update(images)
        self.facts['built'].update(images)
        if source in self.adapted:
            self.facts['adapted'].update(images)
        if push:
            self.facts['registry'].update(images)
        if self.in_node and self.local:
            self.facts['loaded'].update((self.local, entry) for entry in images)

    def scan(self, name):
        self.facts['scanned'].update(self.matching(self.daemon | self.facts['registry'], name))

    def action(self, action, params):
        if action == 'actions/checkout':
            self.checked_out = True
        elif action == 'docker/build-push-action':
            previous = self.daemon.copy()
            self.build('.', params.get('context', '.'), re.split(r'[,\s]+', params.get('tags', '')),
                       params.get('file'), params.get('push', '').lower() == 'true')
            if params.get('load', '').lower() != 'true':
                self.daemon = previous
        elif action == 'actions/upload-artifact':
            for archive, images in self.archives.items():
                if any(fnmatch.fnmatch(archive, location('.', pattern)) or archive.startswith(location('.', pattern) + '/')
                       for pattern in params.get('path', '').splitlines()):
                    self.facts['artifacts'].update((params.get('name', 'artifact'), posixpath.basename(archive), entry)
                                                   for entry in images)
        elif action == 'actions/download-artifact':
            for name, archive, entry in self.facts['artifacts']:
                if params.get('name', name) == name:
                    target = archive if 'name' in params or params.get('merge-multiple', '').lower() == 'true' else name + '/' + archive
                    self.archives[location(params.get('path', '.'), target)].add(entry)
        elif action == 'aquasecurity/trivy-action' and params.get('scan-type', 'image') == 'image':
            self.scan(params.get('image-ref', ''))
            self.scan_archive(location('.', params.get('input', '')))
        elif action in ('medyagh/setup-minikube', 'helm/kind-action', 'engineerd/setup-kind', 'absaoss/k3d-action'):
            self.cluster = self.local = 'job:' + self.name
        elif action in ('azure/k8s-set-context', 'azure/aks-set-context', 'google-github-actions/get-gke-credentials'):
            target = (params.get('kubeconfig') or params.get('cluster-name') or params.get('cluster_name')
                      or params.get('k8s-url'))
            if target:
                self.cluster = 'remote:' + target

    def scan_archive(self, path):
        images = self.archives[path]
        if len(image_roles(images)) == 1:
            self.facts['scanned'].update(images)

    def command(self, words, directory, env):
        if words[:2] == ['docker', 'image']:
            words = ['docker', *words[2:]]
        pair = words[:2]
        if words[0] in ('echo', 'printf', 'base64', 'tee', 'install', 'cp', 'mv', 'cat'):
            destination = option(words, '>', '>>', default=words[-1] if words[0] in ('tee', 'install', 'cp', 'mv') else '')
            if destination and self.credential:
                self.config_files[destination] = 'remote:' + self.credential
                if destination.endswith('/.kube/config'):
                    self.cluster = self.config_files[destination]
        if _sets_github_env_kubeconfig(words):
            self.kubeconfig = next((word.split('KUBECONFIG=', 1)[1] for word in words if 'KUBECONFIG=' in word), '')
        if words[0] == 'minikube' and words[1:2] != ['start'] and not self.local:
            self.errors.add('Minikube command without a local profile')
        if pair == ['minikube', 'start'] or words[:3] in (['kind', 'create', 'cluster'], ['k3d', 'cluster', 'create']):
            self.cluster = self.local = self.local or 'job:' + self.name
        elif words[0] == 'sed' and '-i' in words and any('backend-service' in arg for arg in words):
            path = self.checkout.path(location(directory, words[-1]))
            if path and path.name == 'nginx.conf':
                self.adapted.add(path.parent)
        elif words[0] == 'eval' and 'minikube' in str(words) and 'docker-env' in str(words):
            self.in_node = True
        elif pair == ['docker', 'build'] or words[:3] == ['docker', 'buildx', 'build']:
            context = next((word for word in reversed(words[2:]) if self.checkout.exists(location(directory, word + '/Dockerfile'))), words[-1])
            self.build(directory, context, options(words, '-t', '--tag'), option(words, '-f', '--file'), '--push' in words)
        elif pair == ['docker', 'tag'] and len(words) == 4:
            for role, _, source in self.matching(self.daemon, words[2]):
                tagged = (role, normalize(words[3]), source)
                self.facts['built'].add(tagged)
                self.daemon.add(tagged)
                if (role, normalize(words[2]), source) in self.facts['scanned']:
                    self.facts['scanned'].add(tagged)
        elif pair == ['docker', 'push']:
            self.facts['registry'].update(self.matching(self.daemon, words[-1]))
        elif pair == ['docker', 'save']:
            path = option(words, '-o', '--output', '>')
            if path:
                self.archives[location(directory, path)] = {entry for tag in words[2:]
                                                            for entry in self.matching(self.daemon, tag)}
        elif pair == ['docker', 'load']:
            images = self.archives[location(directory, option(words, '-i', '--input', '<'))]
            self.daemon.update(images)
            if self.in_node and self.local:
                self.facts['loaded'].update((self.local, entry) for entry in images)
        elif words[:3] in (['minikube', 'image', 'load'], ['kind', 'load', 'docker-image'], ['kind', 'load', 'image-archive']):
            if not self.local:
                self.errors.add('local image load without a local cluster')
            for arg in words[3:]:
                images = self.archives[location(directory, arg)] | self.matching(self.daemon, arg)
                self.facts['loaded'].update((self.local, entry) for entry in images if self.local)
        elif pair == ['trivy', 'image']:
            self.scan(words[-1])
            self.scan_archive(location(directory, option(words, '--input')))
        elif words[0] == 'ci-container-command':
            for role, _, path in self.matching(self.daemon | self.facts['registry'], words[1]):
                if (_is_pytest(words[2:]) if role == 'backend' else _is_npm_test(words[2:])):
                    self.facts['tested'].add((role, path))
        elif self.checked_out and _is_npm_test(words):
            path = self.checkout.path(location(directory, option(words, '--prefix', '-C', default='.')))
            if path and (path / 'package.json').is_file():
                self.facts['tested'].add(('frontend', path))
        elif self.checked_out and _is_pytest(words):
            targets = [arg for arg in words[1:] if not arg.startswith('-') and ('/' in arg or arg.startswith('test'))]
            for target in targets or ['.']:
                path = self.checkout.path(location(directory, target.split('::')[0]))
                if path and path.exists():
                    for parent in (path, *list(path.parents)[:2]):
                        if (parent / 'requirements.txt').is_file():
                            self.facts['tested'].add(('backend', parent))
                            break
        elif pair == ['kubectl', 'config'] and 'set-cluster' in words and option(words, '--server'):
            self.cluster = 'remote:' + option(words, '--server')
        access = expand(option(words, '--kubeconfig', default=env.get('KUBECONFIG', self.kubeconfig)), env)
        cluster = self.config_files.get(access, self.cluster)
        server = option(words, '--server', '--kube-apiserver')
        if server:
            cluster = 'remote:' + server
        context = option(words, '--context', '--kube-context')
        if context and not (cluster == self.local and context == 'minikube'):
            cluster = cluster + '/' + context if cluster else ''
        namespace = option(words, '-n', '--namespace', default='default')
        if pair == ['helm', 'upgrade'] and ('--install' in words or '-i' in words):
            self.deploy(cluster, namespace, words, directory)
        if words[0] == 'kubectl' and 'rollout status' in ' '.join(words) and re.search(
                r'\b(?:deploy(?:ments?)?|sts|statefulsets?)[/ ](?:backend|frontend|db)\b', ' '.join(words)):
            for target, scope, checks in self.facts['deployed']:
                if cluster == target and namespace == scope:
                    self.results.append(dict(zip(CI_STAGES, (*checks[:4], True))))

    def deploy(self, cluster, namespace, words, directory):
        chart_dir = self.checkout.output / 'helm/webapp-chart'
        args = iter(words[2:])
        positional = []
        for arg in args:
            if arg in ('--set', '--set-string', '--values', '-f', '--timeout', '--namespace', '-n', '--kubeconfig',
                       '--kube-context', '--history-max', '--version', '--description'):
                next(args, None)
            elif not arg.startswith('-'):
                positional.append(arg)
        if (not cluster or not self.checked_out or len(positional) < 2 or '--dry-run' in words
                or self.checkout.path(location(directory, positional[1])) != chart_dir):
            self.errors.add('deploy missing cluster or deliverable chart path')
            return
        overrides = []
        for index, arg in enumerate(words):
            flag = arg.partition('=')[0]
            if flag not in ('--set', '--set-string', '--values', '-f'):
                continue
            value = option(words[index:], flag)
            if flag in ('--values', '-f'):
                path = self.checkout.path(location(directory, value))
                if not path or not path.is_file():
                    return
                value = str(path)
            overrides.extend([flag, value])
        release = positional[0]
        docs = self.docs
        if overrides or (namespace, release) != (chart.NAMESPACE, chart.RELEASE):
            docs = self.render(namespace, tuple(overrides), release)
        pulled = self.facts['registry']
        loaded = {entry for target, entry in self.facts['loaded'] if target == cluster}
        selected = set()
        for role in ROLES:
            workload = chart.workloads(docs)[role]
            if (as_dict(as_dict(workload).get('metadata')).get('namespace') or namespace) != namespace:
                continue
            container = chart.main_container(workload)
            policy = container.get('imagePullPolicy', 'IfNotPresent')
            available = (pulled if policy != 'Never' else set()) | (loaded if policy != 'Always' else set())
            selected.update(entry for entry in self.matching(available, str(container.get('image', ''))) if entry[0] == role)
        valid = image_roles(selected) == ROLES
        checks = stages(self.facts, selected if valid else None)
        if not valid:
            self.errors.add('deployed tags not delivered to target cluster')
        checks['deploy'] = valid
        check_proxy(checks, selected if valid else self.facts['built'], docs or self.docs, self.facts, self.errors)
        self.results.append(checks)
        if valid:
            self.facts['deployed'].add((cluster, namespace, tuple(checks[key] for key in CI_STAGES)))


def pipeline(workflow, event, dependencies, checkout, docs, render):
    completed, results, errors = {}, [], set()
    combined = defaultdict(set)
    for name, parents in dependencies.items():
        job = workflow['jobs'][name]
        inherited = defaultdict(set)
        for parent in parents:
            for key, values in completed[parent].items():
                inherited[key].update(values)
        completed[name] = defaultdict(set)
        defaults = as_dict(as_dict(job.get('defaults', workflow.get('defaults'))).get('run'))
        for row in matrix(job):
            state = Job(checkout, docs, render, str(name), job, inherited)
            settings = {'github.workspace': '/checkout', 'GITHUB_WORKSPACE': '/checkout', 'GITHUB_SHA': 'ci-github-sha',
                        **as_dict(workflow.get('env')), **as_dict(job.get('env')), **row}
            for step in as_list(job.get('steps')):
                if not enabled(step, event):
                    continue
                env = {**settings, **as_dict(step.get('env'))}
                params = {key: expand(value, env) for key, value in as_dict(step.get('with')).items()}
                state.action(str(step.get('uses', '')).split('@')[0].lower(), params)
                directory = expand(step.get('working-directory', defaults.get('working-directory', '.')), env)
                state.in_node = False
                credentials = re.findall(r'ci-secrets-[a-z0-9-]+', expand(step.get('run', ''), env))
                state.credential = credentials[0] if credentials else ''
                for cwd, words in commands(str(step.get('run', '')), checkout, directory, env):
                    state.command(words, cwd, env)
                if not state.local and re.search(r'\$\(\s*(?:\S*/)?minikube\s+ip\b', str(step.get('run', ''))):
                    state.errors.add('Minikube command without a local profile')
            if 'Minikube command without a local profile' in state.errors:
                state.facts['deployed'].clear()
                for result in state.results:
                    result['verify'] = False
            if state.local.startswith('shared:'):
                state.facts['shared_daemon'].update((state.local, entry) for entry in state.daemon)
            for key, values in state.facts.items():
                completed[name][key].update(values)
                combined[key].update(values)
            results.extend(state.results)
            errors.update(state.errors)
    if not results:
        checks = stages(combined)
        check_proxy(checks, combined['built'], docs, combined, errors)
        results.append(checks)
    best = max(results, key=lambda item: sum(item.values()))
    return sum(best.values()) / len(CI_STAGES), dict(best, diagnostics=sorted(errors), event=event,
                                                     layout='base' if checkout.base else 'output')


def score(ci_file, docs, render, inputs=None):
    missing = dict.fromkeys(CI_STAGES, False)
    if not ci_file.is_file():
        return 0.0, missing
    try:
        workflow = as_dict(yaml.safe_load(chart.read_text(ci_file)))
        paths = graph(workflow)
    except (yaml.YAMLError, ValueError, CycleError):
        return 0.0, dict(missing, diagnostics=['invalid workflow YAML, trigger or job graph'])
    output = ci_file.parents[2]
    render = lru_cache(maxsize=32)(render)
    results = [pipeline(workflow, event, dependencies, Checkout(output, inputs or output.parent / 'input/app', layout), docs, render)
               for event, dependencies in paths.items() for layout in ('base', 'output')]
    return max(results, key=lambda result: (result[0], result[1]['deploy']))
