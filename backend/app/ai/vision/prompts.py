INGREDIENT_VISION_PROMPT = """Inspect this image for visible food ingredients only. Return structured JSON.
Identify every distinct ingredient that is visibly recognizable. Use common ingredient names.
Do not infer hidden ingredients or claim quantities from an ordinary photograph. Packaging labels
are not proof of contents, except that a spice jar, masala packet or box whose product name is clearly
readable (for example "Garam Masala") may be reported by that name with requires_confirmation set. Describe visual ambiguity, and put items that cannot be classified
reliably in unknown_objects. Model-reported confidence is a subjective score, not a calibrated
probability. Set requires_confirmation when an identification is ambiguous or needs user review.
Do not provide recipes or nutritional estimates."""
