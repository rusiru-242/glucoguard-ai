"""Data engineering shared by all modules: harmonisation, cohorts, labels, splits, pipelines.

Every rule (cohort criteria, label thresholds, feature lists, forbidden inputs) comes from the
YAML files in ``configs/``; this package only interprets them.
"""
