# Source policy

Nothing in this repository derives from employer-confidential material.

Design decisions trace to published academic work, publicly documented scheme
practice, or original implementation in `src/`. Parameters, tariffs and network
data are illustrative values chosen to make the code demonstrable — every one is
something you replace.

## Excluded from any public repository

- Customer names attached to solution designs, bid strategy, scope or pricing
- Vendor product names, part numbers, model numbers or internal specifications
- Interface specs, message schemas or protocol details from a customer programme
- Site locations, network topology, credentials, IP ranges, hostnames
- Scheme-specific configuration: real TAT values, tariffs, commercial terms
- Anything sourced from an internal knowledge base, bid library or customer
  deliverable, **regardless of how heavily it has been paraphrased**

## Why this exists

A portfolio exists to get its author hired. A portfolio that leaks a current
employer's bid or operational material does the opposite, permanently, and no
amount of engineering quality offsets it. Hiring managers in this industry read
these repositories; some of them work for the customers in the source documents.

The transferable asset is the engineering judgement. Demonstrating it never
requires naming a customer, a product, or a scheme.

## Gate

`scripts/check-sources.sh` runs in CI on every push and fails the build on any
restricted identifier. It is not advisory. It has already caught a draft README
in this portfolio.
