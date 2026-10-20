# SEC Ubuntu package provenance

The four package hashes in the SEC image recipe were read from the Ubuntu
`jammy-updates` archive indexes on 2026-10-20. The `InRelease` signature was
verified with the Ubuntu archive keyring; its SHA-256 was
`954d9c6751ec69ecddde82d5a2a4331af7e1580a87af7f01d9ed760e51f8ad4a`, and the
signing-key fingerprint was `F6ECB3762474EDA9D21B7022871920D1991BC93C`.
Its SHA-256 entries verified the downloaded `main` and `universe` amd64
`Packages.xz` files before extracting the package filenames, versions and
hashes. The downloaded debs matched those hashes.

The exact Ubuntu 22 base digest and the four pinned packages in the recipe
were tested against an apt installation of the same versions on a hosted
runner ([run 39493861660](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39493861660)).
The installed package/version/status list, apt auto/manual state, and package
files and symlinks matched. The full committed task image and all 527 pinned
assets subsequently passed ALE untouched/oracle 0/1 on a reduced-resource hosted
runner ([run 39494761518](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39494761518)).
Its oracle copies references, so full-resource validation and a fresh same-agent
comparison with the VM baseline remain necessary.
