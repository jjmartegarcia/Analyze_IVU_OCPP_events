# OCPP 1.6 Documentation

This folder consolidates the upstream OCPP 1.6 references and metadata that drive the project.

## Directory layout

- `specifications/` — official OCPP 1.6 specification PDFs (edition 2 plus JSON/SOAP profiles).
- `errata/` — errata sheets that amend the published specifications.
- `schemas/json/` — JSON Schema definitions for all CSMS↔Charge Point message types.
- `schemas/soap/` — WSDL contracts for the SOAP bindings.
- `metadata/` — generated project manifest and index files used for retrieval and automation.

## Getting started

1. Review the relevant specification in `specifications/` and check its matching errata.
2. Use the JSON or SOAP schemas when validating payloads or generating code.
3. Feed the files in `metadata/` to Codex as indexed context for semantic search.
