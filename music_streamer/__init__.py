"""music_streamer: scenario-aware multimodal music generation for video.

Reference implementation of the framework surveyed in
"Scenario-Aware Multimodal Music Generation for Video: A Survey of
Temporal Event Alignment, Iterative Refinement, and Resource-Aware
Deployment".

Pipeline stages:
    video -> perception -> timeline -> fusion -> planner
          -> generator -> evaluator -> refinement -> assembler
"""

__version__ = "1.0.0"
