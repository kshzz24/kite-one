import os


def get_required_env(name: str) -> str:
    env_key = os.environ.get(name)
    if not env_key:
        raise ValueError(f"Missing required environment variable: {name}")
    return env_key


def get_bool_env(name: str, default: bool = False) -> bool:

    env_value = os.environ.get(name)
    if env_value is None:
        return default

    true_values = {"true", "1", "yes"}
    false_values = {"false", "0", "no"}
    normalized_value = env_value.strip().lower()

    if normalized_value in true_values:
        return True
    if normalized_value in false_values:
        return False

    raise ValueError(f"Invalid boolean value for environment variable: {name}")


def get_list_env(name: str, default: list[str] | None = None) -> list[str]:
    env_value = os.environ.get(name)

    if env_value is None:
        return default.copy() if default is not None else []

    env_value_list = list(filter(None, map(str.strip, env_value.split(","))))

    return env_value_list
