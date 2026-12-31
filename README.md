# base-images 🏗️

Distribution base images for [Infinito.Nexus](https://github.com/infinito-nexus/core)
and [package-manager](https://github.com/kevinveenbirkenbach/package-manager).

One image per distribution, one variant, every platform the upstream base
offers, published to GHCR:

```text
ghcr.io/kevinveenbirkenbach/base-<distro>:latest                   # always the newest build
ghcr.io/kevinveenbirkenbach/base-<distro>:<major>                  # moves with every build of the release line
ghcr.io/kevinveenbirkenbach/base-<distro>:<major>.<minor>[.<patch>]  # same, one level narrower
ghcr.io/kevinveenbirkenbach/base-<distro>:<release>.<unix-ts>      # one build, never moves
```

`<release>` is the most complete version the built image carries: `13.2` for
Debian (from `/etc/debian_version`), `26.04.1` for Ubuntu (from `VERSION`), `44`
for Fedora and `10` for CentOS (from `VERSION_ID`). `<unix-ts>` is the build
time, so `13.2.1767225600` is a full version an updater can order and pin.
Every tag of one build points at the same image, so a security update reaches
whoever pinned the major, the minor, or follows `latest`. The release comes out
of the built image, not from a list maintained here that could drift from what
the image actually is.

A build whose installed packages and installation scripts equal those of the
published `latest`, with its release tag already out, pushes nothing: a new
timestamp tag would make every pin bump for no change. The digests of the two
images cannot tell this, because the times in the layers change them with every
build.

A rolling distribution publishes `latest` alone: Arch carries a snapshot stamp
where the others carry a release, and a tag built from it would change on every
rebuild and never come back, so nobody could pin it.

## What is in them

The distribution, upgraded to the newest package its repositories carry at build
time, plus the build dependencies every consumer needs before it can install
anything of its own: a compiler toolchain, `git`, `curl`,
`ca-certificates`, `python3` with `venv` and `pip`, and the distribution's own
packaging tools. Nothing else: a consumer installs what it needs on top.

The CentOS image names its CA bundle in `/etc/nix/nix.conf` too, so that a Nix a
consumer installs finds it without the variables of a login shell.

Two programs of the upstream images are left out, because nothing here uses
them. Whoever needs one installs it on top:

| Distribution | Left out | What is missing without it | How to get it back |
| --- | --- | --- | --- |
| arch | `/usr/bin/captree` | the view of a process tree with its capabilities; `capsh`, `getcap`, `getpcaps` and `setcap` stay | remove its `NoExtract` line from `/etc/pacman.conf`, then `pacman -S libcap` |
| ubuntu | `/usr/bin/pebble` | the service manager that Canonical's images start with `pebble enter` | copy it from `ubuntu:26.04` |

## Distributions and platforms

Every distribution ships both platforms. Most take them from one
multi-platform upstream; Arch takes each from its own, because Docker Hub's
`archlinux` is amd64 only and arm64 comes from Arch Linux ARM, a separate
project with its own maintainers and package repositories.

| Distribution | amd64 upstream | arm64 upstream |
| --- | --- | --- |
| arch | `archlinux:latest` | `menci/archlinuxarm:base` |
| debian | `debian:13-slim` | `debian:13-slim` |
| ubuntu | `ubuntu:26.04` | `ubuntu:26.04` |
| fedora | `fedora:44` | `fedora:44` |
| centos | `quay.io/centos/centos:stream10` | `quay.io/centos/centos:stream10` |

Every upstream except Arch is pinned to one major, so a new upstream major can
no longer break the builds of a consumer unannounced. Minor and patch updates
arrive through the daily rebuild. [new-major.sh](scripts/build/new-major.sh)
checks the registries daily at 00:30 UTC through
[cron-new-major.yml](.github/workflows/cron-new-major.yml), opens one pull
request per distribution whose next major exists upstream, raising the pin in
[distros.sh](scripts/build/distros.sh), and starts its tests. Once they are
green it [merges itself](#updates-merge-themselves). Ubuntu counts in LTS steps,
because its `latest` moves with an LTS alone. A major that `HELD_BACK`
in the same file names gets no pull request and waits for a person. Run
`bash scripts/build/new-major.sh` to see the verdict without opening anything; it
ends with 2 when Docker Hub says neither that a tag exists nor that it does not.

[image.sh](scripts/build/image.sh) asks the registry for the digest behind each
upstream tag once per run and builds on exactly that digest, which the log
names. The daily rebuild therefore still follows the tag, while the release
probe and the pushed image can never stand on two different bases. The
Dockerfile accepts no upstream without a digest.

The Dockerfile selects the upstream by `TARGETARCH`, so one build command
produces both legs. The set is declared in
[scripts/build/distros.sh](scripts/build/distros.sh), and
[scripts/test/manifest.sh](scripts/test/manifest.sh) asserts after every
publish that the tag really carries it: a silently single-architecture image
under a tag that promises both is the failure this repository is shaped
against.

## Usage

```bash
make check DISTRO=debian          # build every declared platform, publish nothing
make build DISTRO=debian          # build for this host and load it locally
make test  DISTRO=debian          # run the contract against the local build
make test-unit                    # test the scripts themselves, no image needed
make test-all                     # build and contract-test every distribution
make check-all                    # the multi-platform build for every distribution
OWNER=<ns> make publish
```

`make build` loads a single-platform image, because a manifest list cannot live
in the local docker daemon. Use it for local work; use `check` to prove the
multi-platform build.

## Tests

Every test of an image runs the built image rather than reading a declaration,
because a dependency script that still names a package proves nothing about an
upstream that stopped shipping it. The tests in `tests/unit` run the scripts
against stand-ins for `docker`, `git`, `makepkg`, `gh`, `curl` and `python3`. They need
`go`, `jq` and Python with its YAML reader (`python3-yaml`), but no image and no
network.

| Test | What it catches |
| --- | --- |
| [contract.sh](scripts/test/contract.sh) | a consumer's toolchain missing or broken: `git`, `curl`, `gpg`, `rsync`, a compiler, `python3` **with** a working `venv` and `pip`, on Arch `yay`, a trust store TLS actually succeeds through, and a program that is left out on purpose but came back |
| [manifest.sh](scripts/test/manifest.sh) | a published tag carrying fewer platforms than the distribution declares, or a release prefix such as `13` that points at another image than `latest` |
| [unit/scripts/test_contract.py](tests/unit/scripts/test_contract.py) | a contract that lets an image pass although one of its tools is missing or does not run |
| [unit/scripts/test_unchanged.py](tests/unit/scripts/test_unchanged.py) | a changed installation script that never reaches the published images, or a push without a change |
| [unit/scripts/test_release.py](tests/unit/scripts/test_release.py) | a release that is read wrongly out of an image, so that its tags are wrong |
| [unit/scripts/image.sh](tests/unit/scripts/image.sh) | a build on an upstream without a digest, or a release probe and a push on two different bases |
| [unit/test_verdict.py](tests/unit/test_verdict.py) | an update that merges itself although one reason speaks against it |
| [unit/test_workflows.py](tests/unit/test_workflows.py) | a run that publishes from another branch than `main`, a test of an update with rights or secrets, or a check that no update waits for |
| [unit/test_quality.py](tests/unit/test_quality.py) | images published although Quality is red, an update that runs with the right to write findings, or a nightly run without a commit to compare with |
| [unit/test_new_major.py](tests/unit/test_new_major.py) | a new major without its tests, or one that a person holds back |
| [unit/scripts/aur-builder.sh](tests/unit/scripts/aur-builder.sh) | `yay` built with a vulnerable module, or its build tree left in the Arch image |

The contract runs per distribution **and** per platform in
[call-test.yml](.github/workflows/call-test.yml), so an arm64 leg that builds
but produces something unusable fails there rather than in a consumer.

Lint covers shell (shellcheck), the Dockerfile (hadolint), the workflows
(actionlint) and this file (markdownlint); `make lint` runs whichever of them is
installed locally and names the ones that are not.

## Updates merge themselves

An update of an action by Dependabot and a new major of a distribution go into
`main` without a click once they are green. Four actions wait for a person, see
[below](#updates-that-wait-for-a-person).
[cron-updates.yml](.github/workflows/cron-updates.yml) looks at them every 15
minutes and does one thing at a time: it merges one update, starts the tests
that `main` lacks, takes an update back, or waits. Its log names every reason
why a pull request stays open.

[verdict.py](scripts/updates/verdict.py) decides. A pull request stays open
until all of this is true:

| Question | What has to be true |
| --- | --- |
| Who made it? | Dependabot or the new-major job opened it from a branch of this repository, every commit is theirs, and GitHub verified each signature |
| What does it change? | only version pins, and each one goes up |
| Is it the original? | the tag in the original repository names the pinned commit |
| Is it known to be bad? | the [OSV database](https://osv.dev) has no report for the new version or its commit |
| Does it work? | every check named in [checks.json](scripts/updates/checks.json) is green on exactly the commit that is merged; a new major needs those of `ci.yml` alone |
| Does it still fit `main`? | `main` did not change the same workflow file since; Dependabot brings the update up to date with its daily run |
| Does `main` work? | the newest runs of CI and Security on `main` are green |

A question that GitHub or OSV does not answer counts as a no, and the next look
asks again. OSV keeps no reports about images of distributions, so a new major
rests on its name, its tests on every platform, and the runs on `main` after it.

When `main` is red after an update and never was green with it, a pull request
takes it back. Nothing merges itself until `main` is green again. A person merges
that pull request, or closes it when the cause lies elsewhere; it is opened only
once. An update that was taken back never merges itself a second time.

The tests of an update only read, so the findings of a scan come into the
repository with the run on `main`. Quality needs the right to write findings and
is therefore skipped for an update. It runs on `main` after the merge, and a red
run there takes the update back.

GitHub has to allow the two kinds of pull requests that the workflows open:
*Settings*, *Actions*, *General*, *Allow GitHub Actions to create and approve pull
requests*. Without it no pull request for a new major and none that takes an
update back appears, and the job that wanted to open it is red.

### Updates that wait for a person

`HELD` in [verdict.py](scripts/updates/verdict.py) names the actions that run in
a job with the right to write to this repository or to publish images. A
hijacked release of one of them would get that right, so a person reads the
update and merges it. A unit test compares the list with the workflows. Jobs that
may only report the findings of a scan do not count.

### Holding updates

- **Hold one update:** turn its pull request into a draft.
- **Hold a new major:** name it in `HELD_BACK` in [distros.sh](scripts/build/distros.sh),
  and close its pull request when it is already open.
- **Hold everything:** disable the workflow *Updates* under *Actions*.

A job with another name needs its new name in `checks.json`; a unit test compares
both.

## Publishing

[.github/workflows/ci.yml](.github/workflows/ci.yml) is the single entry point.
It runs the lint, the contract tests and
[Quality](https://github.com/infinito-nexus/quality) first, and **publishes only
once all three are green**: a published tag is what every consumer pulls, and an
image that failed its contract would break them at build time rather than here.

A pull request stops after these three. A run that somebody starts on another
branch than `main` stops after lint and test. A push to `main` publishes `latest`
and the release tags, then asserts through
[manifest.sh](scripts/test/manifest.sh) that `latest` carries every declared
platform and every release prefix points at the same image.

The same chain runs **daily at 00:00 UTC**. Nothing in this repository changes
when a distribution publishes a security update, so without a scheduled rebuild
the tags would age with the last commit rather than with the distribution they
carry.

## License

[MIT](LICENSE).
