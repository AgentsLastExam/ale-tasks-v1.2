# Historical artifact probes

These probes were written against the withdrawn artifact-selection PR stack.
They are retained as historical evidence, not runnable tests of the current engine.
They depend on removed fields and private interfaces and must not be used to claim
current parity. Their associated reports apply only to the recorded revisions.

For the current contract use `../tests/test_simple_artifacts.py`, the schema loader
check, and fresh task validation. ALE now follows links and skips failed copies;
filesystem-specific scoring belongs to task verifiers. New probes must use only
`task.yaml`'s `artifacts` list, not emulate the removed configuration fields.
