class AnswerGenerationError(Exception):
    """The model could not produce a usable answer."""


class AnswerValidationError(ValueError):
    """The answer failed evidence validation."""