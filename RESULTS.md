# Demo Run Results

The bundled demo monolith was copied into `main/target/` and processed by the four-agent pipeline.

## Summary

- Primary language: python
- Detected frameworks: none
- Generated services: 5
- Files copied into outcome: 14
- Shared files isolated: 3
- Validation passed: True
- Blocked services: common
- Extraction order: notifications, orders, payments, users, common

## Important meaning

This project accepts any repo shape as input and always produces:
- analysis
- dependency graph
- service proposal
- generated outcome structure
- findings and logs

For unfamiliar frameworks it uses generic decomposition heuristics and optional LLM guidance if API keys are present.
