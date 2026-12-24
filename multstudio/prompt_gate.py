"""Промпт уходит в движок байт-в-байт. Здесь его нельзя поправить."""


class PromptRejected(TypeError):
    pass


def seal(prompt: object) -> str:
    if not isinstance(prompt, str):
        raise PromptRejected("Промпт должен быть строкой в том виде, в котором его ввёл человек.")
    return prompt


def assert_unchanged(sent: str, original: str) -> None:
    if sent != original:
        raise RuntimeError("Промпт был изменён до отправки в модель. Запуск прерван.")
