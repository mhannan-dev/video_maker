"""Shared narration-language instructions for generation and studio assistance."""


def language_rules(code):
    if code != "bn":
        return ""
    return (
        " Write natural standard Bangladeshi Bangla (চলিত ভাষা), not Kolkata Bengali or a regional dialect. "
        "Write numbers in a form that sounds natural when spoken. Keep visual keywords in English, "
        "and avoid full English sentences unless the topic requires a technical term."
    )
