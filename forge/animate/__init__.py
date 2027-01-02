"""Character motion and the detectors that prove it has no defects.

- skeleton: a procedural biped sized from the character's height, two-bone IK.
- motion: a walk and a jump built from physics and constraints (planted feet,
  exact free fall), plus the kinds of motion a typical keyframe pipeline makes,
  kept as baselines the detectors must reject.
- defects: reference-free checks on any sampled skeleton motion.
"""
