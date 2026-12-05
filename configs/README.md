# configs/

YAML configuration files. Every experiment (training run, evaluation run) must be driven by a
config file here so it can be reproduced exactly: data paths, feature lists, split strategy,
random seed and model hyperparameters.

Load configs with `shared.utilities.config.load_config`.
