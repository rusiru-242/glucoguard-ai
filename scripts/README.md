# scripts/

Command-line entry points: dataset download (with checksum verification), training and
evaluation. Scripts should be thin wrappers that read a config from `configs/` and call code in
`modules/` or `shared/`.
