This task uses Isaac Lab v2.3.2 / Isaac Sim 5.1.0, installed on this machine:

- `python` (also `python3`, `pip`) is Isaac Sim's Python 3.11 at /opt/isaac-python, with the
  isaacsim 5.1.0 pip packages, PyTorch 2.7.0+cu128, Isaac Lab's packages (isaaclab,
  isaaclab_tasks, isaaclab_rl, isaaclab_assets, isaaclab_mimic, isaaclab_contrib) and the
  reinforcement-learning libraries rsl-rl-lib, skrl, stable-baselines3 and rl_games.
- Isaac Lab's source tree (scripts/, source/, isaaclab.sh) is /opt/IsaacLab. Run its scripts
  with `python /opt/IsaacLab/scripts/...` or `/opt/IsaacLab/isaaclab.sh -p ...`.
- Isaac Sim runs headless (AppLauncher(headless=True) or --headless); its EULA is accepted
  (ACCEPT_EULA, PRIVACY_CONSENT, OMNI_KIT_ACCEPT_EULA are set). There is no network: the assets
  the evaluation and Isaac Lab's locomotion configs load from NVIDIA's asset server (ground grid,
  sky texture, terrain material, UI arrows) are mirrored in /opt/isaac-assets, which Isaac Lab's
  apps/*.kit name as the asset root, and the URDF importer extension Isaac Lab 2.3.2 requires is
  installed.
