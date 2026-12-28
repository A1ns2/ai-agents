"""Turns a normal Python function into a tool that the model can call."""

import inspect
import json
from collections.abc import Callable

MAX_RESULT = 6000  # characters, so one tool cannot fill the memory of the model


class ToolError(Exception):
    """A problem the model can solve, such as a wrong file name. The model gets to read the message."""


class Tool:
    def __init__(self, function: Callable[..., str]):
        self.name = function.__name__
        self.description = inspect.cleandoc(function.__doc__)
        self._function = function
        self._parameters = inspect.signature(function).parameters

    def schema(self) -> dict:
        kinds = {str: "string", int: "integer"}
        properties = {name: {"type": kinds[p.annotation]} for name, p in self._parameters.items()}
        required = [name for name, p in self._parameters.items() if p.default is p.empty]
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {"type": "object", "properties": properties, "required": required},
            },
        }

    def _clean(self, arguments) -> dict:
        if isinstance(arguments, str):  # some models send the arguments as text
            try:
                arguments = json.loads(arguments)
            except ValueError:
                raise ToolError("The arguments are not valid JSON.") from None
        if not isinstance(arguments, dict):
            raise ToolError("The arguments must be an object.")
        unknown = set(arguments) - set(self._parameters)
        if unknown:
            raise ToolError(f"{self.name} has no argument named {', '.join(sorted(unknown))}.")
        cleaned = {}
        for name, parameter in self._parameters.items():
            if name not in arguments:
                if parameter.default is parameter.empty:
                    raise ToolError(f"{self.name} needs the argument {name}.")
                continue
            try:
                cleaned[name] = parameter.annotation(arguments[name])
            except (TypeError, ValueError):
                raise ToolError(f"{name} must be a {'number' if parameter.annotation is int else 'text'}.") from None
        return cleaned

    def call(self, arguments) -> str:
        result = self._function(**self._clean(arguments))
        if len(result) > MAX_RESULT:
            return result[:MAX_RESULT] + "\n(The rest was cut off. Ask for a smaller part.)"
        return result
