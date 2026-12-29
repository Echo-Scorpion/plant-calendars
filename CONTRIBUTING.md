# Contributing to Plant Calendars

For a calculation question, start with the closest [worked case](docs/cases.md).
A useful issue gives the time zone, calendar version, exact offsets, command,
expected arithmetic and actual result. Reduce it to synthetic inputs and check
for sensitive details before sharing. Use [private reporting](SECURITY.md)
for security concerns. Follow the [community guidelines](CODE_OF_CONDUCT.md).

## Make a change

1. Use Python 3.13 or 3.14 and the [locked development environment](docs/verification.md#local-checks).
2. For a new rule, add a small `examples/NN-name/input.json` and
   `expected/NN-name.json`. Derive the answer independently in
   [the case guide](docs/cases.md). Include a neighboring case that should stay unchanged.
3. Resolve wall readings in the named plant zone. Do elapsed arithmetic on UTC
   instants. Keep receiving restrictions separate from staffing and keep
   caller decisions outside the engine. Explain any impact on existing records.
4. Update the relevant guide and tests. List new distribution files in
   `MANIFEST.in`. The repository ignores unlisted working files by default.
   Add narrow exceptions to `.gitignore` when needed, then inspect your diff.

Run the [source checks](docs/verification.md#local-checks) and, for packaging
changes, the [installed-wheel check](docs/verification.md#verify-the-distribution).
In your pull request, describe one observable change, the evidence for it and
any checks you could not run. Exclude local records, environment files and builds.

Submit only material you have permission to share under [Apache-2.0](LICENSE).
Identify other sources and preserve their notices in [the provenance guide](THIRD_PARTY.md).
