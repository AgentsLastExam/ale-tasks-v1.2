# K8s payment fixed-draft local validation attempt

The selected task is `computing_math/k8s_payment_api_root_cause_analysis`, v1.1
variant 0 (`base`). Inventory pins source commit
`c53bb8d57a8cb456db207377a9901bcefb364ec1` and task revision
`sha256:09b889a7e37c23aa6da011afe5506f2f466c68c9775fd9f601b555b9b07b6c19`.
The exact-revision VM Codex/Astra-high baseline scored 0.697727. The migrated
task at repository
commit `b0ca694cdb1e1685475ba119a9a7fb3771b6e10a` has no task-file differences
from `4b357763d9302ab90a85b8d1cef3c67520609b95`, whose prior Docker validation
scored untouched/oracle 0/1 and whose prior fresh Codex/Astra-high run scored
0.697727. That earlier run used dirty local assets and is not evidence of a
fixed-draft validation.

Private dataset `agents-last-exam/ale-tasks-152`, draft #1 revision
`d5f9140f105d98dbb83babfd76a7b5f22b797483` was pulled into a clean task copy.
All six asset hashes matched the
task manifest, none had executable bits, and ALE asset status was clean.
Engine `6a714d3d77924f18f3b34d1fcc694b30e7d61730` accepts the selected-file
artifact manifest; engine main `aa6c51df057b425288a545f2478fb67bffeead19`
does not. The clean task's image-source digest
`sha256:912eff9e42556753c3be50c087d493bc16cead4c4e2760203ba1c3bb6d245f3b`
matches the earlier Docker lock and cached image
`sha256:3ef81b64201fe0a4dcae7588e4f0b514e5e1da6182e6272a9bddfaa017f631be`.

The old input files were mode 0666 in directories mode 0777; the fixed draft
pull has file mode 0664 and directory mode 0775. ALE's tree digest includes
file bytes and executable bits, but ignores other permission bits and directory
modes, so the equal image-source digest alone does not prove identical Docker
COPY layer contents. The clean-pull modes were retained.
ALE [PR #37](https://github.com/AgentsLastExam/ale/pull/37) updates the local
build cache to include the full permission bits; its unit tests passed, but it
has not yet been validated against a real Docker build.

The clean inputs produced solver image
`sha256:20dcffe13a00086e8efb808eff285b87018a1705a9e2c3ed951bf546a9d7fa0b`
and verifier image
`sha256:7cca0fd7e1fde9a5ec5ad9051bfaa63d09cab5eedba54fc4c4f6104b0a15b825`.
Both images were reused from cache on the validation retry. The first attempt
reached the solver image check but timed out after 120 seconds; the check's
Python process was observed waiting for a filesystem page. A retry used a
temporary wrapper that increased only the Docker image-check timeout to 600
seconds; both image checks then passed.

The retry's untouched episode failed during provision with
`ProviderStartError: guest service did not answer`, before scoring. Its result
has status `env_error` and empty metrics, not a reward of zero. The guest
health check has a separate 60-second timeout; available traces do not establish
whether guestd would have responded later. The subsequently started oracle
episode was interrupted before scoring. Thus fixed-draft untouched/oracle 0/1
and a fresh Codex/Astra-high comparison remain unverified.
