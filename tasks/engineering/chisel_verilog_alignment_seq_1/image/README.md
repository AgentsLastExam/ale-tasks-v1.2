# Toolchain asset

`assets/softwares/toolchain.tar` contains the v1.1 VM installations of
`/opt/firtool-1.138.0`, `/opt/oss-cad-suite-20260422`, `/opt/sbt-1.9.9`, and
`/home/user/.sbt` (as `sbt-cache`). It preserves their original links and modes.
Its size is 3,149,342,720 bytes and SHA-256 is
`95fb38a9ac1548ef875a93d49080065744a05842fda57381f251c8bddd718d1f`.
The binary hashes for firtool, Yosys, and sbt respectively are
`ecf4eaacabf7242eab520e648dc624fcf8c1a444a4532ca9f0adfd7ce2035d10`,
`d6c7562d47eab71f8d9e67fb85ba043664275363b8cbe562059062f8ca18508b`, and
`6418392e2e10ab781bb2ea20d6c42368abf0b33432681952ee01aa3193a2bed1`.

The toolchain asset was taken from the frozen v1.1 image. Installed VM state is
not itself a rebuild recipe. The additional `coursier-cache.tar` contains the
Maven artifacts fetched by sbt 1.9.9 while compiling a Scala 2.13.12 project
using Chisel 6.5.0. It is 75,192,320 bytes with SHA-256
`2f983c2ce3a978601afd72fc94630a136758ddfb092a7dbb57768b932db3e1df`.
The tools and cache must be published through the ALE private Task asset store.
