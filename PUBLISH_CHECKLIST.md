# Release checklist

This repository uses the [MIT License](LICENSE). Review the following items for each release.

## Release boundary

- Include only the reviewed source checkout with its synthetic examples, docs, tests and CI. Create a fresh history. Keep private assets, the accepted-file manifest and every parent directory outside the public repository.
- The wheel contains `quant_agent`, its profile and distribution metadata. The runtime has no third-party dependencies. The source compatibility suite uses pandas, pydantic and pytest. Building uses setuptools and wheel. Retain applicable notices if distributing third-party software.
- Examples run without secrets. Keep the optional external provider disabled during review and CI. Never include real holdings, output plans, service credentials, local paths or account names in screenshots, examples, test assertions, issues or build logs.
- The CI workflow specifies read-only permissions, pins checkout and Python setup by commit, and disables persisted checkout credentials. The repository does not require CI signing or model secrets.

## Before publishing

1. Document contributor and organizational ownership of derived source, rules, documentation and tests. Verify competition restrictions and third-party notices. Remove material without clearance from the proposed release.
2. Keep the license text, package metadata and contributor attribution consistent. Check the repository name and avoid implying endorsement.
3. Rebuild the file inventory and rescan the entire checkout and resulting wheel after changes. Review ignored files, symbolic links, the exact staged paths and the history to publish. Compare file digests with an independently held release inventory.
4. Run the README commands in a clean environment. Validate the CI matrix on an approved private staging remote. Review dependency versions, security advisories and provider terms before enabling an external model.
5. Obtain approval for the exact release revision and destination. Keep the evidence repository private with separate access controls.
